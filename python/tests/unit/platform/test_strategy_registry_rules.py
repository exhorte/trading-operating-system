"""The registry's rules that need no database (lot D1): the status ladder, who may ask for what, the parameter schema read in a child
process, and a configuration's fingerprint agreeing with the SDK's."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from trading_os.governance.capabilities import ALL_CAPABILITIES, Capability
from trading_os.governance.principals import OWNER, CapabilityMissing, Principal
from trading_os.infrastructure.storage.artifacts import ArtifactStore
from trading_os.platform.engine.manifest import config_hash
from trading_os.platform.sdk.manifest import load_entrypoint
from trading_os.platform.sdk.params import config_sha256, params_json_schema, validate_params
from trading_os.platform.strategies.artifacts import StrategyArtifactInvalid, snapshot_folder, stored_strategy
from trading_os.platform.strategies.lifecycle import (
    EvidenceMissing,
    StatusNotByRequest,
    StatusTransitionRefused,
    check_requested,
    check_transition,
)
from trading_os.platform.strategies.models import StrategyVersionStatus as S
from trading_os.platform.strategies.registry import builtin_folders, complete_params, license_status

STRATEGIES = Path(__file__).resolve().parents[3] / "strategies"
TEMPLATE = STRATEGIES / "_template"
AGENT = Principal("agent", "agent:probe", ALL_CAPABILITIES - {Capability.STRATEGY_APPROVE, Capability.STRATEGY_RETIRE})


# ----- the ladder ------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("current", "new"),
    [(S.DRAFT, S.INSPECTED), (S.INSPECTED, S.BACKTESTED), (S.BACKTESTED, S.VALIDATED), (S.VALIDATED, S.APPROVED),
     (S.APPROVED, S.DEPLOYED), (S.DRAFT, S.RETIRED), (S.DEPLOYED, S.RETIRED)],
)  # fmt: skip
def test_each_status_follows_the_one_before_and_any_can_retire(current: S, new: S) -> None:
    check_transition(current, new)


@pytest.mark.parametrize(
    ("current", "new"),
    [(S.DRAFT, S.APPROVED), (S.DRAFT, S.DRAFT), (S.VALIDATED, S.BACKTESTED), (S.INSPECTED, S.VALIDATED),
     (S.RETIRED, S.DRAFT), (S.RETIRED, S.RETIRED), (S.DEPLOYED, S.APPROVED)],
)  # fmt: skip
def test_no_status_is_skipped_none_goes_back_and_retired_is_final(current: S, new: S) -> None:
    with pytest.raises(StatusTransitionRefused):
        check_transition(current, new)


def test_approved_and_retired_are_a_persons_and_the_evidence_statuses_are_never_asked_for() -> None:
    check_requested(OWNER, S.APPROVED)
    check_requested(OWNER, S.RETIRED)
    for status in (S.APPROVED, S.RETIRED):
        with pytest.raises(CapabilityMissing):
            check_requested(AGENT, status)
    with pytest.raises(EvidenceMissing):
        check_requested(OWNER, S.VALIDATED)
    for status in (S.DRAFT, S.INSPECTED, S.BACKTESTED, S.DEPLOYED):
        with pytest.raises(StatusNotByRequest):
            check_requested(OWNER, status)


# ----- artifacts -------------------------------------------------------------------------------------------------------------------
def test_a_folder_becomes_an_artifact_whose_schema_is_read_in_a_child_process(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    snapshot = snapshot_folder(store, TEMPLATE)
    model = load_entrypoint(TEMPLATE, "template_strategy.params:TemplateParams")
    assert snapshot.param_schema == params_json_schema(model)
    assert snapshot.manifest.strategy.name == "template-ma-cross"
    assert snapshot.ref.rel_path == f"strategies/{snapshot.code_sha256}"
    assert not list(store.path(snapshot.ref).rglob("__pycache__"))  # nothing was written into the artifact
    assert snapshot_folder(store, TEMPLATE).code_sha256 == snapshot.code_sha256  # the same code, the same fingerprint


def test_a_folder_that_is_not_a_strategy_or_a_model_that_fails_is_refused(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    (tmp_path / "empty").mkdir()
    with pytest.raises(StrategyArtifactInvalid, match=r"strategy\.toml"):
        snapshot_folder(store, tmp_path / "empty")
    broken = tmp_path / "broken"
    shutil.copytree(TEMPLATE, broken, ignore=shutil.ignore_patterns("__pycache__"))
    (broken / "template_strategy" / "params.py").write_text("raise RuntimeError('boom at import')\n", encoding="utf-8")
    with pytest.raises(StrategyArtifactInvalid, match="boom at import"):
        snapshot_folder(store, broken)
    with pytest.raises(StrategyArtifactInvalid):
        stored_strategy("../" + "a" * 61)


def test_builtin_folders_leave_the_template_out_unless_named(tmp_path: Path) -> None:
    assert TEMPLATE not in builtin_folders(STRATEGIES)
    assert builtin_folders(STRATEGIES, ("_template",)) == [TEMPLATE]


# ----- configurations and licences -------------------------------------------------------------------------------------------------
def test_a_configuration_completed_from_the_schema_has_the_sdks_fingerprint() -> None:
    model = load_entrypoint(TEMPLATE, "template_strategy.params:TemplateParams")
    schema = params_json_schema(model)
    given = {"fast": 8, "stop_usd": 6}  # a whole number for a float field, as JSON often carries it
    complete = complete_params(schema, given)
    assert config_hash(complete) == config_sha256(validate_params(model, given))
    assert config_hash(complete_params(schema, {})) == config_sha256(validate_params(model, {}))


def test_the_licence_status_from_the_manifest_alone() -> None:
    assert license_status("LicenseRef-Proprietary-Exhorte") == "declared_by_user"
    assert license_status("MIT") == "permissive"
    assert license_status("GPL-3.0-only") == "copyleft"
    assert license_status("WTFPL") == "unknown"
