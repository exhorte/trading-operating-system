"""Synthetic data: a seeded random walk, only while the market is open. The same request is the same data, to the last digit, so a
synthetic dataset imported twice is one dataset. It is always marked ``synthetic`` and never evidence."""

from __future__ import annotations

import math
from collections.abc import Iterator
from datetime import timedelta

import numpy as np
import pyarrow as pa

from trading_os.platform.data.frames import BARS, QUOTES
from trading_os.platform.data.models import TIMEFRAME_SECONDS, DatasetImportRequest, SyntheticSource
from trading_os.platform.data.sessions import NS, MarketCalendar, to_ns

BLOCK = timedelta(hours=1)
DECIMALS = 3


def fetch_synthetic(
    request: DatasetImportRequest, source: SyntheticSource, calendar: MarketCalendar
) -> Iterator[pa.RecordBatch]:
    assert request.start is not None and request.end is not None  # the request's own validator says so
    rng = np.random.default_rng(source.seed)
    price = source.start_price
    for opened, closed in calendar.open_intervals(request.start, request.end):
        if request.kind == "quotes":
            cursor = opened
            while cursor < closed:
                block_end = min(cursor + BLOCK, closed)
                batch, price = _quotes(rng, source, to_ns(cursor), to_ns(block_end), price)
                if batch.num_rows:
                    yield batch
                cursor = block_end
        else:
            assert request.timeframe is not None
            batch, price = _bars(rng, source, to_ns(opened), to_ns(closed), TIMEFRAME_SECONDS[request.timeframe], price)
            if batch.num_rows:
                yield batch


def _quotes(
    rng: np.random.Generator, source: SyntheticSource, start: int, end: int, price: float
) -> tuple[pa.RecordBatch, float]:
    span_ms = (end - start) // 1_000_000
    expected = max(1, int(span_ms / source.mean_interval_ms))
    gaps = rng.exponential(source.mean_interval_ms, size=expected * 2 + 10)
    offsets = np.cumsum(gaps)
    offsets = offsets[offsets < span_ms]
    ts = start + (offsets * 1_000_000).astype(np.int64)
    ts = np.unique(ts)  # two draws in the same nanosecond are one quote
    dt = np.diff(np.concatenate(([start], ts))) / NS
    mid = price + np.cumsum(rng.normal(0.0, source.volatility * np.sqrt(np.maximum(dt, 1e-9))))
    mid = np.maximum(mid, source.start_price * 0.05)
    spread = source.spread * rng.lognormal(0.0, 0.25, size=ts.size)
    bid = np.round(mid - spread / 2, DECIMALS)
    ask = np.round(np.maximum(mid + spread / 2, bid + 10**-DECIMALS), DECIMALS)
    last = float(mid[-1]) if mid.size else price
    return pa.RecordBatch.from_arrays([pa.array(ts), pa.array(bid), pa.array(ask)], schema=QUOTES), last


def _bars(
    rng: np.random.Generator, source: SyntheticSource, start: int, end: int, seconds: int, price: float
) -> tuple[pa.RecordBatch, float]:
    step = seconds * NS
    first = math.ceil(start / step) * step
    ts = np.arange(first, end, step, dtype=np.int64)
    scale = source.volatility * math.sqrt(seconds)
    moves = rng.normal(0.0, scale, size=ts.size)
    closes = np.maximum(price + np.cumsum(moves), source.start_price * 0.05)
    opens = np.concatenate(([price], closes[:-1]))
    highs = np.maximum(opens, closes) + np.abs(rng.normal(0.0, scale / 2, size=ts.size))
    lows = np.minimum(opens, closes) - np.abs(rng.normal(0.0, scale / 2, size=ts.size))
    volume = rng.integers(10, 500, size=ts.size).astype(np.float64)
    columns = [np.round(v, DECIMALS) for v in (opens, highs, lows, closes)]
    last = float(closes[-1]) if closes.size else price
    return pa.RecordBatch.from_arrays(
        [pa.array(ts), *(pa.array(c) for c in columns), pa.array(volume)], schema=BARS
    ), last
