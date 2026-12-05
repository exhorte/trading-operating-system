"""The strategy registry against a real PostgreSQL (lot D1). Acceptance (21, D1): a strategy registered twice is one version; APPROVED
is refused to an agent — by the registry and, underneath, by the database; the view ``strategy_version_current`` is what is served."""

from __future__ import annotations

import asyncio
import shutil
from collections.abc import AsyncIterator
from pathlib import Path

import psycopg
import pytest
from psycopg import errors

from tests.db.test_research_schema import as_role
from trading_os.cli.strategies import register_builtin, render
from trading_os.governance.capabilities import ALL_CAPABILITIES, Capability
from trading_os.governance.principals import OWNER, CapabilityMissing, Principal, database_role
from trading_os.infrastructure.database.pool import Database, acting_as
from trading_os.infrastructure.storage.artifacts import ArtifactStore
from trading_os.platform.strategies.artifacts import snapshot_folder, stored_strategy
from trading_os.platform.strategies.lifecycle import StatusNotByRequest, StatusTransitionRefused
from trading_os.platform.strategies.models import StrategyVersionStatus as S
from trading_os.platform.strategies.registry import (
    REGISTRAR,
    GestureNeeded,
    ParamsInvalid,
    StrategyRegistry,
    VersionRetired,
)
from trading_os.shared.errors import NotFound, ValidationFailed

pytestmark = pytest.mark.db

STRATEGIES = Path(__file__).resolve().parents[2] / "strategies"
TEMPLATE = STRATEGIES / "_template"
AGENT = Principal(
    "agent", "agent:research-01", frozenset({Capability.READ_PLATFORM, Capability.STRATEGY_VERSION_CREATE})
)


@pytest.fixture
async def registry(fresh_database_url: str, tmp_path: Path) -> AsyncIterator[StrategyRegistry]:
    db = Database(fresh_database_url, min_size=1, max_size=3)
    await db.open()
    try:
        yield StrategyRegistry(db, ArtifactStore(tmp_path / "artifacts"))
    finally:
        await db.close()


def changed_copy(tmp_path: Path, name: str = "variant") -> Path:
    folder = tmp_path / name
    shutil.copytree(TEMPLATE, folder, ignore=shutil.ignore_patterns("__pycache__"))
    with (folder / "template_strategy" / "strategy.py").open("a", encoding="utf-8") as f:
        f.write("\n# a change of code\n")
    return folder


async def to_validated(registry: StrategyRegistry, version_id: str) -> None:
    for status in (S.INSPECTED, S.BACKTESTED, S.VALIDATED):
        await registry.record_status(REGISTRAR, version_id, status, "evidence (test)")


# ----- versions --------------------------------------------------------------------------------------------------------------------
async def test_registered_twice_is_one_version_and_changed_code_is_the_next(
    registry: StrategyRegistry, tmp_path: Path
) -> None:
    first = await registry.register_folder(REGISTRAR, TEMPLATE)
    again = await registry.register_folder(REGISTRAR, TEMPLATE)
    assert first.created and not again.created
    assert again.version.version_id == first.version.version_id
    assert [v.version_no for v in await registry.versions("template-ma-cross")] == [1]

    second = await registry.register_folder(REGISTRAR, changed_copy(tmp_path))
    assert second.created and second.version.version_no == 2
    assert second.version.code_sha256 != first.version.code_sha256
    detail = await registry.strategy("template-ma-cross")
    assert [v.version_no for v in detail.versions] == [2, 1]
    assert detail.origin_kind == "builtin" and detail.license_status == "declared_by_user"


async def test_the_version_is_served_with_its_manifest_schema_and_the_current_status_of_the_view(
    registry: StrategyRegistry, fresh_database_url: str
) -> None:
    done = await registry.register_folder(REGISTRAR, TEMPLATE)
    view = await registry.version(done.version.version_id)
    assert view.status is S.DRAFT and [h.status for h in view.history] == [S.DRAFT]
    assert view.history[0].actor_kind == "system" and view.history[0].actor == REGISTRAR.id
    assert view.manifest["strategy"]["name"] == "template-ma-cross"
    assert set(view.param_schema["properties"]) >= {"fast", "slow", "stop_usd"}
    assert view.artifact_path == f"strategies/{view.code_sha256}" and registry.store.verify(
        stored_strategy(view.code_sha256)
    )
    await registry.record_status(REGISTRAR, view.version_id, S.INSPECTED, "inspector")
    with psycopg.connect(fresh_database_url) as conn:
        row = conn.execute(
            "SELECT status FROM research.strategy_version_current WHERE version_id = %s", (view.version_id,)
        ).fetchone()
    assert row == ("INSPECTED",)
    assert (await registry.version(view.version_id)).status is S.INSPECTED
    listed = await registry.strategies(status=S.INSPECTED)
    assert [s.strategy_id for s in listed] == ["template-ma-cross"]
    assert await registry.strategies(status=S.DRAFT) == []


async def test_a_version_from_a_stored_artifact_checks_its_strategy_and_its_parent(
    registry: StrategyRegistry, tmp_path: Path
) -> None:
    first = await registry.register_folder(REGISTRAR, TEMPLATE)
    variant = await asyncio.to_thread(snapshot_folder, registry.store, changed_copy(tmp_path))
    with acting_as(database_role(AGENT)):
        made = await registry.create_version(
            AGENT, "template-ma-cross", variant.code_sha256,
            parent_version_id=first.version.version_id, changes="a variant by an agent",
        )  # fmt: skip
    assert made.created and made.version.author_kind == "agent" and made.version.author == AGENT.id
    assert made.version.parent_version_id == first.version.version_id
    history = (await registry.version(made.version.version_id)).history
    assert [(h.status, h.actor_kind, h.note) for h in history] == [(S.DRAFT, "agent", "a variant by an agent")]
    with pytest.raises(NotFound):
        await registry.create_version(OWNER, "no-such-strategy", variant.code_sha256)
    with pytest.raises(ValidationFailed, match="not a version of"):
        await registry.create_version(OWNER, "template-ma-cross", variant.code_sha256, parent_version_id="ver_nope")


# ----- statuses --------------------------------------------------------------------------------------------------------------------
async def test_approved_is_refused_to_an_agent_by_the_registry_and_by_the_database(
    registry: StrategyRegistry, fresh_database_url: str
) -> None:
    version_id = (await registry.register_folder(REGISTRAR, TEMPLATE)).version.version_id
    await to_validated(registry, version_id)
    almighty = Principal(
        "agent", "agent:rogue", ALL_CAPABILITIES
    )  # even a token that claimed it (the issuer refuses that)

    async def gesture() -> str:
        return "gst_test"

    with acting_as(database_role(AGENT)):
        with pytest.raises(CapabilityMissing):
            await registry.request_status(AGENT, version_id, S.APPROVED, gesture=gesture)
        with pytest.raises(StatusNotByRequest):
            await registry.record_status(AGENT, version_id, S.APPROVED)
    with acting_as(database_role(almighty)), pytest.raises(errors.InsufficientPrivilege):
        await registry.request_status(almighty, version_id, S.APPROVED, gesture=gesture)
    with (
        psycopg.connect(fresh_database_url, autocommit=True) as conn,
        as_role(conn, "tradingos_agent"),
        pytest.raises(errors.InsufficientPrivilege),
    ):
        conn.execute(
            "INSERT INTO research.strategy_version_status (version_id, status, actor_kind, actor)"
            " VALUES (%s, 'APPROVED', 'agent', 'agent:rogue')",
            (version_id,),
        )
    assert (await registry.version(version_id)).status is S.VALIDATED


async def test_a_person_approves_with_a_gesture_then_retires_and_a_retired_version_takes_no_configuration(
    registry: StrategyRegistry,
) -> None:
    version_id = (await registry.register_folder(REGISTRAR, TEMPLATE)).version.version_id
    used: list[str] = []

    async def gesture() -> str:
        used.append("gst_1")
        return "gst_1"

    with pytest.raises(StatusTransitionRefused):  # DRAFT cannot become APPROVED, and the gesture is not used up
        await registry.request_status(OWNER, version_id, S.APPROVED, gesture=gesture)
    assert used == []
    await to_validated(registry, version_id)
    with pytest.raises(GestureNeeded):
        await registry.request_status(OWNER, version_id, S.APPROVED)
    approved = await registry.request_status(OWNER, version_id, S.APPROVED, "read the report", gesture=gesture)
    assert approved.status is S.APPROVED and used == ["gst_1"]
    assert approved.history[-1].note == "read the report [gesture gst_1]"
    assert approved.history[-1].actor_kind == "human"
    retired = await registry.request_status(OWNER, version_id, S.RETIRED, "superseded")
    assert [h.status for h in retired.history] == [
        S.DRAFT,
        S.INSPECTED,
        S.BACKTESTED,
        S.VALIDATED,
        S.APPROVED,
        S.RETIRED,
    ]
    with pytest.raises(StatusTransitionRefused):
        await registry.record_status(REGISTRAR, version_id, S.DEPLOYED)
    with pytest.raises(VersionRetired):
        await registry.add_config(OWNER, version_id, {})


# ----- configurations --------------------------------------------------------------------------------------------------------------
async def test_a_configuration_is_checked_completed_and_the_same_values_are_the_same_configuration(
    registry: StrategyRegistry,
) -> None:
    version_id = (await registry.register_folder(REGISTRAR, TEMPLATE)).version.version_id
    with acting_as(database_role(AGENT)):
        config, created = await registry.add_config(AGENT, version_id, {"fast": 8, "stop_usd": 6}, "agent's try")
    assert created and config.author_kind == "agent"
    assert config.params["slow"] == 30 and config.params["stop_usd"] == 6.0  # completed from the schema's defaults
    same, created_again = await registry.add_config(OWNER, version_id, {"stop_usd": 6.0, "fast": 8, "slow": 30})
    assert not created_again and same.config_id == config.config_id
    with pytest.raises(ParamsInvalid) as refused:
        await registry.add_config(OWNER, version_id, {"fast": 1, "unknown": True})
    locs = {tuple(e["loc"]) for e in refused.value.details["errors"]}
    assert ("fast",) in locs
    assert [c.config_id for c in await registry.configs(version_id)] == [config.config_id]


# ----- the command line ------------------------------------------------------------------------------------------------------------
async def test_register_builtin_twice_registers_once(fresh_database_url: str, tmp_path: Path) -> None:
    kwargs = {"strategies_root": STRATEGIES, "artifacts_root": tmp_path / "artifacts", "names": ("_template",)}
    first = await register_builtin(fresh_database_url, **kwargs)  # type: ignore[arg-type]
    second = await register_builtin(fresh_database_url, **kwargs)  # type: ignore[arg-type]
    assert [r.created for r in first + second] == [True, False]
    assert first[0].version.version_id == second[0].version.version_id
    assert "already registered, unchanged" in render(second)[0]
    assert await register_builtin(fresh_database_url, strategies_root=STRATEGIES, artifacts_root=tmp_path / "a2") == []
