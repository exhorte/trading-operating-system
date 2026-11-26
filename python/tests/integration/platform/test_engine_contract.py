"""Engine contract (ADR 0050 §2): what Trading OS relies on from NautilusTrader. Any engine upgrade must keep this file green.

Synthetic quotes only (seeded random walk) — these tests are about the engine and the risk path, never about a strategy's merit.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import numpy as np
import pandas as pd
import pytest

pytest.importorskip(
    "nautilus_trader", reason="platform extra not installed (Python >= 3.13, pip install -e .[platform])"
)

from nautilus_trader.model import Bar, BarType

from trading_os.domain.market.models import SymbolSpec
from trading_os.domain.primitives import Side
from trading_os.domain.risk.policy import DrawdownPolicy, RiskProfile
from trading_os.platform.engine import PINNED_NAUTILUS_VERSION, installed_engine_version
from trading_os.platform.engine.backtest import QuoteSeries, StrategyFaultError, VenueSpec, run_backtest
from trading_os.platform.engine.instruments import InstrumentMapping
from trading_os.platform.engine.risk_gate import LocalRiskGate
from trading_os.platform.sdk import TradingOsStrategy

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
MAPPING = InstrumentMapping(spec=XAU, symbol="XAUUSD")


def synthetic_quotes(days: int = 2, seed: int = 7) -> QuoteSeries:
    rng = np.random.default_rng(seed)
    start = datetime(2026, 11, 16, tzinfo=UTC)  # a Monday
    index = pd.date_range(start, start + timedelta(days=days) - timedelta(seconds=1), freq="1s")
    mid = 4000.0 + np.cumsum(rng.normal(0.0, 0.05, len(index)))
    spread = 0.18 + rng.uniform(0.0, 0.22, len(index))
    frame = pd.DataFrame(
        {"bid_price": np.round(mid - spread / 2, 2), "ask_price": np.round(mid + spread / 2, 2)}, index=index
    )
    return QuoteSeries.from_frame(frame)


class CrossProbe(TradingOsStrategy):
    """Naive moving-average probe: it only exists to emit entries. It never chooses a volume — it cannot."""

    def __init__(self, gate: LocalRiskGate, stop_usd: float = 6.0) -> None:
        super().__init__(mapping=MAPPING, risk_gate=gate, initial_balance=10_000.0)
        self.stop_usd = stop_usd
        self.closes: list[float] = []
        self.bar_type = BarType.from_str("XAUUSD.SIM-5-MINUTE-MID-INTERNAL")

    def on_start(self) -> None:
        self.subscribe_quotes(MAPPING.instrument_id)
        self.subscribe_bars(self.bar_type)

    def on_bar(self, bar: Bar) -> None:
        self.closes.append(float(bar.close))
        if len(self.closes) < 31 or not self.portfolio.is_net_flat(MAPPING.instrument_id):
            return
        fast, slow = np.mean(self.closes[-10:]), np.mean(self.closes[-30:])
        prev_fast, prev_slow = np.mean(self.closes[-11:-1]), np.mean(self.closes[-31:-1])
        close = self.closes[-1]
        if prev_fast <= prev_slow and fast > slow:
            self.enter(Side.BUY, close - self.stop_usd, close + 2 * self.stop_usd)
        elif prev_fast >= prev_slow and fast < slow:
            self.enter(Side.SELL, close + self.stop_usd, close - 2 * self.stop_usd)


@pytest.fixture(scope="module")
def quotes() -> QuoteSeries:
    return synthetic_quotes()


def run(gate: LocalRiskGate, quotes: QuoteSeries, **venue: Any) -> Any:
    return run_backtest(
        mapping=MAPPING,
        quotes=quotes,
        strategy=CrossProbe(gate),
        venue=VenueSpec(**venue),
        strategy_config={"stop_usd": 6.0},
    )


def test_the_installed_engine_is_the_pinned_one() -> None:
    assert installed_engine_version() == PINNED_NAUTILUS_VERSION


def test_the_instrument_mapping_converts_lots_and_units_one_way_only() -> None:
    instrument = MAPPING.to_nautilus()
    assert instrument.price_precision == 2 and instrument.size_precision == 0
    assert MAPPING.lots_to_units(0.01) == Decimal(1) and MAPPING.lots_to_units(0.25) == Decimal(25)
    assert MAPPING.units_to_lots(25) == 0.25
    with pytest.raises(ValueError):
        MAPPING.lots_to_units(0.015)


def test_every_entry_is_sized_by_trading_os(quotes: QuoteSeries) -> None:
    report = run(LocalRiskGate(spec=XAU), quotes)
    allowed = [d for d in report.decisions if d.decision.allowed]
    assert allowed, "the probe produced no entry: the contract cannot be checked"
    assert len(report.positions) == len(allowed)
    gate_volumes = sorted(d.decision.volume_lots for d in allowed)
    engine_volumes = sorted(p.volume_lots for p in report.positions)
    assert engine_volumes == pytest.approx(gate_volumes)
    for d in allowed:
        assert d.decision.sizing is not None and d.decision.sizing.risk_at_stop <= d.decision.sizing.risk_budget


def test_a_tight_daily_budget_refuses_entries_inside_the_engine(quotes: QuoteSeries) -> None:
    # 0.3 % a day on 10 000: the first trade is sized to the remaining budget, loses 0.25 %, and the 0.05 % left is below the risk of
    # the minimum lot — the money management refuses (min_volume_exceeds_risk) before the limit itself is reached. Measured 2026-11-26.
    tight = LocalRiskGate(
        spec=XAU, profile=RiskProfile(configured=True, drawdown=DrawdownPolicy(daily_loss_limit_percent=0.3))
    )
    free = run(LocalRiskGate(spec=XAU), quotes)
    limited = run(tight, quotes)
    assert limited.refusals, "the tight budget refused nothing"
    assert all(code.startswith(("locked:", "allowance:", "sizing:")) for code in limited.refusals), limited.refusals
    assert len(limited.positions) < len(free.positions)
    for d in limited.decisions:
        if d.decision.allowed and d.decision.sizing is not None:
            assert d.decision.sizing.risk_at_stop <= 30.0  # never more than the day's budget at the stop


def test_a_backtest_replays_identically_and_says_what_it_did_not_model(quotes: QuoteSeries) -> None:
    first, second = (
        run(LocalRiskGate(spec=XAU), quotes, prob_slippage=0.3),
        run(LocalRiskGate(spec=XAU), quotes, prob_slippage=0.3),
    )
    assert first.manifest_hash == second.manifest_hash
    assert first.final_balance == second.final_balance
    assert [p.realized_pnl for p in first.positions] == [p.realized_pnl for p in second.positions]
    assert first.manifest["engine"]["version"] == PINNED_NAUTILUS_VERSION
    assert first.manifest["quotes"]["sha256"] == quotes.fingerprint()
    assert {"swap", "latency", "economic_calendar"} <= set(first.manifest["not_modelled"])


class Broken(CrossProbe):
    def on_bar(self, bar: Bar) -> None:
        raise ZeroDivisionError("boom")


def test_a_strategy_exception_fails_the_run_instead_of_being_swallowed(quotes: QuoteSeries) -> None:
    # NautilusTrader v2 logs a callback exception and continues; Trading OS refuses to call that a result.
    with pytest.raises(StrategyFaultError) as caught:
        run_backtest(mapping=MAPPING, quotes=quotes, strategy=Broken(LocalRiskGate(spec=XAU)))
    assert caught.value.faults[0].callback == "on_bar"
    assert "ZeroDivisionError" in caught.value.faults[0].error


def test_a_commission_is_refused_until_it_is_modelled(quotes: QuoteSeries) -> None:
    with pytest.raises(NotImplementedError):
        run(LocalRiskGate(spec=XAU), quotes, commission_per_lot_round_trip=7.0)


def test_crossed_or_naive_quotes_are_refused() -> None:
    index = pd.date_range("2026-11-16", periods=2, freq="1s")
    with pytest.raises(ValueError):
        QuoteSeries.from_frame(pd.DataFrame({"bid_price": [1.0, 1.0], "ask_price": [1.1, 1.1]}, index=index))
    crossed = pd.DataFrame({"bid_price": [1.2, 1.0], "ask_price": [1.1, 1.1]}, index=index.tz_localize("UTC"))
    with pytest.raises(ValueError):
        QuoteSeries.from_frame(crossed)
