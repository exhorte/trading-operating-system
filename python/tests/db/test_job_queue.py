"""The job queue and the worker loop against a real PostgreSQL (lot C5, ADR 0051 §4; contract: docs/strategy-platform/15 §1.1, §3).

What must hold: two workers never hold the same job; an expired lease is taken back; the same key is the same job; a worker that lost
its lease records nothing; attempts are bounded; a worker running as ``tradingos_research`` has every right it needs and no more.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import BaseModel, ConfigDict

from trading_os.infrastructure.database.pool import Database
from trading_os.runtime.jobs.kinds import SYSTEM_NOOP, JobKind, JobKinds, NoopPayload, NoopResult, noop_handler
from trading_os.runtime.jobs.queue import IdempotencyConflict, JobAuthor, JobError, JobQueue, LeaseLost
from trading_os.runtime.jobs.quiet_window import DailyQuietWindows
from trading_os.runtime.jobs.worker import JobContext, JobFailure, Worker

pytestmark = pytest.mark.db

HUMAN = JobAuthor("human", "exhorte")
SYSTEM = JobAuthor("system", "worker:test")
LEASE = timedelta(seconds=30)


class HeavyPayload(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    n: int


HEAVY = JobKind("backtest.run", HeavyPayload, NoopResult, heavy=True, max_attempts=2)


def no_backoff(attempt: int) -> timedelta:
    return timedelta(0)


@pytest.fixture
async def db(fresh_database_url: str) -> AsyncIterator[Database]:
    database = Database(fresh_database_url, min_size=1, max_size=6)
    await database.open()
    try:
        yield database
    finally:
        await database.close()


@pytest.fixture
def queue(db: Database) -> JobQueue:
    return JobQueue(db, JobKinds([SYSTEM_NOOP, HEAVY]), backoff=no_backoff)


async def test_the_same_request_twice_is_the_same_job_and_another_payload_is_a_conflict(queue: JobQueue) -> None:
    first = await queue.enqueue("system.noop", NoopPayload(note="a"), author=HUMAN, idempotency_key="k1")
    again = await queue.enqueue("system.noop", NoopPayload(note="a"), author=HUMAN, idempotency_key="k1")
    assert first.created and not again.created and again.job_id == first.job_id
    assert first.job_id.startswith("job_") and len(first.job_id) == 30
    with pytest.raises(IdempotencyConflict):
        await queue.enqueue("system.noop", NoopPayload(note="b"), author=HUMAN, idempotency_key="k1")
    view = await queue.get(first.job_id)
    assert view is not None and view.priority == 50 and view.status == "queued"  # a human's job goes first


async def test_a_payload_of_another_kind_or_an_unknown_kind_is_never_stored(queue: JobQueue) -> None:
    with pytest.raises(Exception, match="carries a HeavyPayload"):
        await queue.enqueue("backtest.run", NoopPayload(), author=HUMAN, idempotency_key="k")
    with pytest.raises(Exception, match="unknown job kind"):
        await queue.enqueue("nothing.known", NoopPayload(), author=HUMAN, idempotency_key="k")


async def test_two_workers_never_hold_the_same_job(fresh_database_url: str, queue: JobQueue) -> None:
    for n in range(24):
        await queue.enqueue("system.noop", NoopPayload(note=str(n)), author=SYSTEM, idempotency_key=f"k{n}")
    other_db = Database(fresh_database_url, min_size=1, max_size=4)  # another process, another pool
    await other_db.open()
    try:
        other = JobQueue(other_db, queue.kinds)

        async def drain(q: JobQueue, worker_id: str) -> list[str]:
            got: list[str] = []
            while (job := await q.claim(["system.noop"], worker_id, LEASE)) is not None:
                got.append(job.job_id)
                await asyncio.sleep(0)
            return got

        a, b, c = await asyncio.gather(drain(queue, "w:a"), drain(other, "w:b"), drain(queue, "w:c"))
    finally:
        await other_db.close()
    claimed = a + b + c
    assert len(claimed) == 24 and len(set(claimed)) == 24  # every job once, none twice


async def test_an_expired_lease_is_taken_back_and_the_late_worker_records_nothing(queue: JobQueue) -> None:
    ref = await queue.enqueue("system.noop", NoopPayload(), author=HUMAN, idempotency_key="k")
    slow = await queue.claim(["system.noop"], "w:slow", timedelta(milliseconds=200))
    assert slow is not None and slow.attempts == 1
    assert await queue.claim(["system.noop"], "w:fast", LEASE) is None  # still leased
    await asyncio.sleep(0.4)
    fast = await queue.claim(["system.noop"], "w:fast", LEASE)
    assert fast is not None and fast.job_id == ref.job_id and fast.attempts == 2
    with pytest.raises(LeaseLost):
        await queue.heartbeat(ref.job_id, "w:slow", LEASE)
    with pytest.raises(LeaseLost):
        await queue.succeed(ref.job_id, "w:slow", "system.noop", NoopResult(echo="late"))
    await queue.succeed(ref.job_id, "w:fast", "system.noop", NoopResult(echo="ok"))
    await queue.succeed(ref.job_id, "w:fast", "system.noop", NoopResult(echo="ok"))  # recorded once, twice is harmless
    view = await queue.get(ref.job_id)
    assert view is not None and view.status == "succeeded" and view.result == {"echo": "ok"} and view.finished_at


async def test_attempts_are_bounded(queue: JobQueue) -> None:
    ref = await queue.enqueue("backtest.run", HeavyPayload(n=1), author=HUMAN, idempotency_key="k")
    for attempt in (1, 2):
        job = await queue.claim(["backtest.run"], "w", LEASE)
        assert job is not None and job.attempts == attempt
        status = await queue.fail(job.job_id, "w", JobError("flaky", "transient"), retryable=True)
        assert status == ("queued" if attempt == 1 else "dead")
    assert await queue.claim(["backtest.run"], "w", LEASE) is None
    view = await queue.get(ref.job_id)
    assert view is not None and view.status == "dead" and view.error == {"code": "flaky", "message": "transient"}


async def test_a_failure_that_is_not_retryable_ends_the_job_at_once(queue: JobQueue) -> None:
    ref = await queue.enqueue("system.noop", NoopPayload(), author=HUMAN, idempotency_key="k")
    job = await queue.claim(["system.noop"], "w", LEASE)
    assert job is not None
    assert await queue.fail(job.job_id, "w", JobError("bad_input", "no"), retryable=False) == "failed"
    view = await queue.get(ref.job_id)
    assert view is not None and view.status == "failed" and view.attempts == 1


async def test_a_cancelled_job_cannot_be_finished_by_its_worker(queue: JobQueue) -> None:
    ref = await queue.enqueue("system.noop", NoopPayload(), author=HUMAN, idempotency_key="k")
    job = await queue.claim(["system.noop"], "w", LEASE)
    assert job is not None
    assert await queue.cancel(ref.job_id)
    assert not await queue.cancel(ref.job_id)  # already ended
    with pytest.raises(LeaseLost):
        await queue.succeed(ref.job_id, "w", "system.noop", NoopResult(echo="x"))


async def test_a_human_job_is_claimed_before_an_agents(queue: JobQueue) -> None:
    agent = await queue.enqueue(
        "system.noop", NoopPayload(note="agent"), author=JobAuthor("agent", "agt_1"), idempotency_key="a"
    )
    human = await queue.enqueue("system.noop", NoopPayload(note="human"), author=HUMAN, idempotency_key="h")
    first = await queue.claim(["system.noop"], "w", LEASE)
    second = await queue.claim(["system.noop"], "w", LEASE)
    assert first is not None and second is not None
    assert (first.job_id, second.job_id) == (human.job_id, agent.job_id)


# ----- the worker loop ----------------------------------------------------------------------------------------------------------
async def test_a_worker_runs_a_job_to_its_result(queue: JobQueue) -> None:
    ref = await queue.enqueue("system.noop", NoopPayload(note="hello"), author=HUMAN, idempotency_key="k")
    worker = Worker(queue, {"system.noop": noop_handler}, worker_id="w:1")
    assert await worker.run_once()
    assert not await worker.run_once()  # nothing left
    view = await queue.get(ref.job_id)
    assert view is not None and view.status == "succeeded" and view.result == {"echo": "hello"}


async def test_a_handler_failure_is_recorded_with_its_code_and_a_crash_is_retried(queue: JobQueue) -> None:
    async def refuse(context: JobContext) -> NoopResult:
        raise JobFailure("refused_input", "this input is never valid", retryable=False)

    async def crash(context: JobContext) -> NoopResult:
        raise RuntimeError("boom")

    a = await queue.enqueue("system.noop", NoopPayload(), author=HUMAN, idempotency_key="a")
    assert await Worker(queue, {"system.noop": refuse}, worker_id="w").run_once()
    b = await queue.enqueue("backtest.run", HeavyPayload(n=1), author=HUMAN, idempotency_key="b")
    worker = Worker(queue, {"backtest.run": crash}, worker_id="w")
    assert await worker.run_once() and await worker.run_once()  # two attempts, then out
    va, vb = await queue.get(a.job_id), await queue.get(b.job_id)
    assert va is not None and va.status == "failed" and va.error is not None and va.error["code"] == "refused_input"
    assert vb is not None and vb.status == "dead" and vb.error is not None and "boom" in vb.error["message"]


async def test_a_worker_that_loses_its_lease_stops_the_handler_and_records_nothing(queue: JobQueue) -> None:
    started = asyncio.Event()

    async def slow(context: JobContext) -> NoopResult:
        started.set()
        await asyncio.sleep(30)
        return NoopResult(echo="never")

    ref = await queue.enqueue("system.noop", NoopPayload(), author=HUMAN, idempotency_key="k")
    worker = Worker(
        queue,
        {"system.noop": slow},
        worker_id="w",
        lease=timedelta(seconds=5),
        heartbeat_every=timedelta(milliseconds=100),
    )
    run = asyncio.create_task(worker.run_once())
    await started.wait()
    await queue.cancel(ref.job_id)  # the job is taken away while it runs
    assert await asyncio.wait_for(run, timeout=5)
    view = await queue.get(ref.job_id)
    assert view is not None and view.status == "cancelled" and view.result is None and worker.processed == 0


async def test_heavy_kinds_wait_out_a_quiet_window(queue: JobQueue) -> None:
    await queue.enqueue("backtest.run", HeavyPayload(n=1), author=HUMAN, idempotency_key="heavy")
    light = await queue.enqueue("system.noop", NoopPayload(), author=HUMAN, idempotency_key="light")

    async def echo(context: JobContext) -> NoopResult:
        return NoopResult(echo="ran")

    quiet = DailyQuietWindows.parse("13:00-16:00", "Europe/Paris")
    in_the_window = datetime(2026, 11, 27, 13, 30, tzinfo=UTC)  # 14:30 in Paris
    worker = Worker(
        queue,
        {"backtest.run": echo, "system.noop": noop_handler},
        worker_id="w",
        quiet=quiet,
        clock=lambda: in_the_window,
    )
    assert worker.claimable_kinds() == ["system.noop"]
    assert await worker.run_once() and not await worker.run_once()
    view = await queue.get(light.job_id)
    assert view is not None and view.status == "succeeded"


async def test_the_loop_runs_jobs_in_parallel_and_stops_cleanly(queue: JobQueue) -> None:
    for n in range(6):
        await queue.enqueue("system.noop", NoopPayload(note=str(n)), author=HUMAN, idempotency_key=f"k{n}")
    worker = Worker(queue, {"system.noop": noop_handler}, worker_id="w", max_parallel=3, idle_sleep=0.05)
    stop = asyncio.Event()
    task = asyncio.create_task(worker.run(stop))
    for _ in range(100):
        if worker.processed == 6:
            break
        await asyncio.sleep(0.05)
    stop.set()
    await asyncio.wait_for(task, timeout=5)
    assert worker.processed == 6


# ----- the research role -------------------------------------------------------------------------------------------------------
async def test_a_worker_running_as_the_research_role_has_every_right_it_needs(
    fresh_database_url: str, queue: JobQueue
) -> None:
    ref = await queue.enqueue("system.noop", NoopPayload(note="as research"), author=HUMAN, idempotency_key="k")
    research = Database(fresh_database_url, min_size=1, max_size=2, role="tradingos_research")
    await research.open()
    try:
        assert await research.fetch_value("SELECT current_user") == "tradingos_research"
        as_research = JobQueue(research, queue.kinds, backoff=no_backoff)
        child = await as_research.enqueue("system.noop", NoopPayload(note="child"), author=SYSTEM, idempotency_key="c")
        worker = Worker(as_research, {"system.noop": noop_handler}, worker_id="w:research")
        assert await worker.run_once() and await worker.run_once()
        expired = await as_research.claim(["system.noop"], "w:research", LEASE)
        assert expired is None
        with pytest.raises(Exception, match="row-level security"):  # never on a human's behalf
            await as_research.enqueue("system.noop", NoopPayload(), author=HUMAN, idempotency_key="forged")
    finally:
        await research.close()
    for job_id in (ref.job_id, child.job_id):
        view = await queue.get(job_id)
        assert view is not None and view.status == "succeeded"
