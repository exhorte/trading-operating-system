"""The ``data.import`` job (lot E1), wired here, in the composition root: the platform does not import the runtime (no new package cycle,
``tests/architecture/test_no_new_cycles.py``); ``QueuePort`` adapts the job queue to the Data Center's ``JobPort``.

The job: its payload is the import request, its result the dataset (or the quality failure and no dataset).

A refusal the request itself causes (a file missing or unreadable, a quota reached) fails the job at once, without retry; a database or
disk hiccup is retried by the queue (two attempts). A quality ``fail`` is a result, not an error: the job succeeds with
``datasetId: null`` and the report that says why.
"""

from __future__ import annotations

from typing import Any, cast

from pydantic import BaseModel

from trading_os.platform.data.models import DatasetImportRequest, ImportResult
from trading_os.platform.data.service import DATA_IMPORT_KIND
from trading_os.runtime.jobs.kinds import JobKind
from trading_os.runtime.jobs.queue import AuthorKind, JobAuthor, JobQueue, JobView
from trading_os.runtime.jobs.worker import Handler, JobFailure
from trading_os.shared.errors import TradingOsError, Unavailable

DATA_IMPORT = JobKind(DATA_IMPORT_KIND, DatasetImportRequest, ImportResult, heavy=True, max_attempts=2)


def data_import_handler(center: Any) -> Handler:
    async def handle(context: Any) -> ImportResult:
        request: DatasetImportRequest = context.payload
        try:
            result: ImportResult = await center.run_import(request)
        except Unavailable:
            raise
        except TradingOsError as error:
            raise JobFailure(error.code, error.safe_message, retryable=False) from error
        return result

    return handle


class QueuePort:
    """The job queue as the Data Center sees it (``platform.data.service.JobPort``)."""

    def __init__(self, queue: JobQueue) -> None:
        self.queue = queue

    async def submit(
        self, kind: str, payload: BaseModel, *, author_kind: str, author_id: str, idempotency_key: str
    ) -> tuple[str, str]:
        author = JobAuthor(cast(AuthorKind, author_kind), author_id)
        ref = await self.queue.enqueue(kind, payload, author=author, idempotency_key=idempotency_key)
        return ref.job_id, ref.status

    async def lookup(self, job_id: str) -> JobView | None:
        return await self.queue.get(job_id)
