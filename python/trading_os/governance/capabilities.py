"""The capabilities (docs/strategy-platform/19 §3) and the agents' deny list (ADR 0052 §3).

A capability names a business right, not a route. Every operation of the API requires exactly one (``api/capabilities.py``); the human
behind the cockpit holds them all; an agent holds what its token says — and a token for an agent can **never** carry a capability of the
deny list: refused here when the token is issued, and again by the database (migration 0009, ``governance.check_capability_token``).
Opening one of them to agents is a change of code and of ADR, not a setting.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum

from trading_os.shared.errors import ValidationFailed


class Capability(StrEnum):
    # reading
    READ_PLATFORM = "read:platform"
    READ_FINANCE = "read:finance"
    READ_MARKET = "read:market"
    READ_SYSTEM = "read:system"
    READ_AUDIT = "read:audit"
    # the strategy platform
    STRATEGY_IMPORT = "strategy:import"
    STRATEGY_VERSION_CREATE = "strategy:version:create"
    STRATEGY_INSPECT = "strategy:inspect"
    STRATEGY_APPROVE = "strategy:approve"
    STRATEGY_RETIRE = "strategy:retire"
    STRATEGY_LICENSE_DECLARE = "strategy:license:declare"
    # data and research
    DATA_IMPORT = "data:import"
    DATA_PARTITION_DECLARE = "data:partition:declare"
    RESEARCH_RUN = "research:run"
    RESEARCH_EXPERIMENT_REGISTER = "research:experiment:register"
    RESEARCH_FINAL_TEST = "research:final_test"
    # deployments and authorizations
    DEPLOY_SIMULATED = "deploy:simulated"
    DEPLOY_BROKER_OPERATE = "deploy:broker:operate"
    DEPLOY_STOP = "deploy:stop"
    AUTHORIZE_DEMO = "authorize:demo"
    AUTHORIZE_LIVE = "authorize:live"
    # the financial kernel (19 §3, completed in lot C6 to cover every existing route)
    FINANCE_ACCOUNTS_WRITE = "finance:accounts:write"
    FINANCE_RULES_WRITE = "finance:rules:write"
    FINANCE_EXECUTION_SUBMIT = "finance:execution:submit"
    FINANCE_RISK_EVALUATE = "finance:risk:evaluate"
    FINANCE_HALT = "finance:halt"
    FINANCE_RESUME = "finance:resume"
    FINANCE_CLOSE_ALL = "finance:close_all"
    # agents and governance
    AGENTS_MANAGE = "agents:manage"
    GOVERNANCE_GESTURE = "governance:gesture"
    GOVERNANCE_PASSPHRASE = "governance:passphrase"
    GOVERNANCE_TOKENS = "governance:tokens"


ALL_CAPABILITIES: frozenset[Capability] = frozenset(Capability)

AGENT_DENIED: frozenset[Capability] = frozenset(
    {
        Capability.STRATEGY_APPROVE,
        Capability.STRATEGY_RETIRE,
        Capability.STRATEGY_LICENSE_DECLARE,
        Capability.DATA_PARTITION_DECLARE,
        Capability.RESEARCH_FINAL_TEST,
        Capability.DEPLOY_BROKER_OPERATE,
        Capability.AGENTS_MANAGE,
    }
)
# Whole families closed to agents (ADR 0052 §3: ``authorize:*``, ``finance:*``, ``governance:*``). ``read:finance`` is not one of them.
AGENT_DENIED_PREFIXES: tuple[str, ...] = ("authorize:", "finance:", "governance:")


class NotGrantable(ValidationFailed):
    code = "capability_not_grantable"


def is_denied_to_agents(capability: str) -> bool:
    return capability in AGENT_DENIED or capability.startswith(AGENT_DENIED_PREFIXES)


def parse_capabilities(values: Iterable[str]) -> frozenset[Capability]:
    found: set[Capability] = set()
    for value in values:
        try:
            found.add(Capability(value))
        except ValueError:
            raise NotGrantable(f"unknown capability {value!r}") from None
    if not found:
        raise NotGrantable("a token carries at least one capability")
    return frozenset(found)


def assert_grantable(principal_kind: str, capabilities: Iterable[str]) -> frozenset[Capability]:
    """The capabilities a token for this kind of principal may carry — or a refusal naming the ones it may not."""
    parsed = parse_capabilities(capabilities)
    if principal_kind == "agent":
        refused = sorted(c.value for c in parsed if is_denied_to_agents(c.value))
        if refused:
            raise NotGrantable(
                f"an agent can never hold {', '.join(refused)} (ADR 0052 §3): opening it is a change of code and of ADR",
                details={"refused": refused},
            )
    elif principal_kind != "service":
        raise NotGrantable("tokens are for agents and services; the human acts through the cockpit")
    return parsed
