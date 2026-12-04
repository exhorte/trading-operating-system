"""The Data Center's service (lot E1): what the API and the research worker call.

* **Import** — the API checks the request and queues a ``data.import`` job (an agent may, under its own role); a research worker runs it:
  connector → quality check and fingerprint, as the data streams → staging files → verdict. A ``fail`` writes nothing and returns
  the report; the same content (symbol, kind, fingerprint) already in the catalog is that dataset; otherwise the files go into place
  and the dataset row is written. The heavy parts run in a thread, and Arrow is imported only there: the core starts without it.
* **Preview** — at most 10 000 rows, and never inside ``FINAL_TEST`` once the partitions are declared (ADR 0047).
* **Partitions** — a person's declaration (``data:partition:declare``, never an agent's), immutable; the database checks the order.
* **Archive** — a person's, refused while a run uses the dataset.
* **Evidence** — ``require_evidence_grade`` refuses a synthetic dataset (``synthetic_data_not_evidence``); the evidence rules (F1) call it.
"""

from __future__ import annotations

import asyncio
import shutil
import stat
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

import psycopg
from pydantic import BaseModel

from trading_os.governance.capabilities import Capability
from trading_os.governance.principals import Principal, require
from trading_os.platform.data.models import (
    TIMEFRAME_SECONDS,
    CsvSource,
    DatasetImportRequest,
    DatasetView,
    ImportAccepted,
    ImportJob,
    ImportResult,
    ParquetSource,
    PartitionsRequest,
    Preview,
    PreviewRow,
    QualityReport,
    SourceDescription,
)
from trading_os.platform.data.paths import import_files, resolve_import_path
from trading_os.platform.data.repository import DatasetRepository
from trading_os.platform.data.sessions import DEFAULT_CALENDAR, MarketCalendar, from_ns, to_ns
from trading_os.shared.errors import Conflict, Forbidden, NotFound, ValidationFailed
from trading_os.shared.hashing import sha256_json
from trading_os.shared.ids import new_platform_id

DATA_IMPORT_KIND = "data.import"
PREVIEW_MAX_ROWS = 10_000
DEFAULT_QUOTA_BYTES = 20 * 2**30


class SyntheticDataNotEvidence(Forbidden):
    code = "synthetic_data_not_evidence"


class FinalTestLocked(Forbidden):
    code = "final_test_locked"


class PartitionsAlreadyDeclared(Conflict):
    code = "partitions_already_declared"


class DatasetInUse(Conflict):
    code = "dataset_in_use"


class HumanOnly(Forbidden):
    code = "human_gesture_only"


def require_evidence_grade(dataset: DatasetView) -> None:
    """A synthetic dataset proves nothing about a market: no status that claims evidence may rest on it (12 §8, 17 §1.3)."""
    if dataset.synthetic:
        raise SyntheticDataNotEvidence(f"{dataset.dataset_id} is synthetic: it is never evidence")


class JobPort(Protocol):
    """What the Data Center needs of the job queue (``runtime/jobs``), wired by the composition root (``app``): the platform never
    imports the runtime. ``submit`` returns the job's id and status; ``lookup`` a view with ``kind``, ``status``, ``result``…"""

    async def submit(
        self, kind: str, payload: BaseModel, *, author_kind: str, author_id: str, idempotency_key: str
    ) -> tuple[str, str]: ...

    async def lookup(self, job_id: str) -> Any | None: ...


def _actor_kind(principal: Principal) -> str:
    return "system" if principal.kind == "service" else principal.kind


class DataCenter:
    def __init__(
        self,
        db: Any,
        *,
        catalog_root: Path,
        imports_root: Path,
        quota_bytes: int = DEFAULT_QUOTA_BYTES,
        queue: JobPort | None = None,
        calendar: MarketCalendar = DEFAULT_CALENDAR,
    ) -> None:
        self.repo = DatasetRepository(db)
        self.catalog_root = catalog_root
        self.imports_root = imports_root
        self.quota_bytes = quota_bytes
        self.queue = queue
        self.calendar = calendar

    def catalog(self) -> Any:
        from trading_os.platform.data.catalog import Catalog

        return Catalog(self.catalog_root, quota_bytes=self.quota_bytes)

    # ------------------------------------------------------------------------------------------ sources
    def sources(self) -> list[SourceDescription]:
        files = import_files(self.imports_root)
        folder = self.imports_root.name
        return [
            SourceDescription(source="synthetic", available=True, detail="seeded random walk while the market is open; never evidence"),
            SourceDescription(
                source="csv", available=True, detail=f"files under {folder}/ (generic, or a MetaTrader export)",
                files=[f for f in files if f.lower().endswith((".csv", ".txt"))],
            ),
            SourceDescription(
                source="parquet", available=True, detail=f"files under {folder}/",
                files=[f for f in files if f.lower().endswith(".parquet")],
            ),
            SourceDescription(
                source="mt5", available=False,
                detail="not built yet: the import from the terminal (copy_ticks_range, copy_rates_range) needs an open MetaTrader",
            ),
        ]  # fmt: skip

    # ------------------------------------------------------------------------------------------ import (API side)
    async def request_import(self, principal: Principal, request: DatasetImportRequest) -> ImportAccepted:
        if self.queue is None:
            raise ValidationFailed("this process does not queue jobs", code="queue_unavailable")
        if isinstance(request.source, CsvSource | ParquetSource):
            resolve_import_path(self.imports_root, request.source.path)  # refused now, not in a worker later
        body = request.model_dump(mode="json", by_alias=True)
        job_id, status = await self.queue.submit(
            DATA_IMPORT_KIND,
            request,
            author_kind=_actor_kind(principal),
            author_id=principal.id,
            idempotency_key=f"{principal.id}:{sha256_json(body)}",
        )
        return ImportAccepted(job_id=job_id, status=status)

    async def import_job(self, job_id: str) -> ImportJob:
        """An import job; an agent sees only its own (the job table's row-level rule, migration 0008)."""
        view = await self.queue.lookup(job_id) if self.queue is not None else None
        if view is None or view.kind != DATA_IMPORT_KIND:
            raise NotFound(f"no import job {job_id!r}", code="job_not_found")
        return ImportJob(
            job_id=view.job_id, status=view.status, attempts=view.attempts, max_attempts=view.max_attempts,
            progress=view.progress, result=None if view.result is None else ImportResult.model_validate(view.result),
            error=view.error, created_at=view.created_at, finished_at=view.finished_at,
        )  # fmt: skip

    # ------------------------------------------------------------------------------------------ import (worker side)
    def _stage(self, request: DatasetImportRequest) -> tuple[Any, QualityReport, str]:
        from trading_os.platform.data.connectors import fetch
        from trading_os.platform.data.frames import ContentHasher
        from trading_os.platform.data.quality import QualityChecker

        catalog = self.catalog()
        staged = catalog.stage(request.kind)
        try:
            checker = QualityChecker(
                request.kind, calendar=self.calendar,
                timeframe_seconds=TIMEFRAME_SECONDS.get(request.timeframe or ""),
            )  # fmt: skip
            hasher = ContentHasher(request.kind)
            for batch in fetch(request, imports_root=self.imports_root, calendar=self.calendar):
                checker.update(batch)
                hasher.update(batch)
                staged.add(batch)
            staged.close()
        except BaseException:
            catalog.discard(staged)
            raise
        return staged, checker.report(), hasher.hexdigest()

    async def run_import(self, request: DatasetImportRequest) -> ImportResult:
        staged, report, content_sha256 = await asyncio.to_thread(self._stage, request)
        catalog = self.catalog()
        if report.verdict == "fail":
            catalog.discard(staged)
            return ImportResult(dataset_id=None, created=False, verdict="fail", report=report)
        existing = await self.repo.find_same(request.symbol, request.kind, content_sha256)
        if existing is not None:
            catalog.discard(staged)
            return ImportResult(dataset_id=existing, created=False, verdict=report.verdict, report=report)
        dataset_id = new_platform_id("ds")
        catalog_path = await asyncio.to_thread(catalog.commit, staged, dataset_id, content_sha256=content_sha256)
        source = request.source
        try:
            await self.repo.insert(
                {
                    "dataset_id": dataset_id, "name": request.name, "symbol": request.symbol, "kind": request.kind,
                    "source": source.source,
                    "source_detail": {**source.model_dump(mode="json", by_alias=True), "timeframe": request.timeframe,
                                      "calendar": self.calendar.name},
                    "timezone": getattr(source, "timezone", "UTC"), "row_count": report.rows,
                    "first_ts": report.first_ts, "last_ts": report.last_ts, "content_sha256": content_sha256,
                    "catalog_path": catalog_path, "quality": report.model_dump(mode="json", by_alias=True),
                    "synthetic": request.synthetic,
                },
            )  # fmt: skip
        except BaseException:
            _remove_tree(self.catalog_root / dataset_id)
            raise
        return ImportResult(dataset_id=dataset_id, created=True, verdict=report.verdict, report=report)

    # ------------------------------------------------------------------------------------------ reads
    async def datasets(
        self,
        *,
        symbol: str | None = None,
        kind: str | None = None,
        source: str | None = None,
        synthetic: bool | None = None,
        status: str | None = None,
    ) -> list[DatasetView]:
        return [
            d
            for d in await self.repo.datasets()
            if (symbol is None or d.symbol == symbol)
            and (kind is None or d.kind == kind)
            and (source is None or d.source == source)
            and (synthetic is None or d.synthetic == synthetic)
            and (status is None or d.status == status)
        ]

    async def dataset(self, dataset_id: str) -> DatasetView:
        found = await self.repo.dataset(dataset_id)
        if found is None:
            raise NotFound(f"no dataset {dataset_id!r}", code="dataset_not_found")
        return found

    async def quality(self, dataset_id: str) -> QualityReport:
        return QualityReport.model_validate((await self.dataset(dataset_id)).quality)

    async def preview(
        self, dataset_id: str, *, start: datetime | None = None, end: datetime | None = None, limit: int = 1000
    ) -> Preview:
        dataset = await self.dataset(dataset_id)
        limit = max(1, min(limit, PREVIEW_MAX_ROWS))
        start_ns = to_ns(start) if start else (to_ns(dataset.first_ts) if dataset.first_ts else 0)
        end_ns = to_ns(end) if end else (to_ns(dataset.last_ts) + 1 if dataset.last_ts else start_ns + 1)
        locked = next((p for p in dataset.partitions if p.partition == "FINAL_TEST"), None)
        if locked is not None:
            locked_from, locked_to = to_ns(locked.start), to_ns(locked.end)
            if start is None and end is None:
                end_ns = min(end_ns, locked_from)  # by default, what comes before the locked window
            elif start_ns < locked_to and end_ns > locked_from:
                raise FinalTestLocked(
                    "the preview never shows FINAL_TEST: its reads go through the partition guard, with a reason"
                )
        table = await asyncio.to_thread(self.catalog().read, dataset_id, start_ns, end_ns)
        truncated = table.num_rows > limit
        table = table.slice(0, limit)
        columns = {name: table.column(name).to_pylist() for name in table.column_names}
        rows = [
            PreviewRow(ts=from_ns(int(ts)), values={n: columns[n][i] for n in columns if n != "ts"})
            for i, ts in enumerate(columns["ts"])
        ]
        return Preview(dataset_id=dataset_id, kind=dataset.kind, rows=rows, truncated=truncated)

    # ------------------------------------------------------------------------------------------ a person's gestures
    async def declare_partitions(
        self, principal: Principal, dataset_id: str, request: PartitionsRequest
    ) -> DatasetView:
        require(principal, Capability.DATA_PARTITION_DECLARE)
        dataset = await self.dataset(dataset_id)
        if dataset.status != "ACTIVE":
            raise Conflict(f"{dataset_id} is {dataset.status}: partitions are declared on an active dataset")
        if dataset.partitions:
            raise PartitionsAlreadyDeclared(f"{dataset_id} already has its partitions: they never change")
        windows = [("TRAIN", request.train), ("VALIDATION", request.validation), ("FINAL_TEST", request.final_test)]
        if dataset.first_ts is not None and dataset.last_ts is not None:
            for name, window in windows:
                if window.end <= dataset.first_ts or window.start > dataset.last_ts:
                    raise ValidationFailed(f"{name} lies outside the dataset's data", code="partition_outside_data")
        try:
            await self.repo.insert_partitions(dataset_id, [(n, w.start, w.end) for n, w in windows])
        except psycopg.errors.CheckViolation as exc:
            raise ValidationFailed(
                "partitions follow each other in time: TRAIN, then VALIDATION, then FINAL_TEST, without overlap",
                code="partition_order",
            ) from exc
        except psycopg.errors.UniqueViolation as exc:
            raise PartitionsAlreadyDeclared(f"{dataset_id} already has its partitions: they never change") from exc
        return await self.dataset(dataset_id)

    async def archive(self, principal: Principal, dataset_id: str, reason: str) -> DatasetView:
        if principal.kind != "human":
            raise HumanOnly("archiving a dataset is a person's decision")
        dataset = await self.dataset(dataset_id)
        if dataset.status == "ARCHIVED":
            return dataset
        if await self.repo.active_runs(dataset_id):
            raise DatasetInUse(f"a run queued or running uses {dataset_id}: archive it once the run is over")
        await self.repo.insert_status(dataset_id, "ARCHIVED", "human", principal.id, reason)
        return await self.dataset(dataset_id)


def _remove_tree(folder: Path) -> None:
    """Only to undo a commit whose database row could not be written: the files are read-only, so they are made writable first."""
    if folder.is_dir():
        for path in folder.iterdir():
            path.chmod(stat.S_IWRITE | stat.S_IREAD)
        shutil.rmtree(folder, ignore_errors=True)
