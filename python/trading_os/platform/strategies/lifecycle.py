"""Which status follows which, and who may record it (15 §6.2, 16 §4.1, 17 §1.3, ADR 0052).

A status above ``DRAFT`` is a claim that evidence exists; the history is append-only and the current status is its latest row.

    DRAFT → INSPECTED → BACKTESTED → VALIDATED → APPROVED → DEPLOYED
    any status but RETIRED → RETIRED (final)

Who records what:

* ``DRAFT`` — the version's creator, when the version is created (never afterwards);
* ``INSPECTED``, ``BACKTESTED`` — the service that produced the evidence (the inspector, the research worker), never a request;
* ``VALIDATED`` — needs the evidence of 17 §1.3 (final test, robustness, costs); the check is written with the research lots (E), so
  until then the API refuses it, and the database keeps it to the owning role;
* ``APPROVED`` — a person: ``strategy:approve`` and a strengthened gesture (the passphrase), never an agent;
* ``DEPLOYED`` — the deployment service (lot G), not a request;
* ``RETIRED`` — a person: ``strategy:retire``.

The database says the same on its side (migrations 0007 and 0008): an agent's role inserts ``DRAFT`` only, the research worker's
``DRAFT``, ``INSPECTED`` and ``BACKTESTED``; everything else is the owning role's.
"""

from __future__ import annotations

from trading_os.governance.capabilities import Capability
from trading_os.governance.principals import Principal, require
from trading_os.platform.strategies.models import ActorKind, StrategyVersionStatus
from trading_os.shared.errors import Forbidden, IllegalTransition

S = StrategyVersionStatus
FORWARD: tuple[StrategyVersionStatus, ...] = (S.DRAFT, S.INSPECTED, S.BACKTESTED, S.VALIDATED, S.APPROVED, S.DEPLOYED)
GESTURE_STATUSES = frozenset({S.APPROVED})


class StatusNotByRequest(Forbidden):
    code = "status_not_by_request"


class EvidenceMissing(Forbidden):
    code = "evidence_missing"


class StatusTransitionRefused(IllegalTransition):
    code = "status_transition_refused"


def actor_kind(principal: Principal) -> ActorKind:
    return "system" if principal.kind == "service" else principal.kind


def check_transition(current: StrategyVersionStatus, new: StrategyVersionStatus) -> None:
    if current is S.RETIRED:
        raise StatusTransitionRefused("a RETIRED version stays retired: register a new version instead")
    if new is S.RETIRED:
        return
    if new is S.DRAFT or FORWARD.index(new) != FORWARD.index(current) + 1:
        expected = FORWARD[FORWARD.index(current) + 1] if current is not S.DEPLOYED else None
        follows = f"only {expected.value} or RETIRED" if expected else "only RETIRED"
        raise StatusTransitionRefused(
            f"{new.value} cannot follow {current.value}: {follows} can",
            details={"current": current.value, "requested": new.value},
        )


def check_requested(principal: Principal, new: StrategyVersionStatus) -> None:
    """A status asked for through the API: who may ask for it (the transition is checked separately)."""
    if new is S.APPROVED:
        require(principal, Capability.STRATEGY_APPROVE)
    elif new is S.RETIRED:
        require(principal, Capability.STRATEGY_RETIRE)
    elif new is S.VALIDATED:
        raise EvidenceMissing(
            "VALIDATED needs the evidence of 17 §1.3 (final test, robustness, costs): it is recorded once that evidence exists"
        )
    else:
        raise StatusNotByRequest(
            f"{new.value} is recorded by the service that produces it, not asked for",
            details={"status": new.value},
        )
