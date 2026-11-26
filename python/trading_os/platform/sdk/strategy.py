"""``TradingOsStrategy``: a NautilusTrader strategy that cannot choose its own size (ADR 0046, 0050).

A strategy calls ``enter(side, stop, target)``. The base class reads the account from the engine, asks the risk gate (Trading OS risk
engine + money management), and only then submits a bracket order with the volume the gate chose. Every decision — allowed or refused —
is kept in ``decisions`` with its reason, for the journal and the tests.

What the base class counts itself (the simulated venue does not know Trading OS rules): trades opened today (UTC day), consecutive losing
positions, the day's and the week's starting equity (UTC Monday). In live these come from the core instead.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from nautilus_trader.model import Currency, OrderSide
from nautilus_trader.trading import Strategy, StrategyConfig

from trading_os.domain.primitives import Side
from trading_os.platform.engine.instruments import InstrumentMapping
from trading_os.platform.engine.risk_gate import AccountSnapshot, EntryDecision, EntryRequest, RiskGate


@dataclass(frozen=True)
class RecordedDecision:
    at: datetime
    side: Side
    entry_price: float
    stop_loss: float
    take_profit: float
    decision: EntryDecision


CALLBACKS = (
    "on_start",
    "on_stop",
    "on_bar",
    "on_quote",
    "on_trade",
    "on_data",
    "on_order_event",
    "on_order_filled",
    "on_order_rejected",
    "on_order_denied",
    "on_position_opened",
    "on_position_changed",
    "on_position_closed",
    "on_event",
)


@dataclass(frozen=True)
class StrategyFault:
    callback: str
    error: str


def _recording(name: str, method: Any) -> Any:
    def wrapper(self: TradingOsStrategy, *args: Any, **kwargs: Any) -> Any:
        try:
            return method(self, *args, **kwargs)
        except Exception as exc:
            # NautilusTrader v2 logs a callback exception and carries on: a strategy could silently stop trading and the run would
            # still look complete. The fault is recorded, then re-raised for the engine to log as it does.
            self.faults.append(StrategyFault(name, f"{type(exc).__name__}: {exc}"))
            raise

    wrapper.__name__ = name
    wrapper.__qualname__ = getattr(method, "__qualname__", name)
    wrapper.__doc__ = method.__doc__
    return wrapper


class TradingOsStrategy(Strategy):  # Nautilus is untyped at the boundary (pyproject mypy override: Any)
    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        for name in CALLBACKS:
            if name in cls.__dict__:
                setattr(cls, name, _recording(name, cls.__dict__[name]))

    def __init__(
        self,
        *,
        mapping: InstrumentMapping,
        risk_gate: RiskGate,
        initial_balance: float,
        nautilus_config: Any | None = None,
    ) -> None:
        super().__init__(nautilus_config if nautilus_config is not None else StrategyConfig())
        self.mapping = mapping
        self.risk_gate = risk_gate
        self.initial_balance = initial_balance
        self.decisions: list[RecordedDecision] = []
        self.faults: list[StrategyFault] = []
        self._currency = Currency.from_str(mapping.spec.currency_profit)
        self._day: datetime | None = None
        self._week: datetime | None = None
        self._day_start_equity = initial_balance
        self._week_start_equity = initial_balance
        self._trades_today = 0
        self._consecutive_losses = 0

    # ----- account view -------------------------------------------------------------------------------------------------
    def _now(self) -> datetime:
        return datetime.fromtimestamp(self.clock.timestamp_ns() / 1e9, tz=UTC)

    def _balance_equity(self) -> tuple[float, float]:
        account = self.portfolio.account(self.mapping.instrument_id.venue)
        if account is None:
            raise RuntimeError(f"no account for venue {self.mapping.venue}: the snapshot would be a guess")
        balance = float(account.balance_total(self._currency).as_double())
        unrealized = self.portfolio.unrealized_pnl(self.mapping.instrument_id)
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

    def snapshot(self) -> AccountSnapshot:
        now = self._now()
        self._roll_periods(now)
        balance, equity = self._balance_equity()
        return AccountSnapshot(
            now=now,
            balance=balance,
            equity=equity,
            initial_balance=self.initial_balance,
            day_start_equity=self._day_start_equity,
            week_start_equity=self._week_start_equity,
            open_positions=0 if self.portfolio.is_net_flat(self.mapping.instrument_id) else 1,
            trades_today=self._trades_today,
            consecutive_losses=self._consecutive_losses,
        )

    # ----- the only way in ----------------------------------------------------------------------------------------------
    def enter(self, side: Side, stop_loss: float, take_profit: float) -> EntryDecision:
        quote = self.cache.quote(self.mapping.instrument_id)
        if quote is None:
            decision = EntryDecision.refuse("no_quote")
            self.decisions.append(RecordedDecision(self._now(), side, float("nan"), stop_loss, take_profit, decision))
            return decision
        bid, ask = float(quote.bid_price), float(quote.ask_price)
        entry = ask if side is Side.BUY else bid
        request = EntryRequest(side=side, entry_price=entry, stop_loss=stop_loss, spread=round(ask - bid, 10))
        decision = self.risk_gate.decide(self.snapshot(), request)
        self.decisions.append(RecordedDecision(self._now(), side, entry, stop_loss, take_profit, decision))
        if not decision.allowed:
            return decision
        bracket = self.order_factory.bracket(
            instrument_id=self.mapping.instrument_id,
            order_side=OrderSide.BUY if side is Side.BUY else OrderSide.SELL,
            quantity=self.mapping.quantity(decision.volume_lots),
            sl_trigger_price=self.mapping.price(stop_loss),
            tp_price=self.mapping.price(take_profit),
        )
        self.submit_order_list(bracket)
        self._trades_today += 1
        return decision

    # ----- bookkeeping the simulated venue does not do for Trading OS rules ---------------------------------------------
    def on_position_closed(self, event: Any) -> None:
        realized = getattr(event, "realized_pnl", None)
        value = float(realized.as_double()) if realized is not None else 0.0
        self._consecutive_losses = self._consecutive_losses + 1 if value < 0 else 0
