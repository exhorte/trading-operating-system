"""Every operation of the API declares the capability it requires (ADR 0052 §2, lot C6) — no database needed to say it."""

from __future__ import annotations

from typing import Any

from pydantic import SecretStr

from trading_os.api.capabilities import OPEN_OPERATIONS, ROUTE_CAPABILITIES
from trading_os.app.config import Settings
from trading_os.app.main import create_app
from trading_os.governance.capabilities import is_denied_to_agents


def spec() -> dict[str, Any]:
    settings = Settings(_env_file=None, database_url=SecretStr("postgresql://u@127.0.0.1:1/x"))
    return create_app(settings, start_engine=False).openapi()


def test_every_operation_says_its_capability_and_the_table_has_no_stale_line() -> None:
    operations = {f"{m.upper()} {p}": op for p, item in spec()["paths"].items() for m, op in item.items()}
    undeclared = [k for k in operations if k not in ROUTE_CAPABILITIES and k not in OPEN_OPERATIONS]
    assert undeclared == []
    assert all("x-capability" in op for op in operations.values())
    stale = [k for k in ROUTE_CAPABILITIES if k not in operations and not k.startswith("WS ")]
    assert stale == []
    assert operations["GET /api/system/health"]["x-capability"] == "open"


def test_every_write_to_money_or_rights_is_closed_to_agents() -> None:
    """Whatever an agent's token says, no POST, PUT, PATCH or DELETE of the kernel or of governance is open to it."""
    for key, capability in ROUTE_CAPABILITIES.items():
        method, path = key.split(" ", 1)
        kernel = path.startswith(("/api/accounts", "/api/active-account", "/api/autonomy", "/api/risk", "/api/execution",
                                  "/api/system/startup", "/api/governance/tokens", "/api/governance/passphrase"))  # fmt: skip
        if method in ("POST", "PUT", "PATCH", "DELETE") and kernel and path != "/api/accounts/rules-preview":
            assert is_denied_to_agents(capability.value), key
