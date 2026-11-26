"""Reproducible backtests on NautilusTrader v2 (ADR 0047 §4, ADR 0050).

``run_backtest`` takes a declarative venue description, an instrument mapping, quotes and a strategy, runs the engine, and returns a
report whose ``manifest`` carries everything needed to replay it identically: engine version, venue and cost models, seed, the hash of
the quotes, of the strategy configuration and (when given) of the strategy code. ``manifest_hash`` fingerprints the whole set.

Costs, said honestly:
* spread: the bid/ask of each quote (variable spread when the data carry it);
* slippage: the engine's probabilistic fill model, seeded;
* commission: 0 for now (Exness Standard charges none — ADR 0036 §7). A per-lot commission model is lot E2; until then a non-zero value
  is refused rather than approximated;
* swap, latency: not modelled yet (lot E2) — the report lists them under ``not_modelled``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from typing import Any

import pandas as pd
from nautilus_trader.backtest import BacktestEngine, BacktestEngineConfig
from nautilus_trader.execution import FillModel, FixedFeeModel
from nautilus_trader.model import AccountType, Currency, Money, OmsType, Quantity, QuoteTick, TraderId

from trading_os.platform.engine import assert_pinned_engine
from trading_os.platform.engine.instruments import InstrumentMapping
from trading_os.platform.engine.manifest import manifest_hash, quotes_hash
from trading_os.platform.sdk.strategy import RecordedDecision, StrategyFault, TradingOsStrategy

NOT_MODELLED = ("swap", "latency", "economic_calendar", "broker_connection")


class StrategyFaultError(RuntimeError):
    """The strategy raised during the run: its result is not a result (the engine would have carried on without it)."""

    def __init__(self, faults: Sequence[StrategyFault]) -> None:
        first = faults[0]
        super().__init__(f"{len(faults)} strategy fault(s); first in {first.callback}: {first.error}")
        self.faults = tuple(faults)


@dataclass(frozen=True)
class VenueSpec:
    name: str = "SIM"
    starting_balance: float = 10_000.0
    currency: str = "USD"
    leverage: int = 100
    oms: str = "HEDGING"  # MT5 hedging accounts
    prob_slippage: float = 0.0
    random_seed: int = 42
    commission_per_lot_round_trip: float = 0.0


@dataclass(frozen=True)
class QuoteSeries:
    """Quotes as the engine will receive them. Timestamps are UTC nanoseconds (pandas 3 defaults to microseconds: convert first)."""

    ts_ns: Sequence[int]
    bids: Sequence[float]
    asks: Sequence[float]

    @classmethod
    def from_frame(cls, frame: pd.DataFrame) -> QuoteSeries:
        index = frame.index
        if not isinstance(index, pd.DatetimeIndex) or index.tz is None:
            raise ValueError("quotes need a timezone-aware DatetimeIndex (UTC)")
        if not index.is_monotonic_increasing:
            raise ValueError("quotes must be sorted by time")
        ts = index.tz_convert("UTC").as_unit("ns").asi8
        bids = frame["bid_price"].to_numpy(dtype=float)
        asks = frame["ask_price"].to_numpy(dtype=float)
        if (asks < bids).any():
            raise ValueError("an ask below its bid: crossed quotes are refused, not repaired")
        return cls(ts_ns=[int(t) for t in ts], bids=bids.tolist(), asks=asks.tolist())

    def fingerprint(self) -> str:
        return quotes_hash(self.ts_ns, self.bids, self.asks)


@dataclass(frozen=True)
class PositionRecord:
    side: str
    volume_lots: float
    avg_px_open: float
    avg_px_close: float | None
    realized_pnl: float
    is_closed: bool


@dataclass(frozen=True)
class BacktestReport:
    manifest: dict[str, Any]
    manifest_hash: str
    final_balance: float
    positions: tuple[PositionRecord, ...]
    orders: int
    decisions: tuple[RecordedDecision, ...]
    stats: dict[str, Any] = field(default_factory=dict)

    @property
    def refusals(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for d in self.decisions:
            if not d.decision.allowed and d.decision.refusal:
                counts[d.decision.refusal] = counts.get(d.decision.refusal, 0) + 1
        return counts


def run_backtest(
    *,
    mapping: InstrumentMapping,
    quotes: QuoteSeries,
    strategy: TradingOsStrategy,
    venue: VenueSpec = VenueSpec(),
    strategy_config: Any = None,
    strategy_code_hash: str | None = None,
    engine_log: bool = False,
) -> BacktestReport:
    engine_version = assert_pinned_engine()
    if venue.commission_per_lot_round_trip:
        raise NotImplementedError("per-lot commission is lot E2: refused rather than approximated")
    if venue.name != mapping.venue:
        raise ValueError(f"venue {venue.name!r} does not match the instrument mapping's {mapping.venue!r}")

    instrument = mapping.to_nautilus()
    currency = Currency.from_str(venue.currency)
    size = Quantity(1_000_000, 0)
    ticks = [
        QuoteTick(instrument.id, mapping.price(b), mapping.price(a), size, size, t, t)
        for t, b, a in zip(quotes.ts_ns, quotes.bids, quotes.asks, strict=True)
    ]

    # The engine's own log goes to stdout at INFO; it is bypassed unless asked. Strategy faults are not lost with it: the SDK records
    # every exception raised in a callback (``TradingOsStrategy.faults``) and the report carries them.
    engine = BacktestEngine(BacktestEngineConfig(trader_id=TraderId("TRADINGOS-001"), bypass_logging=not engine_log))
    try:
        engine.add_venue(
            venue=instrument.id.venue,
            oms_type=getattr(OmsType, venue.oms),
            account_type=AccountType.MARGIN,
            base_currency=currency,
            starting_balances=[Money(venue.starting_balance, currency)],
            default_leverage=Decimal(venue.leverage),
            fill_model=FillModel(
                prob_fill_on_limit=1.0, prob_slippage=venue.prob_slippage, random_seed=venue.random_seed
            ),
            fee_model=FixedFeeModel(Money(0, currency)),
        )
        engine.add_instrument(instrument)
        engine.add_data(ticks)
        engine.add_strategy(strategy)
        engine.run()

        positions = tuple(
            PositionRecord(
                side="BUY" if str(p.entry).endswith("BUY") else "SELL",
                volume_lots=mapping.units_to_lots(float(p.peak_qty)),
                avg_px_open=float(p.avg_px_open),
                avg_px_close=float(p.avg_px_close) if p.is_closed else None,
                realized_pnl=float(p.realized_pnl.as_double()) if p.realized_pnl is not None else 0.0,
                is_closed=bool(p.is_closed),
            )
            for p in engine.cache.positions()
        )
        orders = len(engine.cache.orders())
        account = engine.portfolio.account(instrument.id.venue)
        if account is None:
            raise RuntimeError(f"the engine has no account for venue {venue.name}")
        final_balance = float(account.balance_total(currency).as_double())
        result = engine.get_result()
        stats = {"pnls": dict(result.stats_pnls), "returns": dict(result.stats_returns)}
    finally:
        engine.dispose()
    if strategy.faults:
        raise StrategyFaultError(strategy.faults)

    manifest: dict[str, Any] = {
        "engine": {"name": "nautilus_trader", "version": engine_version},
        "instrument": {
            "symbol": mapping.symbol,
            "broker_symbol": mapping.spec.name,
            "spec": mapping.spec.model_dump(mode="json"),
        },
        "venue": asdict(venue),
        "quotes": {
            "count": len(quotes.ts_ns),
            "first_ns": quotes.ts_ns[0] if quotes.ts_ns else None,
            "last_ns": quotes.ts_ns[-1] if quotes.ts_ns else None,
            "sha256": quotes.fingerprint(),
        },
        "strategy": {
            "class": f"{type(strategy).__module__}.{type(strategy).__qualname__}",
            "config": strategy_config,
            "code_sha256": strategy_code_hash,
        },
        "not_modelled": list(NOT_MODELLED),
    }
    return BacktestReport(
        manifest=manifest,
        manifest_hash=manifest_hash(manifest),
        final_balance=final_balance,
        positions=positions,
        orders=orders,
        decisions=tuple(strategy.decisions),
        stats=stats,
    )
