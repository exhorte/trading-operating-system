"""The platform's entry gate is the Trading OS risk engine and money management, unchanged (ADR 0007, 0046)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from trading_os.domain.market.models import SymbolSpec
from trading_os.domain.primitives import Side
from trading_os.domain.risk.policy import DrawdownPolicy, RiskProfile
from trading_os.domain.risk.sizing import size_position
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
NOW = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)


def snapshot(**overrides: object) -> AccountSnapshot:
    values: dict[str, object] = {
        "now": NOW,
        "balance": 10_000.0,
        "equity": 10_000.0,
        "initial_balance": 10_000.0,
        "day_start_equity": 10_000.0,
        "week_start_equity": 10_000.0,
        "open_positions": 0,
        "trades_today": 0,
        "consecutive_losses": 0,
    }
    values.update(overrides)
    return AccountSnapshot(**values)  # type: ignore[arg-type]


BUY = EntryRequest(side=Side.BUY, entry_price=4000.20, stop_loss=3994.20, spread=0.24)


def test_the_volume_is_the_trading_os_sizing_never_the_strategy() -> None:
    gate = LocalRiskGate(spec=XAU)
    decision = gate.decide(snapshot(), BUY)
    assert decision.allowed and decision.sizing is not None
    expected = size_position(
        balance=10_000.0,
        risk_percent=decision.risk_percent,
        side=Side.BUY,
        entry_price=4000.20,
        stop_loss=3994.20,
        spec=XAU,
        spread=0.24,
    )
    assert decision.volume_lots == expected.volume
    assert decision.sizing.risk_at_stop <= decision.sizing.risk_budget


def test_a_daily_loss_breach_locks_entries_with_the_risk_engine_reason() -> None:
    gate = LocalRiskGate(
        spec=XAU, profile=RiskProfile(configured=True, drawdown=DrawdownPolicy(daily_loss_limit_percent=0.5))
    )
    decision = gate.decide(snapshot(equity=9_940.0, balance=9_940.0), BUY)
    assert not decision.allowed
    assert decision.refusal is not None and decision.refusal.startswith("locked:")
    assert decision.volume_lots == 0.0


def test_the_strategy_allocation_only_ever_lowers_the_risk() -> None:
    free = LocalRiskGate(spec=XAU).decide(snapshot(), BUY)
    capped = LocalRiskGate(spec=XAU, strategy_max_risk_percent=0.25).decide(snapshot(), BUY)
    generous = LocalRiskGate(spec=XAU, strategy_max_risk_percent=50.0).decide(snapshot(), BUY)
    assert capped.allowed and capped.binding == "strategy_allocation"
    assert capped.risk_percent == 0.25 < free.risk_percent
    assert capped.volume_lots < free.volume_lots
    assert generous.risk_percent == free.risk_percent  # a generous allocation never raises the account's allowance


def test_a_stop_on_the_wrong_side_is_refused_by_the_sizing() -> None:
    decision = LocalRiskGate(spec=XAU).decide(snapshot(), EntryRequest(Side.BUY, 4000.20, 4001.00, 0.24))
    assert not decision.allowed and decision.refusal == "sizing:stop_wrong_side"


@pytest.mark.parametrize("trades", [15, 40])
def test_the_daily_trade_limit_of_the_account_applies(trades: int) -> None:
    decision = LocalRiskGate(spec=XAU).decide(snapshot(trades_today=trades), BUY)
    assert not decision.allowed
