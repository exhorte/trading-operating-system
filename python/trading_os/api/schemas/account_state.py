"""The models of the account's state routes (ADR 0044): the brake, and the way out of it."""

from __future__ import annotations

from pydantic import Field

from trading_os.api.schemas.common import StrictRequest
from trading_os.domain.account_state.state import AccountStateStatus
from trading_os.domain.primitives import DomainModel
from trading_os.domain.risk.lockout import ActiveLockout


class HaltRequest(StrictRequest):
    reason: str = Field(default="emergency stop from the cockpit", min_length=1, max_length=200)


class HaltResult(DomainModel):
    """The halt itself always stands. The kill-switch lockout is the Risk Engine's persistent record of the gesture: it needs the
    database, so if that is down the halt is reported with a warning instead of being held back."""

    state: AccountStateStatus
    kill_switch: ActiveLockout | None = None
    warnings: list[str] = Field(default_factory=list)


class ResumeRequest(StrictRequest):
    """Lift the halt (and, on a real account, let it trade in this process). A strengthened gesture: the passphrase (ADR 0052 §5)."""

    reason: str | None = Field(default=None, max_length=200)
