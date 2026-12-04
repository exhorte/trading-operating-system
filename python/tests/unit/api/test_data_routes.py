"""The Data Center through the real application (lot E1, 15 §6.3): what the cockpit reads, what an agent may do."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.support.api import Api
from tests.unit.api.test_governance_routes import agent_client
from trading_os.app.data_jobs import QueuePort
from trading_os.app.worker_container import job_kinds
from trading_os.platform.data.models import DatasetImportRequest
from trading_os.platform.data.service import DataCenter
from trading_os.runtime.jobs.queue import JobQueue

pytestmark = pytest.mark.db

IMPORT = {
    "name": "synthetic XAUUSD", "symbol": "XAUUSD", "kind": "quotes", "start": "2026-11-16T00:00:00Z",
    "end": "2026-11-17T00:00:00Z", "source": {"source": "synthetic", "seed": 3},
}  # fmt: skip


@pytest.fixture
def data(api: Api, tmp_path: Path) -> DataCenter:
    (tmp_path / "imports").mkdir()
    (tmp_path / "imports" / "ticks.csv").write_text("time,bid,ask\n")
    db = api.app.state.container.db
    center = DataCenter(
        db,
        catalog_root=tmp_path / "catalog",
        imports_root=tmp_path / "imports",
        queue=QueuePort(JobQueue(db, job_kinds())),
    )
    api.app.state.data = center
    return center


async def test_the_cockpit_imports_follows_the_job_and_reads_the_dataset(api: Api, data: DataCenter) -> None:
    sources = (await api.get("/api/data/sources")).json()
    assert {s["source"]: s["available"] for s in sources} == {
        "synthetic": True,
        "csv": True,
        "parquet": True,
        "mt5": False,
    }
    assert next(s for s in sources if s["source"] == "csv")["files"] == ["ticks.csv"]
    accepted = await api.post("/api/data/datasets/imports", IMPORT)
    assert accepted.status_code == 202, accepted.text
    job = (await api.get(f"/api/data/datasets/imports/{accepted.json()['jobId']}")).json()
    assert job["status"] == "queued" and job["result"] is None
    missing = await api.post("/api/data/datasets/imports", IMPORT | {"source": {"source": "csv", "path": "nope.csv"}})
    assert missing.status_code == 404 and missing.json()["code"] == "import_file_not_found"
    outside = await api.post("/api/data/datasets/imports", IMPORT | {"source": {"source": "csv", "path": "../x.csv"}})
    assert outside.status_code == 422

    result = await data.run_import(DatasetImportRequest.model_validate(IMPORT))  # what the worker does
    dataset_id = result.dataset_id
    listed = (await api.get("/api/data/datasets", synthetic="true")).json()
    assert [(d["datasetId"], d["synthetic"], d["status"]) for d in listed] == [(dataset_id, True, "ACTIVE")]
    assert (await api.get(f"/api/data/datasets/{dataset_id}/quality")).json()["verdict"] == "pass"
    preview = (await api.get(f"/api/data/datasets/{dataset_id}/preview", limit=3)).json()
    assert len(preview["rows"]) == 3 and preview["truncated"]
    calendar = (
        await api.get("/api/data/sessions", **{"from": "2026-11-20T00:00:00Z", "to": "2026-11-23T00:00:00Z"})
    ).json()
    assert calendar["closures"][0]["closedFrom"].startswith("2026-11-20T22:00:00")


async def test_an_agent_imports_but_neither_declares_partitions_nor_archives(api: Api, data: DataCenter) -> None:
    dataset_id = (await data.run_import(DatasetImportRequest.model_validate(IMPORT))).dataset_id
    client, _, _ = await agent_client(api, "read:platform", "data:import")
    async with client:
        accepted = await client.post("/api/data/datasets/imports", json=IMPORT | {"name": "the agent's"})
        assert accepted.status_code == 202, accepted.text
        mine = await client.get(f"/api/data/datasets/imports/{accepted.json()['jobId']}")
        assert mine.status_code == 200
        partitions = {
            "train": {"start": "2026-11-16T00:00:00Z", "end": "2026-11-16T08:00:00Z"},
            "validation": {"start": "2026-11-16T08:00:00Z", "end": "2026-11-16T16:00:00Z"},
            "finalTest": {"start": "2026-11-16T16:00:00Z", "end": "2026-11-16T22:00:00Z"},
        }
        refused = await client.post(f"/api/data/datasets/{dataset_id}/partitions", json=partitions)
        assert refused.status_code == 403 and refused.json()["code"] == "capability_missing"
        archive = await client.post(f"/api/data/datasets/{dataset_id}/archive", json={"reason": "tidy"})
        assert archive.status_code == 403 and archive.json()["code"] == "human_gesture_only"
    owners_job = await api.post("/api/data/datasets/imports", IMPORT | {"name": "the owner's"})
    async with (await agent_client(api, "read:platform"))[0] as other:
        hidden = await other.get(f"/api/data/datasets/imports/{owners_job.json()['jobId']}")
        assert hidden.status_code == 404  # an agent sees its own jobs only
    declared = await api.post(f"/api/data/datasets/{dataset_id}/partitions", partitions)
    assert declared.status_code == 201, declared.text
