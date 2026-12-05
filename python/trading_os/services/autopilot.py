"""The pilot (ADR 0043, reduced by ADR 0044): a system that is autonomous once launched — it attaches and holds.

At start-up, and then every few seconds, it does what a person would do, with the very same checks:

1. the active account is attached — without a password: the terminal is already logged in (the core never keeps one);
2. the start-up sequence runs (``StartupService.begin``: checks, reconciliation). There is no ladder to climb any more: the account is
   AUTONOMOUS (ADR 0044) and its entries wait for every readiness check. A start-up that could not run is tried again a minute later.

What it never does: pilot a real-money (``LIVE``) account — it stops and says so; act while the system is halted. **A person who detaches
or halts pauses it** — the next « démarrer le système », or a restart of the core, resumes it. ``AUTOPILOT_TARGET`` is read without effect.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from trading_os.domain.accounts.models import Environment
from trading_os.domain.primitives import DomainModel
from trading_os.domain.system.startup import StartupRunState
from trading_os.services.account_state import AccountStateService
from trading_os.services.accounts import AccountService
from trading_os.services.startup import StartupService
from trading_os.shared.errors import TradingOsError
from trading_os.shared.time import Clock

logger = logging.getLogger(__name__)

RETRY_START_AFTER = timedelta(seconds=60)  # a start-up that could not run is not re-run on every pass


class AutopilotStatus(DomainModel):
    active: bool  # not paused: it attaches the account by itself
    paused_reason: str | None = None
    last_step: str = "not run yet"
    last_step_at: datetime | None = None


class Autopilot:
    def __init__(
        self,
        *,
        accounts: AccountService,
        account_state: AccountStateService,
        startup: StartupService,
        clock: Clock,
    ) -> None:
        self._accounts = accounts
        self._account_state = account_state
        self._startup = startup
        self._clock = clock
        self._paused: str | None = None
        self._last_step = "not run yet"
        self._last_step_at: datetime | None = None
        self._next_start_at: datetime | None = None
        self._started_for: str | None = None  # the account a start-up last ran for, since it was attached

    # ------------------------------------------------------------------------------------------ what a person does to it
    def pause(self, reason: str) -> None:
        if self._paused is None:
            logger.info("autopilot: paused — %s", reason)
        self._paused = reason

    def resume(self) -> None:
        if self._paused is not None:
            logger.info("autopilot: resumed")
        self._paused = None
        self._next_start_at = None

    def status(self) -> AutopilotStatus:
        return AutopilotStatus(
            active=self._paused is None, paused_reason=self._paused, last_step=self._last_step,
            last_step_at=self._last_step_at,
        )  # fmt: skip

    # ------------------------------------------------------------------------------------------ one pass
    async def tick(self) -> None:
        if self._paused is not None:
            return
        if self._account_state.halted():
            self._note("the system is halted: nothing is done until a person resumes it")
            return
        account_id = self._accounts.active_account_id
        if account_id is None:
            self._note("no active account: nothing to pilot")
            return
        if self._accounts.session(account_id) is None:
            self._started_for = None
            try:
                await self._accounts.connect(account_id)  # no password: the terminal is already logged in
            except TradingOsError as error:
                self._note(f"could not attach {account_id}: {error.safe_message}")
                return
            self._note(f"attached {account_id}")
            return  # the market, the agent and the reconciliation need a few passes before anything else is asked
        account = await self._accounts.effective(account_id)
        if account.environment is Environment.LIVE:
            self.pause("a real-money account is never piloted: the trader starts it")
            self._note("real-money account: the pilot stays out of it")
            return
        if self._started_for == account_id:
            return  # held: the entries now wait on the readiness, not on the pilot
        await self._start(account_id)

    async def _start(self, account_id: str) -> None:
        now = self._clock.now()
        if self._next_start_at is not None and now < self._next_start_at:
            return
        self._next_start_at = now + RETRY_START_AFTER
        try:
            run = await self._startup.begin()
        except TradingOsError as error:
            self._note(f"start-up refused: {error.safe_message}")
            return
        if run.state is StartupRunState.RUNNING:
            self._note("start-up running")
            await self._startup.join()
            run = self._startup.last_run or run
        if run.state is not StartupRunState.BLOCKED:
            self._started_for = account_id
            self._note(f"start-up {run.state.value.lower()}: {run.message}" if run.message else "started")
        else:
            self._note(f"start-up blocked: {run.message}")

    def _note(self, step: str) -> None:
        if step != self._last_step:
            logger.info("autopilot: %s", step)
        self._last_step = step
        self._last_step_at = self._clock.now()
