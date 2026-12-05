"""The state of the trading account: ``AUTONOMOUS`` or ``HALTED`` (ADR 0044, lot K1).

There is no ladder any more. The system trades by itself, by the configured strategy and inside the Risk Engine's limits, or it is
halted:

* **AUTONOMOUS** — entries may reach the broker, *provided* the sixteen readiness checks are green and the Risk Engine agrees. A red
  check blocks new entries (like the supervisor's SAFE); it does not change the state.
* **HALTED** — the emergency stop: no new entry, the execution agent's kill switch is pulled. Exits by a human gesture stay open
  (ADR 0033). Leaving it is a human gesture, and lands back on AUTONOMOUS.

A real-money account is HALTED in a process until a person resumes it there, with the passphrase (ADR 0044 §4) — the service keeps that
per-process fact; this module only holds the stored state and its transitions, as pure functions.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from trading_os.domain.primitives import DomainModel


class AccountState(StrEnum):
    AUTONOMOUS = "AUTONOMOUS"
    HALTED = "HALTED"


class ExecutionRoute(StrEnum):
    """How a command reaches the execution agent. Kept for the audit of every command already written."""

    NONE = "none"  # refused before any agent is asked (HALTED, or a real account not resumed in this process)
    CONFIRM = "confirm"  # a human gesture sent it (an exit, a cancel) — before ADR 0044, also an order waiting for a confirmation
    AUTOMATIC = "automatic"  # the system sent it, in AUTONOMOUS


def route_for(state: AccountState) -> ExecutionRoute:
    return ExecutionRoute.AUTOMATIC if state is AccountState.AUTONOMOUS else ExecutionRoute.NONE


class Transition(DomainModel):
    from_state: AccountState
    to_state: AccountState
    at: datetime
    reason: str


class AccountStateStatus(DomainModel):
    state: AccountState = AccountState.AUTONOMOUS
    since: datetime
    halted_reason: str | None = None
    last_transition: Transition | None = None

    @property
    def halted(self) -> bool:
        return self.state is AccountState.HALTED


def initial_status(now: datetime) -> AccountStateStatus:
    return AccountStateStatus(state=AccountState.AUTONOMOUS, since=now)


def halt(status: AccountStateStatus, *, reason: str, now: datetime) -> AccountStateStatus:
    """Cut the entries. Idempotent: a second halt keeps the first reason."""
    if status.halted:
        return status
    return status.model_copy(
        update={
            "state": AccountState.HALTED, "since": now, "halted_reason": reason,
            "last_transition": Transition(from_state=status.state, to_state=AccountState.HALTED, at=now, reason=reason),
        }
    )  # fmt: skip


def resume(status: AccountStateStatus, *, reason: str, now: datetime) -> AccountStateStatus:
    """Leave the halt — a human gesture. Already AUTONOMOUS: nothing changes."""
    if not status.halted:
        return status
    return status.model_copy(
        update={
            "state": AccountState.AUTONOMOUS, "since": now, "halted_reason": None,
            "last_transition": Transition(from_state=AccountState.HALTED, to_state=AccountState.AUTONOMOUS, at=now, reason=reason),
        }
    )  # fmt: skip


def from_stored(stored: object) -> AccountStateStatus | None:
    """Read what an older core wrote under the same key: an ``AutonomyState`` of the ladder only matters if it was HALTED."""
    if not isinstance(stored, dict):
        return None
    if "state" in stored:
        return AccountStateStatus.model_validate(stored)
    if stored.get("mode") == "HALTED":
        return AccountStateStatus(
            state=AccountState.HALTED, since=stored.get("since"), halted_reason=stored.get("haltedReason") or stored.get("halted_reason")
        )  # fmt: skip
    return None
