"""The loop of a research worker: claim a job, run its handler while renewing the lease, record the outcome.

What a handler can count on: its payload is already checked against its kind; it may report progress (which also renews the lease); a
``JobFailure`` says whether the failure is worth retrying; any other exception is treated as transient and retried until the job's
attempts run out. What it must hold itself: **idempotency** — a job can run twice if a worker dies in the middle (``queue.py``).

A worker whose lease is lost (it was too slow to renew, or the job was cancelled) stops the handler and records nothing: the job is
someone else's now. Heavy kinds are not claimed during a quiet window.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable, Coroutine, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, ValidationError

from trading_os.runtime.jobs.kinds import JobKinds
from trading_os.runtime.jobs.queue import ClaimedJob, JobError, JobQueue, LeaseLost
from trading_os.runtime.jobs.quiet_window import NEVER_QUIET, QuietWindow
from trading_os.shared.logging.redaction import redact
from trading_os.shared.time import utcnow

logger = logging.getLogger(__name__)


class JobFailure(Exception):
    """A handler's way to fail on purpose, with a stable code."""

    def __init__(self, code: str, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


@dataclass
class JobContext:
    job: ClaimedJob
    payload: BaseModel
    _report: Callable[[Mapping[str, Any]], Awaitable[None]]

    async def progress(self, done: int, total: int | None = None, note: str = "") -> None:
        await self._report({"done": done, "total": total, "note": note})


Handler = Callable[[JobContext], Coroutine[Any, Any, BaseModel]]


class Worker:
    def __init__(
        self,
        queue: JobQueue,
        handlers: Mapping[str, Handler],
        *,
        worker_id: str,
        lease: timedelta = timedelta(seconds=60),
        heartbeat_every: timedelta = timedelta(seconds=20),
        idle_sleep: float = 2.0,
        max_parallel: int = 1,
        quiet: QuietWindow = NEVER_QUIET,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        if heartbeat_every >= lease:
            raise ValueError("the heartbeat must come well before the lease ends")
        if max_parallel < 1:
            raise ValueError("a worker runs at least one job at a time")
        for kind in handlers:
            queue.kinds.get(kind)  # a handler for an undeclared kind is a wiring error, found at start
        self._queue = queue
        self._kinds: JobKinds = queue.kinds
        self._handlers = dict(handlers)
        self.worker_id = worker_id
        self._lease = lease
        self._heartbeat_every = heartbeat_every
        self._idle_sleep = idle_sleep
        self._slots = asyncio.Semaphore(max_parallel)
        self._quiet = quiet
        self._clock = clock
        self.processed = 0

    def claimable_kinds(self) -> list[str]:
        quiet = self._quiet.active(self._clock())
        return [k for k in self._handlers if not (quiet and self._kinds.get(k).heavy)]

    async def run_once(self) -> bool:
        """Claim one job and run it to its end. False when there was nothing to claim."""
        job = await self._queue.claim(self.claimable_kinds(), self.worker_id, self._lease)
        if job is None:
            return False
        await self._process(job)
        return True

    async def run(self, stop: asyncio.Event) -> None:
        """Claim and run jobs, up to ``max_parallel`` at once, until ``stop`` is set; then let the running ones end."""
        running: set[asyncio.Task[None]] = set()
        try:
            while not stop.is_set():
                await self._slots.acquire()
                try:
                    job = await self._queue.claim(self.claimable_kinds(), self.worker_id, self._lease)
                except Exception:
                    self._slots.release()
                    logger.exception("claim failed; retrying after %.1f s", self._idle_sleep)
                    job = None
                    await self._sleep(stop)
                    continue
                if job is None:
                    self._slots.release()
                    await self._sleep(stop)
                    continue
                task = asyncio.create_task(self._run_and_release(job), name=f"job-{job.job_id}")
                running.add(task)
                task.add_done_callback(running.discard)
        finally:
            if running:
                await asyncio.gather(*running, return_exceptions=True)

    async def _sleep(self, stop: asyncio.Event) -> None:
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=self._idle_sleep)

    async def _run_and_release(self, job: ClaimedJob) -> None:
        try:
            await self._process(job)
        finally:
            self._slots.release()

    async def _process(self, job: ClaimedJob) -> None:
        spec = self._kinds.get(job.kind)
        try:
            payload = spec.payload.model_validate(job.payload)
        except ValidationError as error:
            await self._fail(job, JobError("invalid_payload", redact(str(error))), retryable=False)
            return

        async def report(progress: Mapping[str, Any]) -> None:
            await self._queue.heartbeat(job.job_id, self.worker_id, self._lease, progress)

        handler_task: asyncio.Task[BaseModel] = asyncio.create_task(
            self._handlers[job.kind](JobContext(job, payload, report))
        )
        renewer = asyncio.create_task(self._renew(job, handler_task))
        try:
            result = await handler_task
        except asyncio.CancelledError:
            if renewer.done() and not renewer.cancelled() and isinstance(renewer.exception(), LeaseLost):
                logger.warning("job %s: lease lost, the handler was stopped and nothing is recorded", job.job_id)
                return
            raise
        except JobFailure as failure:
            await self._fail(job, JobError(failure.code, redact(str(failure))), retryable=failure.retryable)
            return
        except Exception as error:
            logger.exception("job %s: the handler raised", job.job_id)
            await self._fail(job, JobError("handler_error", redact(f"{type(error).__name__}: {error}")), retryable=True)
            return
        finally:
            renewer.cancel()
            with contextlib.suppress(asyncio.CancelledError, LeaseLost):
                await renewer
        if not isinstance(result, spec.result):
            await self._fail(
                job,
                JobError("invalid_result", f"returned a {type(result).__name__}, not a {spec.result.__name__}"),
                retryable=False,
            )
            return
        try:
            await self._queue.succeed(job.job_id, self.worker_id, job.kind, result)
            self.processed += 1
        except LeaseLost:
            logger.warning("job %s: finished after its lease was lost — the result is not recorded", job.job_id)

    async def _renew(self, job: ClaimedJob, handler_task: asyncio.Task[BaseModel]) -> None:
        while True:
            await asyncio.sleep(self._heartbeat_every.total_seconds())
            try:
                await self._queue.heartbeat(job.job_id, self.worker_id, self._lease)
            except LeaseLost:
                handler_task.cancel()
                raise

    async def _fail(self, job: ClaimedJob, error: JobError, *, retryable: bool) -> None:
        try:
            await self._queue.fail(job.job_id, self.worker_id, error, retryable=retryable)
        except LeaseLost:
            logger.warning("job %s: failed after its lease was lost — the failure is not recorded", job.job_id)
