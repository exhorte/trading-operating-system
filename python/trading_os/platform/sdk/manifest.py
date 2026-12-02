"""Strategy manifest (15 §2.2): ``strategy.toml`` at the root of a strategy artefact, read into ``StrategyManifest``.

The manifest says what the strategy is (stable name, entry point, parameter model, framework, licence) and what it needs (instruments,
data, timeframes, warm-up, order types, venue features, locked dependencies, state schema). It is validated strictly: an unknown key is an
error, not an ignored field (15 §0). No engine import.

``load_entrypoint`` imports a class named by the manifest from the artefact's own folder. It runs the strategy's module code: it is for
house strategies and for an isolated runner process, never for an artefact nobody inspected.
"""

from __future__ import annotations

import importlib
import re
import sys
import tomllib
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from trading_os.platform.engine.manifest import config_hash

MANIFEST_FILE = "strategy.toml"
SCHEMA_VERSION = 1
TIMEFRAMES = ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
_REF = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*:[A-Za-z_][A-Za-z0-9_]*$")
_DATA = re.compile(r"^(quotes|trades|bars:(" + "|".join(TIMEFRAMES) + "))$")
_DURATION = re.compile(r"^P(?:(?P<d>\d+)D)?(?:T(?:(?P<h>\d+)H)?(?:(?P<m>\d+)M)?(?:(?P<s>\d+)S)?)?$")
_LOCKED_DEP = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*==[^\s]+ --hash=sha256:[0-9a-f]{64}$")


class ManifestError(ValueError):
    """``strategy.toml`` is missing, unreadable or invalid. ``code`` is stable (15 §8): ``manifest_invalid``."""

    code = "manifest_invalid"


def parse_duration(text: str) -> timedelta:
    """ISO 8601 durations in days, hours, minutes, seconds (``P10D``, ``PT4H``, ``P1DT12H``). Months and years are ambiguous: refused."""
    match = _DURATION.match(text)
    if match is None or text in ("P", "PT") or text.endswith("T"):
        raise ValueError(f"not an ISO 8601 duration in days/hours/minutes/seconds: {text!r}")
    parts = {k: int(v) if v else 0 for k, v in match.groupdict().items()}
    return timedelta(days=parts["d"], hours=parts["h"], minutes=parts["m"], seconds=parts["s"])


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)


class StrategySection(_Strict):
    name: str
    display: str = Field(min_length=1, max_length=120)
    entrypoint: str
    params: str
    framework: Literal["nautilus", "jesse", "backtrader", "freqtrade"] = "nautilus"
    license: str = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        if not _NAME.match(value):
            raise ValueError("name must be 2-63 characters of [a-z0-9-], starting with a letter or a digit")
        return value

    @field_validator("entrypoint", "params")
    @classmethod
    def _ref(cls, value: str) -> str:
        if not _REF.match(value):
            raise ValueError("expected 'package.module:ClassName'")
        return value


class Requirements(_Strict):
    instruments: Annotated[tuple[str, ...], Field(min_length=1)]
    data: Annotated[tuple[str, ...], Field(min_length=1)]
    timeframes: tuple[str, ...] = ()
    warmup: str = "PT0S"
    order_types: tuple[Literal["market", "limit", "bracket", "oco"], ...] = ("bracket",)
    venue_features: tuple[Literal["hedging", "netting"], ...] = ()

    @field_validator("instruments")
    @classmethod
    def _instruments(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for symbol in value:
            # Platform symbols, never a broker's: "XAUUSD", not "XAUUSDm" (the instrument mapping adds the suffix).
            if not re.match(r"^[A-Z0-9]{3,12}$", symbol):
                raise ValueError(f"{symbol!r} is not a platform symbol (upper-case, no broker suffix)")
        return value

    @field_validator("data")
    @classmethod
    def _data(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for kind in value:
            if not _DATA.match(kind):
                raise ValueError(f"{kind!r}: expected quotes, trades or bars:<timeframe>")
        return value

    @field_validator("timeframes")
    @classmethod
    def _timeframes(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        unknown = [tf for tf in value if tf not in TIMEFRAMES]
        if unknown:
            raise ValueError(f"unknown timeframe(s) {unknown}; known: {TIMEFRAMES}")
        return value

    @field_validator("warmup")
    @classmethod
    def _warmup(cls, value: str) -> str:
        parse_duration(value)
        return value

    @property
    def warmup_duration(self) -> timedelta:
        return parse_duration(self.warmup)


class Dependencies(_Strict):
    python: tuple[str, ...] = ()

    @field_validator("python")
    @classmethod
    def _locked(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for dep in value:
            if not _LOCKED_DEP.match(dep):
                raise ValueError(f"{dep!r}: a dependency is pinned and hashed ('name==version --hash=sha256:<64 hex>')")
        return value


class StateSection(_Strict):
    schema_version: int = Field(default=1, ge=1, alias="schemaVersion")


class StrategyManifest(_Strict):
    schema_version: Literal[1] = Field(alias="schemaVersion")
    strategy: StrategySection
    requirements: Requirements
    dependencies: Dependencies = Dependencies()
    state: StateSection = StateSection()

    def sha256(self) -> str:
        """Fingerprint of the manifest's content (not of the file's bytes: comments and key order do not count)."""
        return config_hash(self.model_dump(mode="json", by_alias=True))


def parse_manifest(data: dict[str, Any]) -> StrategyManifest:
    try:
        return StrategyManifest.model_validate(data)
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())
        raise ManifestError(f"invalid {MANIFEST_FILE}: {problems}") from exc


def load_manifest(root: Path) -> StrategyManifest:
    """Read ``<root>/strategy.toml``. ``root`` may also be the file itself."""
    path = root if root.is_file() else root / MANIFEST_FILE
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ManifestError(f"no {MANIFEST_FILE} in {root}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ManifestError(f"{path} is not valid TOML: {exc}") from exc
    return parse_manifest(data)


def load_entrypoint(root: Path, ref: str) -> Any:
    """Import ``package.module:Name`` from the artefact folder ``root``. Runs the module's code (see the module docstring).

    The module must come from ``root``: a module of the same name already imported from elsewhere is refused rather than reused, so
    two strategies with a package named alike cannot silently run each other's code.
    """
    if not _REF.match(ref):
        raise ManifestError(f"{ref!r}: expected 'package.module:ClassName'")
    module_name, attr = ref.split(":")
    root = root.resolve()
    top = module_name.split(".")[0]
    loaded = sys.modules.get(top)
    if loaded is not None and not _comes_from(loaded, root):
        raise ManifestError(f"a module named {top!r} is already imported from elsewhere: refusing to mix artefacts")
    sys.path.insert(0, str(root))
    try:
        module = importlib.import_module(module_name)
    finally:
        sys.path.remove(str(root))
    if not _comes_from(module, root):
        raise ManifestError(f"{module_name!r} was not imported from {root}")
    try:
        return getattr(module, attr)
    except AttributeError as exc:
        raise ManifestError(f"{module_name!r} has no {attr!r}") from exc


def _comes_from(module: Any, root: Path) -> bool:
    locations = [getattr(module, "__file__", None), *list(getattr(module, "__path__", []) or [])]
    return any(loc is not None and Path(loc).resolve().is_relative_to(root) for loc in locations)
