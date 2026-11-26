# ruff: noqa
# Exploratory spike kept as evidence (ADR 0050), not production code.
"""Spike (Phase B, 2026-11-26): can NautilusTrader be the main engine of Trading OS?

Question tested — not a strategy, not an edge claim:
  1. Does NautilusTrader 1.231 install and run on this Windows / Python 3.14 workstation?
  2. Can a gold CFD shaped like Exness XAUUSDm (100 oz contract, 0.01 lot step) be modelled, with bid/ask quotes and a
     variable spread?
  3. Can a Nautilus strategy be forced through the *existing* Trading OS risk engine (``evaluate_risk_state``,
     ``risk_allowance``) and money management (``size_position``) before any order exists?
  4. How fast is it on a week of one-second quotes?

The data are SYNTHETIC (a seeded random walk; no market data is stored locally and MetaTrader was closed on purpose).
Every number this script prints is about the engine, never about a strategy's merit.

Run from ``python/``:  .venv\\Scripts\\python.exe spikes\\nautilus_xauusd\\spike.py
"""

from __future__ import annotations

import os
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import numpy as np
import pandas as pd
from nautilus_trader.backtest.engine import BacktestEngine, BacktestEngineConfig
from nautilus_trader.backtest.models import FillModel
from nautilus_trader.config import LoggingConfig, StrategyConfig
from nautilus_trader.model.currencies import USD
from nautilus_trader.model.data import Bar, BarType, QuoteTick
from nautilus_trader.model.enums import AccountType, AssetClass, OmsType, OrderSide, PositionSide
from nautilus_trader.model.identifiers import InstrumentId, Symbol, TraderId, Venue
from nautilus_trader.model.instruments import Cfd
from nautilus_trader.model.objects import Money, Price, Quantity
from nautilus_trader.persistence.wranglers import QuoteTickDataWrangler
from nautilus_trader.trading.strategy import Strategy

from trading_os.domain.market.models import SymbolSpec
from trading_os.domain.primitives import Side
from trading_os.domain.risk.evaluate import RiskInputs, evaluate_risk_state, risk_allowance
from trading_os.domain.risk.policy import DrawdownPolicy, RiskProfile
from trading_os.domain.risk.sizing import size_position
from trading_os.shared.errors import SizingError

VENUE = Venue("SIM")
# SPIKE_DAILY_LOSS=0.5 tightens the daily loss limit to show the Trading OS lock refusing entries inside Nautilus.
PROFILE = RiskProfile(
    configured=True,
    drawdown=DrawdownPolicy(daily_loss_limit_percent=float(os.environ.get("SPIKE_DAILY_LOSS", "5.0"))),
)
CONTRACT_OZ = 100  # Exness XAUUSDm: 1 lot = 100 oz; 0.01 lot = 1 oz = one Nautilus unit
START_BALANCE = 10_000.0


def make_instrument() -> Cfd:
    return Cfd(
        instrument_id=InstrumentId(Symbol("XAUUSD"), VENUE),
        raw_symbol=Symbol("XAUUSDm"),
        asset_class=AssetClass.COMMODITY,
        quote_currency=USD,
        price_precision=2,
        size_precision=0,
        price_increment=Price.from_str("0.01"),
        size_increment=Quantity.from_int(1),
        lot_size=Quantity.from_int(CONTRACT_OZ),
        max_quantity=Quantity.from_int(200 * CONTRACT_OZ),
        min_quantity=Quantity.from_int(1),
        margin_init=Decimal("0.01"),
        margin_maint=Decimal("0.005"),
        maker_fee=Decimal(0),
        taker_fee=Decimal(0),
        ts_event=0,
        ts_init=0,
    )


# The same facts, as the Trading OS sizing reads them from MT5 (symbol_info).
XAU_SPEC = SymbolSpec(
    name="XAUUSDm",
    currency_base="XAU",
    currency_profit="USD",
    digits=2,
    point=0.01,
    tick_size=0.01,
    tick_value=1.0,  # 0.01 $ × 100 oz
    contract_size=CONTRACT_OZ,
    volume_min=0.01,
    volume_max=200.0,
    volume_step=0.01,
)


def synthetic_quotes(days: int = 5, seed: int = 7) -> pd.DataFrame:
    """One quote per second on weekdays; mid = seeded random walk; spread 0.18–0.40 $, ×3 around 21:00–22:00 UTC."""
    rng = np.random.default_rng(seed)
    start = datetime(2026, 11, 16, tzinfo=UTC)  # a Monday
    stamps: list[pd.DatetimeIndex] = []
    for d in range(days):
        day = start + timedelta(days=d)
        stamps.append(pd.date_range(day, day + timedelta(hours=23, minutes=59, seconds=59), freq="1s"))
    index = stamps[0].append(stamps[1:])
    n = len(index)
    mid = 4000.0 + np.cumsum(rng.normal(0.0, 0.05, n))
    spread = 0.18 + rng.uniform(0.0, 0.22, n)
    rollover = (index.hour == 21)
    spread = np.where(rollover, spread * 3, spread)
    frame = pd.DataFrame(
        {
            "bid_price": np.round(mid - spread / 2, 2),
            "ask_price": np.round(mid + spread / 2, 2),
            "bid_size": 1_000_000.0,
            "ask_size": 1_000_000.0,
        },
        index=index,
    )
    return frame


class GatedConfig(StrategyConfig, frozen=True):
    instrument_id: InstrumentId
    bar_type: BarType
    stop_usd: float = 6.0
    target_r: float = 2.0
    fast: int = 10
    slow: int = 30


class GatedProbe(Strategy):
    """A deliberately naive moving-average probe whose only job is to emit entries, so the risk path is exercised.

    It never chooses a size: Trading OS money management does, after the Trading OS risk engine has allowed the trade.
    """

    def __init__(self, config: GatedConfig) -> None:
        super().__init__(config)
        self.closes: list[float] = []
        self.refused: dict[str, int] = {}
        self.allowed = 0
        self.trades_today = 0
        self.day: int | None = None
        self.day_start_equity = START_BALANCE

    def on_start(self) -> None:
        self.instrument = self.cache.instrument(self.config.instrument_id)
        self.subscribe_quote_ticks(self.config.instrument_id)
        self.subscribe_bars(self.config.bar_type)

    def _equity(self) -> tuple[float, float]:
        account = self.portfolio.account(VENUE)
        balance = float(account.balance_total(USD).as_double())
        unrealized = self.portfolio.unrealized_pnl(self.config.instrument_id)
        return balance + (float(unrealized.as_double()) if unrealized is not None else 0.0), balance

    def on_bar(self, bar: Bar) -> None:
        self.closes.append(float(bar.close))
        if len(self.closes) < self.config.slow:
            return
        now = datetime.fromtimestamp(bar.ts_event / 1e9, tz=UTC)
        if self.day != now.toordinal():
            self.day, self.trades_today = now.toordinal(), 0
            self.day_start_equity = self._equity()[0]
        if not self.portfolio.is_flat(self.config.instrument_id):
            return
        fast = sum(self.closes[-self.config.fast :]) / self.config.fast
        slow = sum(self.closes[-self.config.slow :]) / self.config.slow
        prev_fast = sum(self.closes[-self.config.fast - 1 : -1]) / self.config.fast
        prev_slow = sum(self.closes[-self.config.slow - 1 : -1]) / self.config.slow
        if prev_fast <= prev_slow and fast > slow:
            self._enter(Side.BUY, now)
        elif prev_fast >= prev_slow and fast < slow:
            self._enter(Side.SELL, now)

    def _refuse(self, code: str) -> None:
        self.refused[code] = self.refused.get(code, 0) + 1

    def _enter(self, side: Side, now: datetime) -> None:
        quote = self.cache.quote_tick(self.config.instrument_id)
        if quote is None:
            return self._refuse("no_quote")
        bid, ask = float(quote.bid_price), float(quote.ask_price)
        entry = ask if side is Side.BUY else bid
        stop = entry - side.direction * self.config.stop_usd
        target = entry + side.direction * self.config.stop_usd * self.config.target_r
        equity, balance = self._equity()
        inputs = RiskInputs(
            account_id="sim-xau",
            now=now,
            profile=PROFILE,
            initial_balance=START_BALANCE,
            reference_fixed=True,
            day_start_equity=self.day_start_equity,
            week_start_equity=START_BALANCE,
            equity=equity,
            balance=balance,
            open_positions=0,
            trades_today=self.trades_today,
            consecutive_losses=0,
            spread=ask - bid,
            require_tick=True,
            agent_connected=True,
            in_trading_window=True,
            calendar=(),
        )
        state = evaluate_risk_state(inputs)
        if state.mode.value == "locked":
            return self._refuse(f"locked:{state.lockout_reason}")
        allowance = risk_allowance(inputs)
        if allowance.status != "allowed":
            return self._refuse(f"allowance:{allowance.reason}")
        try:
            sized = size_position(
                balance=balance,
                risk_percent=allowance.risk_percent,
                side=side,
                entry_price=entry,
                stop_loss=stop,
                spec=XAU_SPEC,
                spread=ask - bid,
            )
        except SizingError as exc:
            return self._refuse(f"sizing:{exc.code}")
        units = round(sized.volume * CONTRACT_OZ)
        bracket = self.order_factory.bracket(
            instrument_id=self.config.instrument_id,
            order_side=OrderSide.BUY if side is Side.BUY else OrderSide.SELL,
            quantity=self.instrument.make_qty(units),
            sl_trigger_price=self.instrument.make_price(stop),
            tp_price=self.instrument.make_price(target),
        )
        self.submit_order_list(bracket)
        self.allowed += 1
        self.trades_today += 1

    def on_stop(self) -> None:
        self.close_all_positions(self.config.instrument_id)


def main() -> None:
    t0 = time.perf_counter()
    instrument = make_instrument()
    frame = synthetic_quotes()
    quotes: list[QuoteTick] = QuoteTickDataWrangler(instrument).process(frame)
    t_data = time.perf_counter() - t0

    engine = BacktestEngine(
        BacktestEngineConfig(trader_id=TraderId("SPIKE-001"), logging=LoggingConfig(log_level="ERROR"))
    )
    engine.add_venue(
        venue=VENUE,
        oms_type=OmsType.HEDGING,
        account_type=AccountType.MARGIN,
        base_currency=USD,
        starting_balances=[Money(START_BALANCE, USD)],
        default_leverage=Decimal(100),
        fill_model=FillModel(prob_fill_on_limit=1.0, prob_slippage=0.3, random_seed=42),
    )
    engine.add_instrument(instrument)
    engine.add_data(quotes)
    bar_type = BarType.from_str("XAUUSD.SIM-5-MINUTE-MID-INTERNAL")
    probe = GatedProbe(GatedConfig(instrument_id=instrument.id, bar_type=bar_type))
    engine.add_strategy(probe)

    t1 = time.perf_counter()
    engine.run()
    t_run = time.perf_counter() - t1

    positions = engine.cache.positions()
    closed = [p for p in positions if p.is_closed]
    stats = engine.portfolio.analyzer.get_performance_stats_pnls()
    general = engine.portfolio.analyzer.get_performance_stats_general()
    account = engine.portfolio.account(VENUE)
    print(f"quotes={len(quotes):,} data_build_s={t_data:.1f} run_s={t_run:.1f} quotes_per_s={len(quotes) / t_run:,.0f}")
    print(f"entries_allowed={probe.allowed} refused={probe.refused}")
    print(f"positions={len(positions)} closed={len(closed)} orders={len(engine.cache.orders())}")
    print(f"final_balance={account.balance_total(USD)}")
    sides = {PositionSide.LONG: 0, PositionSide.SHORT: 0}
    for p in positions:
        if p.entry == OrderSide.BUY:
            sides[PositionSide.LONG] += 1
        else:
            sides[PositionSide.SHORT] += 1
    print(f"longs={sides[PositionSide.LONG]} shorts={sides[PositionSide.SHORT]}")
    sizes = sorted({float(p.peak_qty) for p in positions})
    print(f"distinct_position_sizes_oz={sizes[:10]}{'…' if len(sizes) > 10 else ''}")
    print("pnl_stats=", {k: round(v, 4) if isinstance(v, float) else v for k, v in stats.items()})
    print("general_stats=", {k: round(v, 4) if isinstance(v, float) else v for k, v in general.items()})
    engine.dispose()


if __name__ == "__main__":
    main()
