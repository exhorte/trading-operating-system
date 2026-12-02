"""The entry gate every strategy goes through before an order exists (ADR 0007, 0046).

Pure: no engine import. Since lot C7 it is an adapter of the core's own decision: it builds the ``TradingContext`` the core would build
(``platform/engine/context.py``), turns the entry into a ``TradeIntent`` and an ``IntentReview``, and calls ``domain/risk/decision.decide``
— the same function ``RiskService.review`` calls. The strategy never chooses the volume; its allocation and its own risk fraction are two
more caps in the allowance's minimum, never a way to exceed one.

In BACKTEST / SIMULATION / PAPER this is the decision. In DEMO / LIVE it is only a preview: the core decides again and its decision is
authoritative (a volume can be reduced or refused there, never enlarged).

What a simulation does not replay is listed in ``context.NOT_MODELLED`` (the calendar, the broker connection, the agent, the switches, the
provider's rules…), said rather than hidden (ADR 0026 §4).

Refusal codes (15 §8): ``locked:<reason>`` the account is locked; ``allowance:<reason>`` the allowance gives no risk;
``sizing:<reason>`` the order's own terms (stop or target side, cost, specification, sizing); ``check:<reason>`` any other check of the
core. ``EntryDecision.reasons`` carries every reason, in the core's order.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol

from trading_os.domain.market.models import SymbolSpec
from trading_os.domain.positions.models import Position
from trading_os.domain.primitives import Side
from trading_os.domain.risk.decision import IntentReview, RiskDecision, TradingContext, decide
from trading_os.domain.risk.dynamic_risk import AppliedCap
from trading_os.domain.risk.evaluate import evaluate_risk_state, risk_allowance
from trading_os.domain.risk.policy import RiskProfile
from trading_os.domain.risk.sizing import SizingResult
from trading_os.domain.risk.state import RiskMode
from trading_os.domain.strategy.intent import TradeIntent
from trading_os.platform.engine.context import SimulatedAccountRules, build_context

# The checks of ``decide`` that are about the order's own terms rather than the account: refused as ``sizing:``.
ORDER_TERM_CHECKS = frozenset(
    {
        "symbol_spec",
        "instrument_specification",
        "stop_side",
        "target_side",
        "cost_gate",
        "sizing",
        "risk_over_allowance",
    }
)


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
    # Open positions with their stops (0.0 = none), for the open and correlated risk, before and after the new trade.
    positions: tuple[Position, ...] = ()
    # Realised result of the most recent closed trades, oldest first (N8, when the simulation models it).
    recent_realized_pnl: tuple[float, ...] = ()


@dataclass(frozen=True)
class EntryRequest:
    side: Side
    entry_price: float
    stop_loss: float
    spread: float
    commission_per_lot_round_trip: float = 0.0
    # The strategy's own reduction of the risk it accepts (15 §2.1): in ]0, 1], applied after every cap, never a way to exceed one.
    risk_fraction: float = 1.0
    take_profit: float = 0.0  # 0.0 = no target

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
    reasons: tuple[str, ...] = ()  # every reason of the core's decision, in its order
    decision: RiskDecision | None = None  # the core's decision itself, for the journal

    @classmethod
    def refuse(cls, code: str) -> EntryDecision:
        return cls(allowed=False, refusal=code, reasons=(code,))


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
    # The account's own rules the simulation replays (trading windows, spread ceiling, N8); empty = not modelled.
    rules: SimulatedAccountRules = field(default_factory=SimulatedAccountRules)
    cost_threshold: float = 0.25  # S01 « porte de coût », the account's default
    strategy_id: str = "strategy"
    strategy_version: str = "0"

    def _caps(self, snapshot: AccountSnapshot, request: EntryRequest) -> tuple[AppliedCap, ...]:
        caps: list[AppliedCap] = []
        if self.strategy_max_risk_percent is not None:
            caps.append(
                AppliedCap(
                    code="strategy_allocation",
                    limit_percent=self.strategy_max_risk_percent,
                    detail=f"strategy allocation {self.strategy_max_risk_percent:g} %",
                )
            )
        if request.risk_fraction < 1.0:
            # A fraction of what the account would give with every other cap applied: measured first, then one more cap.
            base = build_context(
                snapshot, account_id=self.account_id, profile=self.profile, spec=self.spec, spread=request.spread,
                rules=self.rules, extra_caps=caps,
            )  # fmt: skip
            allowance = risk_allowance(base.risk)
            if allowance.status == "allowed":
                caps.append(
                    AppliedCap(
                        code="strategy_risk_fraction",
                        limit_percent=allowance.risk_percent * request.risk_fraction,
                        detail=f"strategy risk fraction {request.risk_fraction:g} of {allowance.risk_percent:g} %",
                    )
                )
        return tuple(caps)

    def decide(self, snapshot: AccountSnapshot, request: EntryRequest) -> EntryDecision:
        context = build_context(
            snapshot, account_id=self.account_id, profile=self.profile, spec=self.spec, spread=request.spread,
            rules=self.rules, extra_caps=self._caps(snapshot, request),
        )  # fmt: skip
        intent = TradeIntent(
            intent_id="local",
            account_id=self.account_id,
            strategy_id=self.strategy_id,
            strategy_version=self.strategy_version,
            symbol=self.spec.name,
            side=request.side,
            entry_price=request.entry_price,
            stop_loss=request.stop_loss,
            take_profit=request.take_profit,
            created_at=snapshot.now,
            expires_at=snapshot.now + timedelta(minutes=1),
        )
        review = IntentReview(
            spec=self.spec,
            spread=request.spread,
            commission_per_lot_round_trip=request.commission_per_lot_round_trip,
            cost_threshold=self.cost_threshold,
            max_volume_per_order=self.profile.positions.max_volume_per_order,
        )
        decision = decide(context, intent, review)
        allowance = decision.allowance
        if decision.approved and decision.sizing is not None and allowance is not None:
            return EntryDecision(
                allowed=True,
                volume_lots=decision.sizing.volume,
                risk_percent=allowance.risk_percent,
                binding=allowance.binding_cap,
                sizing=decision.sizing,
                reasons=(),
                decision=decision,
            )
        return EntryDecision(
            allowed=False, refusal=self._refusal(context, decision), reasons=tuple(decision.reasons), decision=decision
        )

    @staticmethod
    def _refusal(context: TradingContext, decision: RiskDecision) -> str:
        state = evaluate_risk_state(context.risk.model_copy(update={"require_tick": True}))
        if state.mode is RiskMode.LOCKED:
            return f"locked:{state.lockout_reason or 'unspecified'}"
        allowance = decision.allowance
        if allowance is not None and allowance.status != "allowed":
            return f"allowance:{allowance.reason or allowance.status}"
        failed = [check for check in decision.checks if not check.ok and check.reason]
        for check in failed:
            if check.check_id in ORDER_TERM_CHECKS:
                return f"sizing:{check.reason}"
        if failed:
            return f"check:{failed[0].reason}"
        return "check:unspecified"
