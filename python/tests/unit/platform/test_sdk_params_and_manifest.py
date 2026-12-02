"""SDK, engine-free part (lot C3-b): parameter models, their schema and fingerprints; ``strategy.toml`` and its strict reading."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Annotated

import pytest
from pydantic import Field

from trading_os.domain.primitives import Side
from trading_os.platform.engine.manifest import config_hash
from trading_os.platform.engine.risk_gate import EntryRequest
from trading_os.platform.sdk.manifest import (
    ManifestError,
    load_entrypoint,
    load_manifest,
    parse_duration,
    parse_manifest,
)
from trading_os.platform.sdk.params import (
    InvalidParamsError,
    StrategyParams,
    config_sha256,
    params_json_schema,
    params_schema_sha256,
    validate_params,
)

TEMPLATE = Path(__file__).resolve().parents[3] / "strategies" / "_template"


class Params(StrategyParams):
    stop_usd: Annotated[float, Field(ge=0.5, le=3.0)] = 1.0
    lookback: Annotated[int, Field(ge=2, le=50)] = 10


# ----- parameters -------------------------------------------------------------------------------------------------------
def test_values_inside_their_bounds_are_accepted_and_frozen() -> None:
    params = validate_params(Params, {"stop_usd": 2.5})
    assert isinstance(params, Params) and params.stop_usd == 2.5 and params.lookback == 10
    with pytest.raises(Exception):  # noqa: B017 - pydantic's frozen error
        params.stop_usd = 1.0  # type: ignore[misc]


@pytest.mark.parametrize("values", [{"stop_usd": 3.01}, {"lookback": 1}, {"lookback": "ten"}, {"unknown": 1}])
def test_a_value_outside_its_bounds_or_unknown_is_refused_never_clamped(values: dict[str, object]) -> None:
    with pytest.raises(InvalidParamsError) as caught:
        validate_params(Params, values)
    assert caught.value.code == "params_invalid"
    assert caught.value.errors


def test_the_json_schema_carries_the_bounds_for_the_form_and_the_optimiser() -> None:
    schema = params_json_schema(Params)
    assert schema["properties"]["stop_usd"]["minimum"] == 0.5
    assert schema["properties"]["stop_usd"]["maximum"] == 3.0
    assert schema["additionalProperties"] is False
    assert params_schema_sha256(Params) == params_schema_sha256(Params)


def test_a_configuration_fingerprint_ignores_key_order_and_follows_the_values() -> None:
    a = validate_params(Params, {"stop_usd": 2.0, "lookback": 12})
    b = validate_params(Params, {"lookback": 12, "stop_usd": 2.0})
    c = validate_params(Params, {"lookback": 13, "stop_usd": 2.0})
    assert config_sha256(a) == config_sha256(b) == config_hash({"lookback": 12, "stop_usd": 2.0})
    assert config_sha256(a) != config_sha256(c)


def test_a_risk_fraction_above_one_cannot_reach_the_gate() -> None:
    for bad in (0.0, -0.1, 1.01):
        with pytest.raises(ValueError):
            EntryRequest(side=Side.BUY, entry_price=100.0, stop_loss=99.0, spread=0.1, risk_fraction=bad)


# ----- manifest ---------------------------------------------------------------------------------------------------------
def manifest_dict(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "schemaVersion": 1,
        "strategy": {
            "name": "s01-sweep-aligned",
            "display": "S01",
            "entrypoint": "s01.strategy:S01Strategy",
            "params": "s01.params:S01Params",
            "license": "LicenseRef-Proprietary-Exhorte",
        },
        "requirements": {"instruments": ["XAUUSD"], "data": ["quotes", "bars:M5"], "warmup": "P10D"},
    }
    data.update(overrides)
    return data


def test_the_template_manifest_is_valid() -> None:
    manifest = load_manifest(TEMPLATE)
    assert manifest.strategy.name == "template-ma-cross"
    assert manifest.requirements.instruments == ("XAUUSD",)
    assert manifest.requirements.warmup_duration == timedelta(hours=3)
    assert manifest.state.schema_version == 1
    assert len(manifest.sha256()) == 64


def test_a_minimal_manifest_gets_its_defaults() -> None:
    manifest = parse_manifest(manifest_dict())
    assert manifest.strategy.framework == "nautilus"
    assert manifest.requirements.order_types == ("bracket",)
    assert manifest.dependencies.python == ()
    assert manifest.requirements.warmup_duration == timedelta(days=10)


@pytest.mark.parametrize(
    ("section", "key", "value"),
    [
        ("strategy", "name", "S01 Sweep"),  # upper case and space
        ("strategy", "entrypoint", "s01/strategy.py"),
        ("strategy", "framework", "lean"),
        ("requirements", "instruments", ["XAUUSDm"]),  # a broker symbol
        ("requirements", "data", ["ticks"]),
        ("requirements", "timeframes", ["M7"]),
        ("requirements", "warmup", "P1M"),  # a month is ambiguous
        ("requirements", "order_types", ["iceberg"]),
        ("strategy", "surprise", "x"),  # unknown key: an error, not an ignored field
    ],
)
def test_an_invalid_manifest_is_refused(section: str, key: str, value: object) -> None:
    data = manifest_dict()
    part = dict(data[section])  # type: ignore[call-overload]
    part[key] = value
    data[section] = part
    with pytest.raises(ManifestError) as caught:
        parse_manifest(data)
    assert caught.value.code == "manifest_invalid"


def test_dependencies_must_be_pinned_and_hashed() -> None:
    good = "numpy==2.5.5 --hash=sha256:" + "a" * 64
    assert parse_manifest(manifest_dict(dependencies={"python": [good]})).dependencies.python == (good,)
    for bad in ("numpy", "numpy>=2", "numpy==2.5.5"):
        with pytest.raises(ManifestError):
            parse_manifest(manifest_dict(dependencies={"python": [bad]}))


def test_a_wrong_schema_version_is_refused() -> None:
    with pytest.raises(ManifestError):
        parse_manifest(manifest_dict(schemaVersion=2))


def test_a_missing_or_broken_file_is_a_manifest_error(tmp_path: Path) -> None:
    with pytest.raises(ManifestError):
        load_manifest(tmp_path)
    (tmp_path / "strategy.toml").write_text("schemaVersion = [", encoding="utf-8")
    with pytest.raises(ManifestError):
        load_manifest(tmp_path)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("P10D", timedelta(days=10)),
        ("PT4H", timedelta(hours=4)),
        ("P1DT12H30M", timedelta(days=1, hours=12, minutes=30)),
    ],
)
def test_durations(text: str, expected: timedelta) -> None:
    assert parse_duration(text) == expected


@pytest.mark.parametrize("text", ["P", "PT", "P1Y", "10D", "P1DT"])
def test_bad_durations(text: str) -> None:
    with pytest.raises(ValueError):
        parse_duration(text)


def test_an_entrypoint_is_loaded_from_its_own_artefact_only(tmp_path: Path) -> None:
    pkg = tmp_path / "c3b_probe_pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "mod.py").write_text("class Thing:\n    pass\n", encoding="utf-8")
    assert load_entrypoint(tmp_path, "c3b_probe_pkg.mod:Thing").__name__ == "Thing"
    with pytest.raises(ManifestError):
        load_entrypoint(tmp_path, "c3b_probe_pkg.mod:Missing")
    other = tmp_path / "elsewhere"
    other.mkdir()
    # same package name, another artefact: refused rather than silently reusing the first one's code
    with pytest.raises(ManifestError):
        load_entrypoint(other, "c3b_probe_pkg.mod:Thing")
