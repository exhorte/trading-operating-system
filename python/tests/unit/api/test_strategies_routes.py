"""Strategies, versions and configurations through the real application (lot D1, 15 §6.2): what the cockpit reads, what an agent may
do, and the strengthened gesture that APPROVED needs."""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

import pytest

from tests.support.api import Api
from tests.unit.api.test_governance_routes import agent_client
from trading_os.infrastructure.storage.artifacts import ArtifactStore
from trading_os.platform.strategies.artifacts import snapshot_folder
from trading_os.platform.strategies.models import StrategyVersionStatus as S
from trading_os.platform.strategies.registry import REGISTRAR, StrategyRegistry

pytestmark = pytest.mark.db

TEMPLATE = Path(__file__).resolve().parents[3] / "strategies" / "_template"
STATUS = "/api/strategy-versions/{version_id}/status"


@pytest.fixture
def registry(api: Api, tmp_path: Path) -> StrategyRegistry:
    """The application's registry, on an artifact store of the test's own."""
    registry = StrategyRegistry(api.app.state.container.db, ArtifactStore(tmp_path / "artifacts"))
    api.app.state.strategies = registry
    return registry


async def test_the_cockpit_reads_strategies_versions_and_the_parameter_schema(
    api: Api, registry: StrategyRegistry
) -> None:
    version_id = (await registry.register_folder(REGISTRAR, TEMPLATE)).version.version_id
    listed = (await api.get("/api/strategies")).json()
    assert [(s["strategyId"], s["latestVersion"]["versionNo"], s["latestVersion"]["status"]) for s in listed] == [
        ("template-ma-cross", 1, "DRAFT")
    ]
    assert (await api.get("/api/strategies", status="APPROVED")).json() == []
    detail = (await api.get("/api/strategies/template-ma-cross")).json()
    assert [v["versionId"] for v in detail["versions"]] == [version_id]
    view = (await api.get(f"/api/strategy-versions/{version_id}")).json()
    assert view["history"][0]["status"] == "DRAFT" and view["manifest"]["strategy"]["name"] == "template-ma-cross"
    schema = (await api.get(f"/api/strategy-versions/{version_id}/params-schema")).json()
    assert schema["properties"]["fast"]["default"] == 10
    missing = await api.get("/api/strategy-versions/ver_nope")
    assert missing.status_code == 404 and missing.json()["code"] == "version_not_found"


async def test_an_agent_proposes_versions_and_configurations_but_never_approves(
    api: Api, registry: StrategyRegistry, tmp_path: Path
) -> None:
    first = (await registry.register_folder(REGISTRAR, TEMPLATE)).version.version_id
    variant = tmp_path / "variant"
    await asyncio.to_thread(shutil.copytree, TEMPLATE, variant, ignore=shutil.ignore_patterns("__pycache__"))
    (variant / "template_strategy" / "params.py").write_text(
        (TEMPLATE / "template_strategy" / "params.py").read_text(encoding="utf-8") + "\n# variant\n", encoding="utf-8"
    )
    sha = (await asyncio.to_thread(snapshot_folder, registry.store, variant)).code_sha256
    client, _, _ = await agent_client(api, "read:platform", "strategy:version:create")
    async with client:
        made = await client.post(
            "/api/strategies/template-ma-cross/versions",
            json={"artifactSha256": sha, "parentVersionId": first, "changes": "a variant"},
        )
        assert made.status_code == 201, made.text
        version = made.json()["version"]
        assert made.json()["created"] and version["authorKind"] == "agent" and version["author"] == "agent:probe"
        config = await client.post(
            f"/api/strategy-versions/{version['versionId']}/configs", json={"params": {"fast": 8}}
        )
        assert config.status_code == 201 and config.json()["params"]["slow"] == 30
        bad = await client.post(f"/api/strategy-versions/{version['versionId']}/configs", json={"params": {"fast": 99}})
        assert bad.status_code == 422 and bad.json()["code"] == "params_invalid"
        await registry.record_status(REGISTRAR, version["versionId"], S.INSPECTED)
        for status in ("APPROVED", "RETIRED"):
            refused = await client.post(STATUS.format(version_id=version["versionId"]), json={"status": status})
            assert refused.status_code == 403 and refused.json()["code"] == "capability_missing", refused.text
        evidence = await client.post(STATUS.format(version_id=version["versionId"]), json={"status": "BACKTESTED"})
        assert evidence.status_code == 403 and evidence.json()["code"] == "status_not_by_request"
    assert (await registry.version(version["versionId"])).status is S.INSPECTED


async def test_approved_needs_the_gesture_for_this_very_body(api: Api, registry: StrategyRegistry) -> None:
    version_id = (await registry.register_folder(REGISTRAR, TEMPLATE)).version.version_id
    path = STATUS.format(version_id=version_id)
    early = await api.post(path, {"status": "APPROVED"})
    assert early.status_code == 409 and early.json()["code"] == "status_transition_refused"
    validated = await api.post(path, {"status": "VALIDATED"})
    assert validated.status_code == 403 and validated.json()["code"] == "evidence_missing"
    for status in (S.INSPECTED, S.BACKTESTED, S.VALIDATED):
        await registry.record_status(REGISTRAR, version_id, status)
    without = await api.post(path, {"status": "APPROVED"})
    assert without.status_code == 403 and without.json()["code"] == "gesture_required"
    approved = await api.post_with_gesture(STATUS, path, {"status": "APPROVED", "reason": "report read"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["history"][-1]["note"].startswith("report read [gesture ")
    retired = await api.post(path, {"status": "RETIRED", "reason": "superseded"})
    assert retired.status_code == 200 and retired.json()["status"] == "RETIRED"
