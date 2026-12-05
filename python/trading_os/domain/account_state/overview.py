"""What the cockpit and the API read about the account's state in one piece (ADR 0044)."""

from __future__ import annotations

from trading_os.domain.account_state.readiness import ReadinessReport
from trading_os.domain.account_state.state import AccountState, AccountStateStatus
from trading_os.domain.primitives import DomainModel


class AccountStateOverview(DomainModel):
    status: AccountStateStatus  # the stored state of the process: AUTONOMOUS, or HALTED with its reason
    # what the active account is really in: HALTED too for a real account not resumed in this process
    state: AccountState
    state_reason: str | None = None  # why it is HALTED, when it is
    active_account_id: str | None = None
    real_money: bool = False  # the active account is a LIVE one
    resumed_in_this_process: bool = False  # a person resumed this real account here, with the passphrase
    entries_permitted: bool  # AUTONOMOUS and every readiness check green: new entries may reach the Risk Engine
    entries_reason: str  # why, in one line
    readiness: ReadinessReport | None = None
