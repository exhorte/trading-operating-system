"""The entry gate every strategy goes through before an order exists (ADR 0007, 0046).

Pure: no engine import. It builds the Trading OS ``RiskInputs`` from an account snapshot, runs the account-level evaluator and the
risk allowance, applies the strategy's allocation cap, then sizes with ``size_position``. The strategy never chooses the volume.

In BACKTEST / SIMULATION / PAPER this is the decision. In DEMO / LIVE it is only a preview: the core decides again and its decision is
authoritative (a volume can be reduced or refused there, never enlarged).

Known simulation limits, said rather than hidden (same list as ADR 0026 §4): the economic calendar and the broker connection are not
replayed — the gate is told the calendar is known and empty and the venue is connected; the trading-window gate is the strategy's own
time filter.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from trading_os.domain.market.models import SymbolSpec
from trading_os.domain.primitives import Side
from trading_os.domain.risk.evaluate import RiskInputs, evaluate_risk_state, risk_allowance
from trading_os.domain.risk.policy import RiskProfile
from trading_os.domain.risk.sizing import SizingResult, size_position
from trading_os.domain.risk.state import RiskMode
from trading_os.shared.errors import SizingError


@dataclass(frozen=True)
class AccountSnapshot:
    """What the gate needs to know about the account at the moment of the entry. ``None`` = unknown, never a guessed zero."""

    now: datetime
    balance: float
    equity: float
    initial_balance: float
    day_start_equity: float
    week_start_equity: float
    open_positions: int
    trades_today: int | None
    consecutive_losses: int | None


@dataclass(frozen=True)
class EntryRequest:
    side: Side
    entry_price: float
    stop_loss: float
    spread: float
    commission_per_lot_round_trip: float = 0.0
    # The strategy's own reduction of the risk it accepts (15 §2.1): in ]0, 1], applied after every cap, never a way to exceed one.
    risk_fraction: float = 1.0

    def __post_init__(self) -> None:
        if not 0.0 < self.risk_fraction <= 1.0:
            raise ValueError(f"risk_fraction must be in ]0, 1], got {self.risk_fraction}")


@dataclass(frozen=True)
class EntryDecision:
    allowed: bool
    volume_lots: float = 0.0
    risk_percent: float = 0.0
    # what decided the risk percent: the allowance's cap, "strategy_allocation" or "strategy_risk_fraction"
    binding: str | None = None
    refusal: str | None = None  # stable machine code when not allowed
    sizing: SizingResult | None = None

    @classmethod
    def refuse(cls, code: str) -> EntryDecision:
        return cls(allowed=False, refusal=code)


class RiskGate(Protocol):
    def decide(self, snapshot: AccountSnapshot, request: EntryRequest) -> EntryDecision: ...


@dataclass(frozen=True)
class LocalRiskGate:
    """The Trading OS risk engine and money management, evaluated in-process (backtest, simulation, paper; preview in live)."""

    spec: SymbolSpec
    profile: RiskProfile = field(default_factory=lambda: RiskProfile(configured=True))
    account_id: str = "simulated"
    # Strategy-level allocation (ADR 0046 §5): one more ceiling on the risk per trade, never a permission to exceed the account's.
    strategy_max_risk_percent: float | None = None

    def decide(self, snapshot: AccountSnapshot, request: EntryRequest) -> EntryDecision:
        inputs = RiskInputs(
            account_id=self.account_id,
            now=snapshot.now,
            profile=self.profile,
            initial_balance=snapshot.initial_balance,
            reference_fixed=True,
            day_start_equity=snapshot.day_start_equity,
            week_start_equity=snapshot.week_start_equity,
            equity=snapshot.equity,
            balance=snapshot.balance,
            open_positions=snapshot.open_positions,
            trades_today=snapshot.trades_today,
            consecutive_losses=snapshot.consecutive_losses,
            spread=request.spread,
            require_tick=True,
            agent_connected=True,  # simulated venue: always connected (not replayed, see module docstring)
            in_trading_window=True,  # the strategy's own time filter decides its windows
            calendar=(),  # calendar not replayed: known and empty (see module docstring)
        )
        state = evaluate_risk_state(inputs)
        if state.mode is RiskMode.LOCKED:
            return EntryDecision.refuse(f"locked:{state.lockout_reason or 'unspecified'}")
        allowance = risk_allowance(inputs)
        if allowance.status != "allowed":
            return EntryDecision.refuse(f"allowance:{allowance.reason or allowance.status}")
        risk_percent, binding = allowance.risk_percent, allowance.binding_cap
        if self.strategy_max_risk_percent is not None and self.strategy_max_risk_percent < risk_percent:
            risk_percent, binding = self.strategy_max_risk_percent, "strategy_allocation"
        if request.risk_fraction < 1.0:
            risk_percent, binding = risk_percent * request.risk_fraction, "strategy_risk_fraction"
        try:
            sized = size_position(
                balance=snapshot.balance,
                risk_percent=risk_percent,
                side=request.side,
                entry_price=request.entry_price,
                stop_loss=request.stop_loss,
                spec=self.spec,
                spread=request.spread,
                commission_per_lot_round_trip=request.commission_per_lot_round_trip,
                volume_cap=self.profile.positions.max_volume_per_order,
            )
        except SizingError as exc:
            return EntryDecision.refuse(f"sizing:{exc.code}")
        return EntryDecision(
            allowed=True, volume_lots=sized.volume, risk_percent=risk_percent, binding=binding, sizing=sized
        )
