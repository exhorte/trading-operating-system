"""The Data Center against a real PostgreSQL (lot E1). Acceptance (21, E1): a synthetic dataset is marked and refused as evidence; a
quality ``fail`` makes no dataset. Also: the import runs as a ``data.import`` job in a research worker, under the research role; the same
content is the same dataset; partitions are a person's; the preview never shows ``FINAL_TEST``."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from trading_os.app.data_jobs import DATA_IMPORT, QueuePort, data_import_handler
from trading_os.app.worker_container import job_kinds
from trading_os.governance.capabilities import Capability
from trading_os.governance.principals import OWNER, CapabilityMissing, Principal, database_role
from trading_os.infrastructure.database.pool import Database, acting_as
from trading_os.platform.data.models import DatasetImportRequest, PartitionsRequest
from trading_os.platform.data.service import (
    DataCenter,
    FinalTestLocked,
    HumanOnly,
    PartitionsAlreadyDeclared,
    SyntheticDataNotEvidence,
    require_evidence_grade,
)
from trading_os.runtime.jobs.queue import JobQueue
from trading_os.runtime.jobs.worker import Worker
from trading_os.shared.errors import ValidationFailed

pytestmark = pytest.mark.db

MONDAY = datetime(2026, 11, 16, tzinfo=UTC)
AGENT = Principal("agent", "agent:data-01", frozenset({Capability.READ_PLATFORM, Capability.DATA_IMPORT}))


def synthetic(days: int = 3, seed: int = 1) -> DatasetImportRequest:
    return DatasetImportRequest.model_validate(
        {"name": "synthetic XAUUSD", "symbol": "XAUUSD", "kind": "quotes", "start": MONDAY,
         "end": MONDAY + timedelta(days=days), "source": {"source": "synthetic", "seed": seed}}
    )  # fmt: skip


@pytest.fixture
async def owner_db(fresh_database_url: str) -> AsyncIterator[Database]:
    db = Database(fresh_database_url, min_size=1, max_size=3)
    await db.open()
    try:
        yield db
    finally:
        await db.close()


@pytest.fixture
async def research_db(fresh_database_url: str) -> AsyncIterator[Database]:
    db = Database(fresh_database_url, min_size=1, max_size=3, role="tradingos_research")
    await db.open()
    try:
        yield db
    finally:
        await db.close()


def center(db: Database, tmp_path: Path, **extra: Any) -> DataCenter:
    (tmp_path / "imports").mkdir(exist_ok=True)
    return DataCenter(
        db,
        catalog_root=tmp_path / "catalog",
        imports_root=tmp_path / "imports",
        queue=QueuePort(JobQueue(db, job_kinds())),
        **extra,
    )


def window(start_day: int, end_day: int) -> dict[str, str]:
    return {"start": f"2026-11-{start_day:02d}T00:00:00Z", "end": f"2026-11-{end_day:02d}T00:00:00Z"}


# ----- import ----------------------------------------------------------------------------------------------------------------------
async def test_an_agent_queues_a_synthetic_import_a_worker_runs_it_and_the_dataset_is_marked_and_never_evidence(
    owner_db: Database, research_db: Database, tmp_path: Path
) -> None:
    core = center(owner_db, tmp_path)
    with acting_as(database_role(AGENT)):
        accepted = await core.request_import(AGENT, synthetic())
        again = await core.request_import(AGENT, synthetic())
    assert again.job_id == accepted.job_id  # the same request by the same caller is the same job

    worker_side = center(research_db, tmp_path)
    assert isinstance(worker_side.queue, QueuePort)
    worker = Worker(
        worker_side.queue.queue, {DATA_IMPORT.name: data_import_handler(worker_side)}, worker_id="worker:test"
    )
    assert await worker.run_once()
    with acting_as(database_role(AGENT)):
        job = await core.import_job(accepted.job_id)
    assert job.status == "succeeded" and job.result is not None and job.result.created, job
    dataset = await core.dataset(job.result.dataset_id or "")
    assert dataset.synthetic and dataset.source == "synthetic" and dataset.status == "ACTIVE"
    assert dataset.quality["verdict"] == "pass" and dataset.row_count == job.result.report.rows
    assert core.catalog().verify(dataset.dataset_id)
    with pytest.raises(SyntheticDataNotEvidence):
        require_evidence_grade(dataset)

    same = await worker_side.run_import(synthetic())  # the same content again: that dataset, no second copy
    assert same.dataset_id == dataset.dataset_id and not same.created
    assert [d.dataset_id for d in await core.datasets(synthetic=True)] == [dataset.dataset_id]


async def test_a_quality_failure_makes_no_dataset_and_leaves_no_file(owner_db: Database, tmp_path: Path) -> None:
    data = center(owner_db, tmp_path)
    (tmp_path / "imports" / "crossed.csv").write_text(
        "time,bid,ask\n2026-11-17T10:00:00Z,2300.5,2300.1\n2026-11-17T10:00:01Z,2300.2,2300.4\n"
    )
    request = DatasetImportRequest.model_validate(
        {"name": "crossed", "symbol": "XAUUSD", "kind": "quotes", "source": {"source": "csv", "path": "crossed.csv"}}
    )
    result = await data.run_import(request)
    assert result.dataset_id is None and result.verdict == "fail"
    assert [(i.check, i.count) for i in result.report.issues] == [("crossed_quote", 1)]
    assert await data.datasets() == []
    assert data.catalog().size_bytes() == 0


async def test_a_missing_file_is_refused_when_asked_not_in_a_worker(owner_db: Database, tmp_path: Path) -> None:
    data = center(owner_db, tmp_path)
    request = DatasetImportRequest.model_validate(
        {"name": "x", "symbol": "XAUUSD", "kind": "quotes", "source": {"source": "csv", "path": "nope.csv"}}
    )
    with pytest.raises(Exception, match=r"no file nope\.csv"):
        await data.request_import(OWNER, request)


# ----- a person's gestures ---------------------------------------------------------------------------------------------------------
async def test_partitions_are_a_persons_declared_once_in_order_and_the_preview_never_shows_final_test(
    owner_db: Database, tmp_path: Path
) -> None:
    data = center(owner_db, tmp_path)
    dataset_id = (await data.run_import(synthetic(days=4))).dataset_id
    assert dataset_id is not None
    partitions = PartitionsRequest.model_validate(
        {"train": window(16, 18), "validation": window(18, 19), "finalTest": window(19, 20)}
    )
    with acting_as(database_role(AGENT)), pytest.raises(CapabilityMissing):
        await data.declare_partitions(AGENT, dataset_id, partitions)
    backwards = PartitionsRequest.model_validate(
        {"train": window(18, 19), "validation": window(16, 18), "finalTest": window(19, 20)}
    )
    with pytest.raises(ValidationFailed) as refused:
        await data.declare_partitions(OWNER, dataset_id, backwards)
    assert refused.value.code == "partition_order"
    declared = await data.declare_partitions(OWNER, dataset_id, partitions)
    assert [p.partition for p in declared.partitions] == ["TRAIN", "VALIDATION", "FINAL_TEST"]
    with pytest.raises(PartitionsAlreadyDeclared):
        await data.declare_partitions(OWNER, dataset_id, partitions)

    final_start = datetime(2026, 11, 19, tzinfo=UTC)
    default = await data.preview(dataset_id, limit=10_000)
    assert default.truncated and all(r.ts < final_start for r in default.rows)
    with pytest.raises(FinalTestLocked):
        await data.preview(dataset_id, start=final_start, end=final_start + timedelta(hours=1))
    before = await data.preview(
        dataset_id, start=final_start - timedelta(hours=3), end=final_start - timedelta(hours=2), limit=5
    )
    assert len(before.rows) == 5 and set(before.rows[0].values) == {"bid", "ask"}


async def test_archiving_is_a_persons_decision(owner_db: Database, tmp_path: Path) -> None:
    data = center(owner_db, tmp_path)
    dataset_id = (await data.run_import(synthetic(days=1))).dataset_id
    assert dataset_id is not None
    with pytest.raises(HumanOnly):
        await data.archive(AGENT, dataset_id, "tidy")
    archived = await data.archive(OWNER, dataset_id, "superseded by a real export")
    assert archived.status == "ARCHIVED"
    assert await data.datasets(status="ACTIVE") == []
