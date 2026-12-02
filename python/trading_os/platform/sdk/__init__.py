"""Strategy SDK (15 §2): what a strategy may use — the base class, its manifest, its parameters, its view of the account, its exits.

A strategy imports from ``trading_os`` only this package (14, test ``test_strategy_imports``).

Parameters and manifests are engine-free: the registry and the inspector read them without NautilusTrader. The names that need the
engine (the base class, the engine's account view) are imported on first use only, so ``import trading_os.platform.sdk.manifest`` never
loads it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from trading_os.domain.primitives import Side
from trading_os.platform.engine.risk_gate import AccountSnapshot, EntryDecision
from trading_os.platform.sdk.manifest import ManifestError, StrategyManifest, load_entrypoint, load_manifest
from trading_os.platform.sdk.params import (
    InvalidParamsError,
    StrategyParams,
    config_sha256,
    params_json_schema,
    params_schema_sha256,
    validate_params,
)

if TYPE_CHECKING:
    from trading_os.platform.sdk.account import AccountView, EngineAccountView
    from trading_os.platform.sdk.strategy import (
        ExitPlan,
        ManagementResult,
        RecordedDecision,
        StateSchemaMismatchError,
        StateTooLargeError,
        StrategyFault,
        TradingOsStrategy,
    )

_ENGINE_BOUND = {
    "AccountView": "trading_os.platform.sdk.account",
    "EngineAccountView": "trading_os.platform.sdk.account",
    "ExitPlan": "trading_os.platform.sdk.strategy",
    "ManagementResult": "trading_os.platform.sdk.strategy",
    "RecordedDecision": "trading_os.platform.sdk.strategy",
    "StateSchemaMismatchError": "trading_os.platform.sdk.strategy",
    "StateTooLargeError": "trading_os.platform.sdk.strategy",
    "StrategyFault": "trading_os.platform.sdk.strategy",
    "TradingOsStrategy": "trading_os.platform.sdk.strategy",
}


def __getattr__(name: str) -> Any:
    module = _ENGINE_BOUND.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    import importlib

    return getattr(importlib.import_module(module), name)


__all__ = [
    "AccountSnapshot",
    "AccountView",
    "EngineAccountView",
    "EntryDecision",
    "ExitPlan",
    "InvalidParamsError",
    "ManagementResult",
    "ManifestError",
    "RecordedDecision",
    "Side",
    "StateSchemaMismatchError",
    "StateTooLargeError",
    "StrategyFault",
    "StrategyManifest",
    "StrategyParams",
    "TradingOsStrategy",
    "config_sha256",
    "load_entrypoint",
    "load_manifest",
    "params_json_schema",
    "params_schema_sha256",
    "validate_params",
]
