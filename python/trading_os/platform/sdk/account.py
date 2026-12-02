"""Where a strategy's view of the account comes from (15 §1.4 ``AccountView``).

In BACKTEST / SIMULATION the account is the engine's simulated venue: ``EngineAccountView`` reads its balance and equity from the Nautilus
portfolio and counts itself what the venue does not know about Trading OS rules — trades opened today (UTC day), consecutive losing
positions, the day's and the week's starting equity (UTC Monday). In live (lot G2) the core pushes its own view instead, and the strategy
receives that object: the base class never assumes which one it has.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Protocol

from nautilus_trader.model import Currency

from trading_os.platform.engine.instruments import InstrumentMapping
from trading_os.platform.engine.risk_gate import AccountSnapshot


class AccountView(Protocol):
    def snapshot(self, now: datetime) -> AccountSnapshot: ...

    # an entry left the strategy (counted against the day's trades)
    def entry_submitted(self, now: datetime) -> None: ...

    # a position of this strategy closed with this realised result
    def position_closed(self, realized_pnl: float) -> None: ...


class EngineAccountView:
    """The simulated venue's account, as the Trading OS risk gate needs it. ``portfolio`` and ``cache`` are the strategy's own."""

    def __init__(self, *, mapping: InstrumentMapping, initial_balance: float, portfolio: Any, cache: Any) -> None:
        self.mapping = mapping
        self.initial_balance = initial_balance
        self._portfolio = portfolio
        self._cache = cache
        self._currency = Currency.from_str(mapping.spec.currency_profit)
        self._day: datetime | None = None
        self._week: datetime | None = None
        self._day_start_equity = initial_balance
        self._week_start_equity = initial_balance
        self._trades_today = 0
        self._consecutive_losses = 0

    def _balance_equity(self) -> tuple[float, float]:
        account = self._portfolio.account(self.mapping.instrument_id.venue)
        if account is None:
            raise RuntimeError(f"no account for venue {self.mapping.venue}: the snapshot would be a guess")
        balance = float(account.balance_total(self._currency).as_double())
        unrealized = self._portfolio.unrealized_pnl(self.mapping.instrument_id)
        return balance, balance + (float(unrealized.as_double()) if unrealized is not None else 0.0)

    def _roll_periods(self, now: datetime) -> None:
        day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week = day - timedelta(days=day.weekday())
        if self._day != day or self._week != week:
            _, equity = self._balance_equity()
            if self._day != day:
                self._day, self._day_start_equity, self._trades_today = day, equity, 0
            if self._week != week:
                self._week, self._week_start_equity = week, equity

    def snapshot(self, now: datetime) -> AccountSnapshot:
        self._roll_periods(now)
        balance, equity = self._balance_equity()
        return AccountSnapshot(
            now=now,
            balance=balance,
            equity=equity,
            initial_balance=self.initial_balance,
            day_start_equity=self._day_start_equity,
            week_start_equity=self._week_start_equity,
            # every open position on the account, not only this instrument's (the account's limit counts them all)
            open_positions=int(self._cache.positions_open_count(venue=self.mapping.instrument_id.venue)),
            trades_today=self._trades_today,
            consecutive_losses=self._consecutive_losses,
        )

    def entry_submitted(self, now: datetime) -> None:
        self._roll_periods(now)
        self._trades_today += 1

    def position_closed(self, realized_pnl: float) -> None:
        self._consecutive_losses = self._consecutive_losses + 1 if realized_pnl < 0 else 0
