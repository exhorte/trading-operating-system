"""Parity P1 (lot C7): the simulated entry gate decides what the core decides, outside the listed ``NOT_MODELLED``.

200 seeded situations — account state, open positions with or without stops, the day's trades, the loss streak, the side, the stop and
target, the spread, the commission and the profile — are decided twice:

* by ``LocalRiskGate`` (the strategy's gate in backtest, simulation and paper);
* by ``domain/risk/decision.decide`` on the context the core builds: the reference below is ``RiskService._build`` and
  ``RiskService.review`` transcribed field by field, with the plumbing the simulation does not replay set healthy (the same list as
  ``NOT_MODELLED``).

Same approval, same volume, same reasons. A difference here is a strategy that backtests on a risk engine the live account does not run.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest

from trading_os.domain.market.models import SymbolSpec
from trading_os.domain.positions.models import Position
from trading_os.domain.primitives import Side
from trading_os.domain.risk.decision import HealthFlags, IntentReview, RiskDecision, TradingContext, decide
from trading_os.domain.risk.evaluate import RiskInputs
from trading_os.domain.risk.exposure import currency_exposure, max_correlated_exposure, open_risk
from trading_os.domain.risk.policy import DrawdownPolicy, PositionLimits, RiskProfile
from trading_os.domain.strategy.intent import TradeIntent
from trading_os.platform.engine.context import NOT_MODELLED
from trading_os.platform.engine.risk_gate import AccountSnapshot, EntryRequest, LocalRiskGate

XAU = SymbolSpec(
    name="XAUUSDm",
    currency_base="XAU",
    currency_profit="USD",
    digits=2,
    point=0.01,
    tick_size=0.01,
    tick_value=1.0,
    contract_size=100,
    volume_min=0.01,
    volume_max=200.0,
    volume_step=0.01,
)
START = datetime(2026, 11, 16, 0, 0, tzinfo=UTC)
ACCOUNT = "parity"
SITUATIONS = 200


@dataclass(frozen=True)
class Situation:
    snapshot: AccountSnapshot
    request: EntryRequest
    profile: RiskProfile
    cost_threshold: float


def _profile(rng: random.Random, rare: Callable[[], bool]) -> RiskProfile:
    return RiskProfile(
        configured=True,
        max_risk_per_trade_percent=rng.choice([0.5, 1.0, 1.5]),
        max_open_risk_percent=1.0 if rare() else rng.choice([2.0, 3.0]),
        max_correlated_risk_percent=1.0 if rare() else rng.choice([1.5, 2.5]),
        max_trades_per_day=3 if rare() else 15,
        max_consecutive_losses=rng.choice([2, 3]),
        drawdown=DrawdownPolicy(
            daily_loss_limit_percent=1.0 if rare() else rng.choice([3.0, 5.0]),
            weekly_loss_limit_percent=rng.choice([4.0, 10.0]),
            max_drawdown_limit_percent=rng.choice([8.0, 10.0]),
        ),
        positions=PositionLimits(
            max_open_positions=1 if rare() else rng.choice([3, 5]), max_volume_per_order=rng.choice([None, 0.5, 2.0])
        ),
    )


def _situation(rng: random.Random) -> Situation:
    """Each unfavourable fact is rare and drawn on its own: the set holds approvals and refusals of every kind, alone or together."""

    def rare() -> bool:
        return rng.random() < 0.1

    now = START + timedelta(minutes=rng.randrange(0, 5 * 24 * 60))
    initial = 10_000.0
    balance = round(initial * (rng.uniform(0.9, 0.97) if rare() else rng.uniform(1.0, 1.08)), 2)
    equity = round(balance + rng.uniform(-40.0, 40.0), 2)
    price = round(rng.uniform(3_900.0, 4_100.0), 2)
    count = rng.choice([1, 2, 3]) if rare() or rare() else 0
    positions = tuple(
        Position(
            position_id=f"p{i}",
            account_id=ACCOUNT,
            symbol=XAU.name,
            side=rng.choice([Side.BUY, Side.SELL]),
            volume=rng.choice([0.01, 0.05, 0.1, 0.2]),
            entry_price=price,
            stop_loss=0.0,
        )
        for i in range(count)
    )
    positions = tuple(
        p if rare() else p.model_copy(update={"stop_loss": round(price - p.side.direction * rng.uniform(2.0, 8.0), 2)})
        for p in positions
    )
    side = rng.choice([Side.BUY, Side.SELL])
    stop_distance = -3.0 if rare() else (0.5 if rare() else rng.choice([4.0, 6.0, 10.0, 15.0]))  # negative = wrong side
    target_distance = -5.0 if rare() else rng.choice([0.0, 12.0, 20.0])  # 0 = no target, negative = on the wrong side
    request = EntryRequest(
        side=side,
        entry_price=price,
        stop_loss=round(price - side.direction * stop_distance, 2),
        take_profit=round(price + side.direction * target_distance, 2) if target_distance else 0.0,
        spread=2.5 if rare() else rng.choice([0.12, 0.24, 0.4]),
        commission_per_lot_round_trip=rng.choice([0.0, 7.0]),
    )
    snapshot = AccountSnapshot(
        now=now,
        balance=balance,
        equity=equity,
        initial_balance=initial,
        day_start_equity=round(equity + (rng.choice([150.0, 350.0]) if rare() else rng.uniform(-50.0, 30.0)), 2),
        week_start_equity=round(equity + (rng.choice([450.0, 900.0]) if rare() else rng.uniform(-50.0, 50.0)), 2),
        open_positions=len(positions),
        trades_today=20 if rare() else rng.choice([0, 1, 2]),
        consecutive_losses=4 if rare() else rng.choice([0, 1]),
        positions=positions,
    )
    return Situation(snapshot, request, _profile(rng, rare), rng.choice([0.1, 0.25]))


def _core_decision(s: Situation) -> RiskDecision:
    """``RiskService._build`` + ``review``, transcribed; the plumbing a simulation does not replay is healthy (``NOT_MODELLED``)."""
    snapshot, profile = s.snapshot, s.profile
    positions = list(snapshot.positions)
    specs = {XAU.name: XAU}
    report = open_risk(positions, specs, snapshot.balance)
    correlated, key = max_correlated_exposure(
        currency_exposure(positions, specs, report.per_position, snapshot.balance)
    )
    inputs = RiskInputs(
        account_id=ACCOUNT,
        now=snapshot.now,
        profile=profile,
        initial_balance=snapshot.initial_balance,  # the recorded reference balance
        reference_fixed=True,
        day_start_equity=snapshot.day_start_equity,
        week_start_equity=snapshot.week_start_equity,
        equity=snapshot.equity,
        balance=snapshot.balance,
        open_risk_percent=report.percent,
        unprotected_positions=tuple(report.unprotected),
        unmeasured_positions=tuple(report.unknown_spec),
        correlated_exposure_percent=correlated,
        correlated_key=key,
        open_positions=len(positions),
        trades_today=snapshot.trades_today,
        consecutive_losses=snapshot.consecutive_losses,
        spread=s.request.spread,
        spread_cap=None,
        agent_connected=True,
        in_trading_window=True,
        window_label=None,
        calendar=(),
    )
    context = TradingContext(risk=inputs, health=HealthFlags(), positions=tuple(positions), specs=specs)
    intent = TradeIntent(
        intent_id="parity",
        account_id=ACCOUNT,
        strategy_id="parity",
        strategy_version="1",
        symbol=XAU.name,
        side=s.request.side,
        entry_price=s.request.entry_price,
        stop_loss=s.request.stop_loss,
        take_profit=s.request.take_profit,
        created_at=snapshot.now,
        expires_at=snapshot.now + timedelta(minutes=1),
    )
    review = IntentReview(
        spec=XAU,
        spread=s.request.spread,
        commission_per_lot_round_trip=s.request.commission_per_lot_round_trip,
        cost_threshold=s.cost_threshold,
        max_volume_per_order=profile.positions.max_volume_per_order,
    )
    return decide(context, intent, review)


SEEDED = [_situation(random.Random(20261202 + i)) for i in range(SITUATIONS)]


@pytest.mark.parametrize("situation", SEEDED, ids=[f"s{i:03d}" for i in range(SITUATIONS)])
def test_the_simulated_gate_decides_what_the_core_decides(situation: Situation) -> None:
    gate = LocalRiskGate(
        spec=XAU, profile=situation.profile, account_id=ACCOUNT, cost_threshold=situation.cost_threshold
    )
    ours = gate.decide(situation.snapshot, situation.request)
    core = _core_decision(situation)
    assert ours.allowed == core.approved
    assert list(ours.reasons) == core.reasons
    assert ours.volume_lots == (core.approved_volume or 0.0)
    if core.approved and core.allowance is not None:
        assert ours.risk_percent == core.allowance.risk_percent


def test_the_situations_cover_both_answers_and_the_main_refusals() -> None:
    """A parity over 200 approvals, or 200 refusals of one kind, would prove little."""
    reasons: set[str] = set()
    approved = 0
    for situation in SEEDED:
        core = _core_decision(situation)
        approved += core.approved
        reasons.update(core.reasons)
    assert 20 <= approved <= SITUATIONS - 20
    assert {
        "stop_wrong_side",
        "target_wrong_side",
        "cost_too_high",
        "open_risk_too_high",
        "max_trades_reached",
    } <= reasons


def test_what_the_simulation_does_not_replay_is_listed() -> None:
    assert {"economic_calendar", "broker_connection", "execution_agent", "provider_rules"} <= set(NOT_MODELLED)
