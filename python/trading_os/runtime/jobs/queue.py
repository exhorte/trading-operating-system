"""The job queue on PostgreSQL (``research.job``, migration 0008; contract: docs/strategy-platform/15 §1.1 and §3).

Guarantees:

* **at least once, effect once** — a job may run again if its worker dies (its lease expires and it is queued again, one attempt more),
  so every handler is idempotent by the job's key; the same (kind, idempotency key) is always the same job, and the same key with
  another payload is a conflict, not a second job;
* **one worker at a time** — a job is claimed with ``FOR UPDATE SKIP LOCKED``: two workers never hold the same job; every write of a
  worker names its lease, and a worker that lost its lease can no longer finish the job;
* **time is the database's** — leases are measured with ``now()`` of the server, so workers on other clocks agree;
* **bounded retries** — past ``max_attempts`` a job is ``dead`` (an incident for the supervisor), never retried forever;
* the payload is checked against its kind before it is stored, the result before it is recorded.

Each enqueue is followed by ``NOTIFY tradingos_jobs, '<kind>'`` in the same transaction. Workers poll today (every few seconds); the
core will ``LISTEN`` to relay job events to the cockpit (lot E2).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel

from trading_os.infrastructure.database.pool import Database, Row, jsonb
from trading_os.runtime.jobs.kinds import JobKinds
from trading_os.shared.errors import Conflict, ValidationFailed
from trading_os.shared.ids import new_platform_id

logger = logging.getLogger(__name__)

CHANNEL = "tradingos_jobs"
HUMAN_PRIORITY = 50
SYSTEM_PRIORITY = 100
AGENT_PRIORITY = 150
_DEFAULT_PRIORITY = {"human": HUMAN_PRIORITY, "system": SYSTEM_PRIORITY, "agent": AGENT_PRIORITY}

AuthorKind = Literal["human", "agent", "system"]
JobStatus = Literal["queued", "leased", "succeeded", "failed", "cancelled", "dead"]


class IdempotencyConflict(Conflict):
    code = "idempotency_conflict"


class LeaseLost(Conflict):
    """The worker no longer holds this job: its lease expired and the job is someone else's now, or it was cancelled."""

    code = "lease_lost"


@dataclass(frozen=True)
class JobAuthor:
    kind: AuthorKind
    id: str


@dataclass(frozen=True)
class JobRef:
    job_id: str
    kind: str
    status: JobStatus
    created: bool  # False: the same request was already queued, this is that job


@dataclass(frozen=True)
class ClaimedJob:
    job_id: str
    kind: str
    payload: dict[str, Any]
    attempts: int
    max_attempts: int
    author: JobAuthor
    lease_owner: str
    lease_until: datetime
    parent_job_id: str | None
    correlation_id: str | None


@dataclass(frozen=True)
class JobError:
    code: str
    message: str

    def as_json(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message[:2000]}


@dataclass(frozen=True)
class JobView:
    job_id: str
    kind: str
    status: JobStatus
    priority: int
    attempts: int
    max_attempts: int
    payload: dict[str, Any]
    progress: dict[str, Any]
    result: dict[str, Any] | None
    error: dict[str, Any] | None
    author: JobAuthor
    parent_job_id: str | None
    correlation_id: str | None
    lease_owner: str | None
    lease_until: datetime | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


def default_backoff(attempt: int) -> timedelta:
    """5 s, 10 s, 20 s… capped at a minute: a transient failure gets room, a broken job does not wait long to be ``dead``."""
    return timedelta(seconds=min(60, 5 * 2 ** max(0, attempt - 1)))


def _view(row: Row) -> JobView:
    return JobView(
        job_id=row["job_id"],
        kind=row["kind"],
        status=row["status"],
        priority=row["priority"],
        attempts=row["attempts"],
        max_attempts=row["max_attempts"],
        payload=row["payload"],
        progress=row["progress"],
        result=row["result"],
        error=row["error"],
        author=JobAuthor(row["principal_kind"], row["principal_id"]),
        parent_job_id=row["parent_job_id"],
        correlation_id=row["correlation_id"],
        lease_owner=row["lease_owner"],
        lease_until=row["lease_until"],
        created_at=row["created_at"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
    )


class JobQueue:
    def __init__(self, db: Database, kinds: JobKinds, *, backoff: Callable[[int], timedelta] = default_backoff) -> None:
        self._db = db
        self._kinds = kinds
        self._backoff = backoff

    @property
    def kinds(self) -> JobKinds:
        return self._kinds

    # ------------------------------------------------------------------------------------------ in
    async def enqueue(
        self,
        kind: str,
        payload: BaseModel,
        *,
        author: JobAuthor,
        idempotency_key: str,
        priority: int | None = None,
        not_before: datetime | None = None,
        parent_job_id: str | None = None,
        correlation_id: str | None = None,
    ) -> JobRef:
        spec = self._kinds.get(kind)
        if not isinstance(payload, spec.payload):
            raise ValidationFailed(f"a {kind} job carries a {spec.payload.__name__}, not a {type(payload).__name__}")
        if not idempotency_key.strip():
            raise ValidationFailed("a job needs an idempotency key")
        body = payload.model_dump(mode="json", by_alias=True)
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                "INSERT INTO research.job (job_id, kind, payload, priority, idempotency_key, principal_kind, principal_id,"
                " parent_job_id, max_attempts, not_before, correlation_id)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
                " ON CONFLICT (kind, idempotency_key) DO NOTHING RETURNING job_id, status",
                (
                    new_platform_id("job"),
                    kind,
                    jsonb(body),
                    _DEFAULT_PRIORITY[author.kind] if priority is None else priority,
                    idempotency_key,
                    author.kind,
                    author.id,
                    parent_job_id,
                    spec.max_attempts,
                    not_before,
                    correlation_id,
                ),
            )
            created = await cursor.fetchone()
            if created is not None:
                await conn.execute("SELECT pg_notify(%s, %s)", (CHANNEL, kind))
                return JobRef(created["job_id"], kind, created["status"], created=True)
            cursor = await conn.execute(
                "SELECT job_id, status, payload FROM research.job WHERE kind = %s AND idempotency_key = %s",
                (kind, idempotency_key),
            )
            existing = await cursor.fetchone()
        if existing is None:  # visible to the INSERT's conflict but not to this role's SELECT: another principal's job
            raise IdempotencyConflict(f"the key {idempotency_key!r} is already used by a job this principal cannot see")
        if existing["payload"] != body:
            raise IdempotencyConflict(
                f"a {kind} job with the key {idempotency_key!r} already exists with another payload",
                details={"jobId": existing["job_id"]},
            )
        return JobRef(existing["job_id"], kind, existing["status"], created=False)

    # ------------------------------------------------------------------------------------------ a worker's side
    async def reclaim_expired(self) -> list[tuple[str, str]]:
        """Jobs whose worker stopped renewing its lease go back to the queue — or to ``dead`` once out of attempts."""
        rows = await self._db.fetch_all(
            "UPDATE research.job SET"
            " status = CASE WHEN attempts >= max_attempts THEN 'dead' ELSE 'queued' END,"
            " lease_owner = NULL, lease_until = NULL,"
            " error = CASE WHEN attempts >= max_attempts"
            "   THEN jsonb_build_object('code', 'lease_expired', 'message', 'the worker stopped renewing its lease')"
            "   ELSE error END,"
            " finished_at = CASE WHEN attempts >= max_attempts THEN now() ELSE finished_at END"
            " WHERE status = 'leased' AND lease_until < now()"
            " RETURNING job_id, status"
        )
        for row in rows:
            logger.warning("job %s: lease expired, now %s", row["job_id"], row["status"])
        return [(r["job_id"], r["status"]) for r in rows]

    async def claim(self, kinds: Sequence[str], worker_id: str, lease: timedelta) -> ClaimedJob | None:
        if not kinds:
            return None
        await self.reclaim_expired()
        row = await self._db.fetch_one(
            "WITH next AS ("
            "  SELECT job_id FROM research.job"
            "  WHERE status = 'queued' AND kind = ANY(%s) AND (not_before IS NULL OR not_before <= now())"
            "  ORDER BY priority, created_at, job_id"
            "  FOR UPDATE SKIP LOCKED LIMIT 1"
            ")"
            " UPDATE research.job AS j SET status = 'leased', lease_owner = %s, lease_until = now() + %s,"
            " attempts = j.attempts + 1, started_at = COALESCE(j.started_at, now())"
            " FROM next WHERE j.job_id = next.job_id"
            " RETURNING j.*",
            (list(kinds), worker_id, lease),
        )
        if row is None:
            return None
        return ClaimedJob(
            job_id=row["job_id"],
            kind=row["kind"],
            payload=row["payload"],
            attempts=row["attempts"],
            max_attempts=row["max_attempts"],
            author=JobAuthor(row["principal_kind"], row["principal_id"]),
            lease_owner=row["lease_owner"],
            lease_until=row["lease_until"],
            parent_job_id=row["parent_job_id"],
            correlation_id=row["correlation_id"],
        )

    async def heartbeat(
        self, job_id: str, worker_id: str, lease: timedelta, progress: Mapping[str, Any] | None = None
    ) -> None:
        row = await self._db.fetch_one(
            "UPDATE research.job SET lease_until = now() + %s, progress = COALESCE(%s, progress)"
            " WHERE job_id = %s AND status = 'leased' AND lease_owner = %s RETURNING job_id",
            (lease, jsonb(dict(progress)) if progress is not None else None, job_id, worker_id),
        )
        if row is None:
            raise LeaseLost(f"job {job_id} is no longer leased by {worker_id}")

    async def succeed(self, job_id: str, worker_id: str, kind: str, result: BaseModel) -> None:
        spec = self._kinds.get(kind)
        if not isinstance(result, spec.result):
            raise ValidationFailed(f"a {kind} job returns a {spec.result.__name__}, not a {type(result).__name__}")
        row = await self._db.fetch_one(
            "UPDATE research.job SET status = 'succeeded', result = %s, lease_owner = NULL, lease_until = NULL,"
            " finished_at = now() WHERE job_id = %s AND status = 'leased' AND lease_owner = %s RETURNING job_id",
            (jsonb(result.model_dump(mode="json", by_alias=True)), job_id, worker_id),
        )
        if row is None:
            if (
                await self._db.fetch_value("SELECT status FROM research.job WHERE job_id = %s", (job_id,))
                == "succeeded"
            ):
                return  # the same outcome recorded twice is recorded once
            raise LeaseLost(f"job {job_id} is no longer leased by {worker_id}: its result is not recorded")

    async def fail(self, job_id: str, worker_id: str, error: JobError, *, retryable: bool) -> JobStatus:
        """A retryable failure queues the job again (after a back-off) until its attempts run out, then it is ``dead``; a failure
        that is not retryable (bad payload, refused input) is ``failed`` at once. Returns the job's new status."""
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT attempts, max_attempts FROM research.job"
                " WHERE job_id = %s AND status = 'leased' AND lease_owner = %s FOR UPDATE",
                (job_id, worker_id),
            )
            held = await cursor.fetchone()
            if held is None:
                raise LeaseLost(f"job {job_id} is no longer leased by {worker_id}")
            status: JobStatus
            if retryable and held["attempts"] < held["max_attempts"]:
                status = "queued"
                await conn.execute(
                    "UPDATE research.job SET status = 'queued', lease_owner = NULL, lease_until = NULL, error = %s,"
                    " not_before = now() + %s WHERE job_id = %s",
                    (jsonb(error.as_json()), self._backoff(held["attempts"]), job_id),
                )
            else:
                status = "dead" if retryable else "failed"
                await conn.execute(
                    "UPDATE research.job SET status = %s, lease_owner = NULL, lease_until = NULL, error = %s,"
                    " finished_at = now() WHERE job_id = %s",
                    (status, jsonb(error.as_json()), job_id),
                )
        log = logger.error if status in ("failed", "dead") else logger.warning
        log("job %s failed (%s): %s — now %s", job_id, error.code, error.message[:200], status)
        return status

    # ------------------------------------------------------------------------------------------ anyone's side
    async def cancel(self, job_id: str) -> bool:
        """A queued or running job stops being anyone's; a running worker loses its lease and cannot finish it. False if it had
        already ended."""
        row = await self._db.fetch_one(
            "UPDATE research.job SET status = 'cancelled', lease_owner = NULL, lease_until = NULL, finished_at = now()"
            " WHERE job_id = %s AND status IN ('queued', 'leased') RETURNING job_id",
            (job_id,),
        )
        return row is not None

    async def get(self, job_id: str) -> JobView | None:
        row = await self._db.fetch_one("SELECT * FROM research.job WHERE job_id = %s", (job_id,))
        return None if row is None else _view(row)
