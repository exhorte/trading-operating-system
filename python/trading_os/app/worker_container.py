"""The wiring of a research worker process (ADR 0051 §5; docs/strategy-platform/14 §2): the only place that builds one.

A worker connects with the core's database URL but every session takes the ``tradingos_research`` role (``SET ROLE``): what the
database refuses that role — an authorization, an approval, anything outside the ``research`` schema — it refuses this process too.
"""

from __future__ import annotations

import os
import socket
from dataclasses import dataclass

from trading_os.app.config import REPO_ROOT, Settings
from trading_os.app.data_jobs import DATA_IMPORT, QueuePort, data_import_handler
from trading_os.infrastructure.database.pool import Database
from trading_os.platform.data.service import DataCenter
from trading_os.runtime.jobs.kinds import SYSTEM_NOOP, JobKinds, noop_handler
from trading_os.runtime.jobs.queue import JobQueue
from trading_os.runtime.jobs.quiet_window import DailyQuietWindows
from trading_os.runtime.jobs.worker import Handler, Worker
from trading_os.shared.errors import ValidationFailed

RESEARCH_ROLE = "tradingos_research"


def default_parallelism() -> int:
    return max(1, (os.cpu_count() or 2) - 2)


@dataclass(frozen=True)
class WorkerProcess:
    db: Database
    queue: JobQueue
    worker: Worker


def job_kinds() -> JobKinds:
    """The kinds every process knows: the runtime's own and the platform's (E1: ``data.import``). Assembled here, in the composition
    root, so that the runtime never imports the platform."""
    return JobKinds([SYSTEM_NOOP, DATA_IMPORT])


def data_center(settings: Settings, db: Database, queue: JobQueue | None) -> DataCenter:
    """The Data Center of a process: the catalog and the import folder under ``var/``, the quota from the settings."""
    return DataCenter(
        db,
        catalog_root=REPO_ROOT / "var" / "catalog",
        imports_root=REPO_ROOT / "var" / "imports",
        quota_bytes=int(settings.research_catalog_quota_gb * 2**30),
        queue=None if queue is None else QueuePort(queue),
    )


def build_worker(settings: Settings, *, db: Database | None = None, worker_id: str | None = None) -> WorkerProcess:
    parallel = settings.research_max_parallel or default_parallelism()
    if db is None:
        if settings.database_url is None:
            raise ValidationFailed("DATABASE_URL is not configured", code="database_not_configured")
        db = Database(settings.database_url.get_secret_value(), max_size=parallel + 2, role=RESEARCH_ROLE)
    kinds = job_kinds()
    queue = JobQueue(db, kinds)
    handlers: dict[str, Handler] = {
        SYSTEM_NOOP.name: noop_handler,
        DATA_IMPORT.name: data_import_handler(data_center(settings, db, queue)),
    }
    worker = Worker(
        queue,
        handlers,
        worker_id=worker_id or f"worker:{socket.gethostname()}:{os.getpid()}",
        max_parallel=parallel,
        quiet=DailyQuietWindows.parse(settings.research_quiet_windows, settings.research_quiet_timezone),
    )
    return WorkerProcess(db=db, queue=queue, worker=worker)
