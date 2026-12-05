"""WhyNoTradeService — gathers what the core already knows and hands it to ``build_why`` (ADR 0028). Read-only; it decides nothing."""

from __future__ import annotations

from trading_os.domain.account_state.why import EVALUATION_WINDOW, WhyNoTrade, build_why
from trading_os.infrastructure.database.repositories import Repositories
from trading_os.services.account_state import AccountStateService
from trading_os.services.accounts import AccountService
from trading_os.services.guardian import AccountGuardianService
from trading_os.services.risk import RiskService
from trading_os.shared.errors import Unavailable
from trading_os.shared.time import Clock


class WhyNoTradeService:
    def __init__(
        self,
        *,
        accounts: AccountService,
        account_state: AccountStateService,
        risk: RiskService,
        guardian: AccountGuardianService,
        repos: Repositories,
        clock: Clock,
    ) -> None:
        self._accounts = accounts
        self._account_state = account_state
        self._risk = risk
        self._guardian = guardian
        self._repos = repos
        self._clock = clock

    async def answer(self) -> WhyNoTrade:
        now = self._clock.now()
        overview = await self._account_state.overview()
        account_id = self._accounts.active_account_id
        try:
            evaluations = await self._repos.strategy.evaluations_since(now - EVALUATION_WINDOW)
        except Unavailable:
            evaluations = []  # the database is down: the other sources still answer
        return build_why(
            account_id=account_id,
            state=overview.state,
            halted_reason=overview.state_reason,
            readiness=overview.readiness,
            risk=self._risk.status(account_id) if account_id else None,
            evaluations=evaluations,
            guardian=self._guardian.report(account_id) if account_id else None,
            now=now,
        )
