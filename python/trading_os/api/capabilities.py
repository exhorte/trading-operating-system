"""The capability each operation of the API requires (ADR 0052 §2; docs/strategy-platform/15 §6.1, 19 §3).

One line per operation, keyed ``"METHOD /path/template"`` exactly as the route is declared. ``enforce_capability`` (an application-wide
dependency) refuses a call whose principal lacks it, **before** the route reads anything; an operation missing from this table is refused
too (fail closed), and ``tests/unit/api/test_capabilities_declared.py`` says which one. The OpenAPI document carries the same value as
``x-capability`` on every operation.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, WebSocketException
from fastapi.requests import HTTPConnection
from fastapi.routing import APIRoute, APIWebSocketRoute

from trading_os.governance.capabilities import Capability as C
from trading_os.governance.principals import CapabilityMissing, Principal, require

OPEN_OPERATIONS = frozenset({"GET /api/system/health", "HEAD /api/system/health"})

ROUTE_CAPABILITIES: dict[str, C] = {
    # system
    "GET /api/system/status": C.READ_SYSTEM,
    "GET /api/system/readiness": C.READ_SYSTEM,
    "GET /api/system/events": C.READ_AUDIT,
    "GET /api/system/incidents": C.READ_SYSTEM,
    "GET /api/system/live-metrics": C.READ_SYSTEM,
    "GET /api/system/startup": C.READ_SYSTEM,
    "POST /api/system/startup": C.FINANCE_RESUME,
    "POST /api/system/startup/authorize-automatic": C.FINANCE_RESUME,  # 410 since ADR 0044
    "GET /api/system/autopilot": C.READ_SYSTEM,
    "GET /api/system/center": C.READ_SYSTEM,
    "GET /api/system/mt5/terminals": C.READ_SYSTEM,
    # accounts
    "GET /api/accounts": C.READ_FINANCE,
    "POST /api/accounts": C.FINANCE_ACCOUNTS_WRITE,
    "POST /api/accounts/discover": C.FINANCE_ACCOUNTS_WRITE,
    "POST /api/accounts/rules-preview": C.READ_FINANCE,
    "GET /api/accounts/{account_id}/profile": C.READ_FINANCE,
    "GET /api/accounts/{account_id}/effective-policy": C.READ_FINANCE,
    "GET /api/accounts/{account_id}/provider-loss": C.READ_FINANCE,
    "GET /api/accounts/{account_id}": C.READ_FINANCE,
    "PATCH /api/accounts/{account_id}": C.FINANCE_ACCOUNTS_WRITE,
    "DELETE /api/accounts/{account_id}": C.FINANCE_ACCOUNTS_WRITE,
    "PUT /api/accounts/{account_id}/trading": C.FINANCE_ACCOUNTS_WRITE,
    "POST /api/accounts/{account_id}/connect": C.FINANCE_ACCOUNTS_WRITE,
    "POST /api/accounts/{account_id}/disconnect": C.FINANCE_ACCOUNTS_WRITE,
    "POST /api/accounts/{account_id}/reconnect": C.FINANCE_ACCOUNTS_WRITE,
    "GET /api/accounts/{account_id}/snapshot": C.READ_FINANCE,
    "GET /api/accounts/{account_id}/positions": C.READ_FINANCE,
    "GET /api/accounts/{account_id}/orders": C.READ_FINANCE,
    "GET /api/accounts/{account_id}/rules": C.READ_FINANCE,
    "POST /api/accounts/{account_id}/rules": C.FINANCE_RULES_WRITE,  # + strengthened gesture (ADR 0052 §5)
    "POST /api/accounts/{account_id}/rules/{version_id}/cancel": C.FINANCE_RULES_WRITE,
    "GET /api/accounts/{account_id}/credentials": C.READ_FINANCE,
    "PUT /api/accounts/{account_id}/credentials": C.FINANCE_ACCOUNTS_WRITE,
    "DELETE /api/accounts/{account_id}/credentials": C.FINANCE_ACCOUNTS_WRITE,
    "GET /api/active-account": C.READ_FINANCE,
    "PUT /api/active-account": C.FINANCE_ACCOUNTS_WRITE,
    # the account's state (ADR 0044, lot K1)
    "GET /api/accounts/{account_id}/state": C.READ_FINANCE,
    "POST /api/accounts/{account_id}/halt": C.FINANCE_HALT,
    "POST /api/accounts/{account_id}/resume": C.FINANCE_RESUME,  # + strengthened gesture (ADR 0052 §5)
    # autonomy (retired with ADR 0044, lot K1)
    "GET /api/autonomy/state": C.READ_FINANCE,
    "GET /api/autonomy/promotion": C.READ_FINANCE,
    "POST /api/autonomy/arm": C.FINANCE_RESUME,
    "POST /api/autonomy/renew": C.FINANCE_RESUME,
    "POST /api/autonomy/disarm": C.FINANCE_HALT,
    "POST /api/autonomy/halt": C.FINANCE_HALT,
    "GET /api/why-no-trade": C.READ_FINANCE,
    # risk
    "GET /api/risk/state": C.READ_FINANCE,
    "GET /api/risk/can-i-trade": C.READ_FINANCE,
    "POST /api/risk/evaluate": C.FINANCE_RISK_EVALUATE,
    "GET /api/risk/decisions": C.READ_FINANCE,
    "GET /api/risk/decisions/{decision_id}": C.READ_FINANCE,
    "GET /api/risk/lockouts": C.READ_FINANCE,
    "POST /api/risk/lockouts": C.FINANCE_HALT,
    "POST /api/risk/lockouts/{lockout_id}/acknowledge": C.FINANCE_RESUME,
    # execution
    "GET /api/execution/state": C.READ_FINANCE,
    "GET /api/execution/commands": C.READ_FINANCE,
    "POST /api/execution/commands": C.FINANCE_EXECUTION_SUBMIT,
    "GET /api/execution/commands/{command_id}": C.READ_FINANCE,
    "POST /api/execution/commands/{command_id}/confirm": C.FINANCE_EXECUTION_SUBMIT,
    "POST /api/execution/commands/{command_id}/cancel": C.FINANCE_EXECUTION_SUBMIT,
    "GET /api/execution/reconciliation": C.READ_FINANCE,
    "POST /api/execution/reconciliation/run": C.FINANCE_EXECUTION_SUBMIT,
    "GET /api/execution/close-all/preview": C.READ_FINANCE,
    "POST /api/execution/close-all": C.FINANCE_CLOSE_ALL,
    "GET /api/execution/close-all/{batch_id}": C.READ_FINANCE,
    "POST /api/execution/close-all/{batch_id}/verify": C.FINANCE_CLOSE_ALL,
    # market, journal, strategy, guardian
    "GET /api/market/calendar": C.READ_MARKET,
    "GET /api/market/quotes": C.READ_MARKET,
    "GET /api/market/{symbol}": C.READ_MARKET,
    "GET /api/market/{symbol}/candles": C.READ_MARKET,
    "GET /api/market/{symbol}/context": C.READ_MARKET,
    "GET /api/journal/trades": C.READ_FINANCE,
    "GET /api/journal/compliance": C.READ_FINANCE,
    "GET /api/journal/trades/{broker_position_id}": C.READ_FINANCE,
    "GET /api/journal/captures/{broker_position_id}": C.READ_FINANCE,
    "GET /api/strategy/proposals": C.READ_FINANCE,
    "GET /api/strategy/intents": C.READ_FINANCE,
    "GET /api/strategy/agreement": C.READ_FINANCE,
    "GET /api/guardian": C.READ_FINANCE,
    # governance (lot C6)
    "GET /api/governance/whoami": C.READ_SYSTEM,
    "POST /api/governance/gestures": C.GOVERNANCE_GESTURE,
    "GET /api/governance/gestures": C.READ_AUDIT,
    "GET /api/governance/passphrase": C.GOVERNANCE_PASSPHRASE,
    "POST /api/governance/passphrase": C.GOVERNANCE_PASSPHRASE,
    "GET /api/governance/tokens": C.GOVERNANCE_TOKENS,
    "POST /api/governance/tokens/{grant_id}/revoke": C.GOVERNANCE_TOKENS,
    # strategies, versions, configurations (lot D1, 15 §6.2)
    "GET /api/strategies": C.READ_PLATFORM,
    "GET /api/strategies/{strategy_id}": C.READ_PLATFORM,
    "GET /api/strategies/{strategy_id}/versions": C.READ_PLATFORM,
    "POST /api/strategies/{strategy_id}/versions": C.STRATEGY_VERSION_CREATE,
    "GET /api/strategy-versions/{version_id}": C.READ_PLATFORM,
    "GET /api/strategy-versions/{version_id}/params-schema": C.READ_PLATFORM,
    "GET /api/strategy-versions/{version_id}/configs": C.READ_PLATFORM,
    "POST /api/strategy-versions/{version_id}/configs": C.STRATEGY_VERSION_CREATE,
    # the route's own capability; APPROVED (strategy:approve + gesture) and RETIRED (strategy:retire) are checked by the registry
    "POST /api/strategy-versions/{version_id}/status": C.STRATEGY_VERSION_CREATE,
    # the Data Center (lot E1, 15 §6.3)
    "GET /api/data/sources": C.READ_PLATFORM,
    "GET /api/data/sessions": C.READ_PLATFORM,
    "POST /api/data/datasets/imports": C.DATA_IMPORT,
    "GET /api/data/datasets/imports/{job_id}": C.READ_PLATFORM,
    "GET /api/data/datasets": C.READ_PLATFORM,
    "GET /api/data/datasets/{dataset_id}": C.READ_PLATFORM,
    "GET /api/data/datasets/{dataset_id}/quality": C.READ_PLATFORM,
    "GET /api/data/datasets/{dataset_id}/preview": C.READ_PLATFORM,
    "POST /api/data/datasets/{dataset_id}/partitions": C.DATA_PARTITION_DECLARE,
    # the route's own capability; the Data Center then refuses anyone but a person
    "POST /api/data/datasets/{dataset_id}/archive": C.DATA_IMPORT,
    # the live stream
    "WS /ws": C.READ_FINANCE,
}


def operation_key(connection: HTTPConnection) -> str | None:
    route = connection.scope.get("route")
    if isinstance(route, APIWebSocketRoute):
        return f"WS {route.path}"
    if isinstance(route, APIRoute):
        method = connection.scope.get("method", "GET")
        return f"{'GET' if method == 'HEAD' else method} {route.path}"
    return None


def principal_of(connection: HTTPConnection) -> Principal | None:
    principal = connection.scope.get("state", {}).get("principal")
    return principal if isinstance(principal, Principal) else None


async def enforce_capability(connection: HTTPConnection) -> None:
    """Application-wide dependency: the route's capability, held by the call's principal — or a refusal before anything is read."""
    key = operation_key(connection)
    if key is None or key in OPEN_OPERATIONS:
        return
    capability = ROUTE_CAPABILITIES.get(key)
    try:
        if capability is None:
            raise CapabilityMissing(
                f"{key} declares no capability: it is refused until it does", code="capability_undeclared"
            )
        require(principal_of(connection), capability)
    except CapabilityMissing:
        if connection.scope["type"] == "websocket":
            raise WebSocketException(code=1008, reason="capability_missing") from None
        raise


def document_capabilities(app: FastAPI) -> None:
    """Every operation of the OpenAPI document says the capability it requires (``x-capability``)."""
    build = app.openapi

    def openapi() -> dict[str, Any]:
        schema = build()
        if schema.get("x-capabilities"):
            return schema
        for path, item in schema.get("paths", {}).items():
            for method, operation in item.items():
                key = f"{method.upper()} {path}"
                if key in OPEN_OPERATIONS:
                    operation["x-capability"] = "open"
                elif key in ROUTE_CAPABILITIES:
                    operation["x-capability"] = ROUTE_CAPABILITIES[key].value
        schema["x-capabilities"] = True
        return schema

    app.openapi = openapi  # type: ignore[method-assign]
