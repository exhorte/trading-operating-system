"""The simulated ``TradingContext`` (lot C7): what the snapshot says reaches the core's inputs; what is not replayed is declared."""

from __future__ import annotations

from datetime import UTC, datetime, time

from trading_os.domain.market.models import SymbolSpec
from trading_os.domain.market.sessions import TradingWindow
from trading_os.domain.positions.models import Position
from trading_os.domain.primitives import Side
from trading_os.domain.risk.dynamic_risk import AppliedCap
from trading_os.domain.risk.evaluate import risk_allowance
from trading_os.domain.risk.n8 import N8Policy
from trading_os.domain.risk.policy import RiskProfile
from trading_os.platform.engine.context import SimulatedAccountRules, build_context
from trading_os.platform.engine.risk_gate import AccountSnapshot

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
PROFILE = RiskProfile(configured=True)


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


def position(stop: float, *, pid: str = "p1") -> Position:
    return Position(
        position_id=pid,
        account_id="sim",
        symbol=XAU.name,
        side=Side.BUY,
        volume=0.1,
        entry_price=4000.0,
        stop_loss=stop,
    )


def test_open_positions_and_their_stops_reach_the_open_risk() -> None:
    ctx = build_context(
        snapshot(positions=(position(3990.0),), open_positions=1),
        account_id="sim",
        profile=PROFILE,
        spec=XAU,
        spread=0.2,
    )
    # 0.1 lot x 100 oz x 10 $ = 100 $ at the stop, 1 % of 10 000 $
    assert abs(ctx.risk.open_risk_percent - 1.0) < 1e-9
    assert ctx.positions and ctx.specs == {XAU.name: XAU}


def test_a_position_without_a_stop_is_declared_unprotected() -> None:
    ctx = build_context(
        snapshot(positions=(position(0.0),), open_positions=1), account_id="sim", profile=PROFILE, spec=XAU, spread=0.2
    )
    assert ctx.risk.unprotected_positions == ("p1",)


def test_the_plumbing_a_simulation_does_not_replay_is_healthy_and_the_calendar_known_and_empty() -> None:
    ctx = build_context(snapshot(), account_id="sim", profile=PROFILE, spec=XAU, spread=0.2)
    assert ctx.risk.calendar == () and ctx.risk.agent_connected and ctx.risk.in_trading_window
    assert ctx.health.broker_connected and not ctx.health.kill_switch_active and ctx.provider is None


def test_configured_trading_windows_are_replayed() -> None:
    closed = SimulatedAccountRules(trading_windows=())
    ctx = build_context(snapshot(), account_id="sim", profile=PROFILE, spec=XAU, spread=0.2, rules=closed)
    assert not ctx.risk.in_trading_window
    # 10:00 UTC on 17 November is 05:00 in New York (UTC-5): inside a 04:00–06:00 New York window
    early = SimulatedAccountRules(trading_windows=(TradingWindow(name="early", start=time(4, 0), end=time(6, 0)),))
    ctx = build_context(snapshot(), account_id="sim", profile=PROFILE, spec=XAU, spread=0.2, rules=early)
    assert ctx.risk.in_trading_window and ctx.risk.window_label == "early"


def test_extra_caps_only_ever_lower_the_allowance() -> None:
    free = risk_allowance(build_context(snapshot(), account_id="sim", profile=PROFILE, spec=XAU, spread=0.2).risk)
    low = AppliedCap(code="strategy_allocation", limit_percent=0.2, detail="")
    high = AppliedCap(code="strategy_allocation", limit_percent=50.0, detail="")
    capped = risk_allowance(
        build_context(snapshot(), account_id="sim", profile=PROFILE, spec=XAU, spread=0.2, extra_caps=(low,)).risk
    )
    generous = risk_allowance(
        build_context(snapshot(), account_id="sim", profile=PROFILE, spec=XAU, spread=0.2, extra_caps=(high,)).risk
    )
    assert capped.risk_percent == 0.2 < free.risk_percent and capped.binding_cap == "strategy_allocation"
    assert generous.risk_percent == free.risk_percent and generous.binding_cap == free.binding_cap


def test_n8_is_applied_from_the_recent_results_when_configured() -> None:
    policy = N8Policy(enabled=True, minimum_units=3)
    ctx = build_context(
        snapshot(recent_realized_pnl=(-50.0,)), account_id="sim", profile=PROFILE, spec=XAU, spread=0.2,
        rules=SimulatedAccountRules(n8=policy),
    )  # fmt: skip
    assert ctx.risk.n8_cap is not None and ctx.risk.n8_cap.limit_percent <= 0.3 + 1e-9
    off = build_context(snapshot(recent_realized_pnl=(-50.0,)), account_id="sim", profile=PROFILE, spec=XAU, spread=0.2)
    assert off.risk.n8_cap is None
