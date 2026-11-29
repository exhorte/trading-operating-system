"""Who is calling, what a call requires, and the database role it runs under (ADR 0052 §1, §2, §4).

* The cockpit's caller is **the owner** (``human:owner``): the cockpit token proves the call comes from the cockpit, and the owner holds
  every capability — the gestures that engage money still ask for the passphrase on top (``service.py``).
* An agent's caller is ``agent:<name>``, with the capabilities of its token only. Its requests run under the ``tradingos_agent`` role
  with ``tradingos.principal_id`` set, so the database's own rules (0007, 0008) apply to them, not only the code's.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from trading_os.governance.capabilities import ALL_CAPABILITIES, Capability
from trading_os.shared.errors import Forbidden

PrincipalKind = Literal["human", "agent", "service"]

AGENT_ROLE = "tradingos_agent"
PRINCIPAL_SETTING = "tradingos.principal_id"


class CapabilityMissing(Forbidden):
    code = "capability_missing"


@dataclass(frozen=True)
class Principal:
    kind: PrincipalKind
    id: str  # "human:owner", "agent:research-01", "service:worker"
    capabilities: frozenset[Capability]

    def can(self, capability: Capability) -> bool:
        return capability in self.capabilities


OWNER = Principal("human", "human:owner", ALL_CAPABILITIES)


def require(principal: Principal | None, capability: Capability) -> None:
    if principal is None:
        raise CapabilityMissing(f"this operation needs {capability.value} and the call carries no principal")
    if not principal.can(capability):
        raise CapabilityMissing(
            f"{principal.id} does not hold {capability.value}", details={"capability": capability.value}
        )


def database_role(principal: Principal | None) -> tuple[str, dict[str, str]] | None:
    """The role and settings a principal's statements take (``SET LOCAL``); ``None``: the owner's own connection."""
    if principal is not None and principal.kind == "agent":
        return AGENT_ROLE, {PRINCIPAL_SETTING: principal.id}
    return None
