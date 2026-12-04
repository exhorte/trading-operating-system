"""The quality of a dataset, checked as it streams in (15 §1.5). A ``fail`` never becomes a dataset.

| check | severity | what it counts |
|---|---|---|
| ``empty`` | fail | no row at all |
| ``time_backwards`` | fail | a timestamp earlier than the one before it (the engine needs time in order) |
| ``bad_price`` | fail | a price that is missing, not finite, or not positive |
| ``crossed_quote`` | fail | an ask below its bid (refused by the engine too, never repaired) |
| ``incoherent_bar`` | fail | a high below the open or close, a low above them |
| ``duplicate_time`` | warn | the same timestamp twice in a row |
| ``gap`` | warn | a pause longer than the threshold with no market closure inside it |
| ``closed_market_data`` | warn | an observation while the calendar says the market is closed |
| ``spread_spike`` | warn | a spread over ``k`` times the median spread of its block |
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pyarrow as pa

from trading_os.platform.data.models import DataKind, QualityIssue, QualityReport
from trading_os.platform.data.sessions import DEFAULT_CALENDAR, MarketCalendar, from_ns, to_ns

FAIL_CHECKS = ("empty", "time_backwards", "bad_price", "crossed_quote", "incoherent_bar")
NOT_CHECKED = (
    "public holidays and a broker's own shortened sessions (a gap on such a day is reported as a gap)",
    "changes of the instrument's specification (contract size, digits) over the period",
    "whether the prices are the broker's: a file is taken as it is",
)


@dataclass
class _Tally:
    count: int = 0
    examples: list[str] = field(default_factory=list)

    def add(self, ts_ns: np.ndarray, limit: int) -> None:
        self.count += int(ts_ns.size)
        for value in ts_ns[: max(0, limit - len(self.examples))]:
            self.examples.append(from_ns(int(value)).isoformat())


class QualityChecker:
    def __init__(
        self,
        kind: DataKind,
        *,
        calendar: MarketCalendar = DEFAULT_CALENDAR,
        timeframe_seconds: int | None = None,
        quote_gap_seconds: int = 300,
        spread_spike_factor: float = 10.0,
        spike_min_rows: int = 100,
        examples: int = 5,
    ) -> None:
        self.kind = kind
        self.calendar = calendar
        gap_seconds = 2 * timeframe_seconds if kind == "bars" and timeframe_seconds else quote_gap_seconds
        self.gap_ns = gap_seconds * 1_000_000_000
        self.spike_factor = spread_spike_factor
        self.spike_min_rows = spike_min_rows
        self.examples = examples
        self.rows = 0
        self.first: int | None = None
        self.last: int | None = None
        self.tallies: dict[str, _Tally] = {}
        self.thresholds = {
            "gapSeconds": gap_seconds, "spreadSpikeFactor": spread_spike_factor, "spreadSpikeMinRows": spike_min_rows,
            "calendar": calendar.name,
        }  # fmt: skip

    def _flag(self, check: str, ts: np.ndarray, mask: np.ndarray) -> None:
        if mask.any():
            self.tallies.setdefault(check, _Tally()).add(ts[mask], self.examples)

    def update(self, batch: pa.RecordBatch | pa.Table) -> None:
        if batch.num_rows == 0:
            return
        ts = batch.column("ts").to_numpy(zero_copy_only=False).astype(np.int64)
        previous = (
            np.concatenate(([self.last], ts[:-1])) if self.last is not None else np.concatenate(([ts[0]], ts[:-1]))
        )
        step = ts - previous
        self._flag("time_backwards", ts, step < 0)
        self._flag("duplicate_time", ts, (step == 0) & (np.arange(ts.size) > (0 if self.last is None else -1)))
        for index in np.nonzero(step > self.gap_ns)[0]:
            if not self.calendar.closed_between(int(previous[index]), int(ts[index])):
                self._flag("gap", ts[index : index + 1], np.array([True]))
        self._closed(ts)
        if self.kind == "quotes":
            self._quotes(batch, ts)
        else:
            self._bars(batch, ts)
        self.rows += ts.size
        self.first = int(ts[0]) if self.first is None else self.first
        self.last = int(ts[-1])

    def _closed(self, ts: np.ndarray) -> None:
        start, end = from_ns(int(ts.min())), from_ns(int(ts.max()) + 1)
        closures = list(self.calendar.closures(start, end))
        if not closures:
            return
        starts = np.array([to_ns(a) for a, _ in closures], dtype=np.int64)
        ends = np.array([to_ns(b) for _, b in closures], dtype=np.int64)
        index = np.searchsorted(starts, ts, side="right") - 1
        inside = (index >= 0) & (ts < ends[np.clip(index, 0, None)])
        self._flag("closed_market_data", ts, inside)

    def _prices(self, batch: pa.RecordBatch | pa.Table, names: tuple[str, ...]) -> list[np.ndarray]:
        return [batch.column(n).to_numpy(zero_copy_only=False).astype(np.float64) for n in names]

    def _quotes(self, batch: pa.RecordBatch | pa.Table, ts: np.ndarray) -> None:
        bid, ask = self._prices(batch, ("bid", "ask"))
        bad = ~np.isfinite(bid) | ~np.isfinite(ask) | (bid <= 0) | (ask <= 0)
        self._flag("bad_price", ts, bad)
        self._flag("crossed_quote", ts, ~bad & (ask < bid))
        spread = ask - bid
        valid = ~bad & (spread > 0)
        if valid.sum() >= self.spike_min_rows:
            median = float(np.median(spread[valid]))
            self._flag("spread_spike", ts, valid & (spread > self.spike_factor * median))

    def _bars(self, batch: pa.RecordBatch | pa.Table, ts: np.ndarray) -> None:
        o, h, low, c = self._prices(batch, ("open", "high", "low", "close"))
        bad = np.zeros(ts.size, dtype=bool)
        for values in (o, h, low, c):
            bad |= ~np.isfinite(values) | (values <= 0)
        self._flag("bad_price", ts, bad)
        incoherent = (h < np.maximum(o, c)) | (low > np.minimum(o, c)) | (low > h)
        self._flag("incoherent_bar", ts, ~bad & incoherent)

    def report(self) -> QualityReport:
        if self.rows == 0:
            self.tallies["empty"] = _Tally(count=1)
        issues = [
            QualityIssue(
                check=name,
                count=tally.count,
                severity="fail" if name in FAIL_CHECKS else "warn",
                examples=tally.examples,
            )
            for name, tally in sorted(self.tallies.items())
        ]
        verdict = "fail" if any(i.severity == "fail" for i in issues) else "warn" if issues else "pass"
        return QualityReport(
            verdict=verdict,
            rows=self.rows,
            first_ts=None if self.first is None else from_ns(self.first),
            last_ts=None if self.last is None else from_ns(self.last),
            issues=issues,
            thresholds=self.thresholds,
            not_checked=list(NOT_CHECKED),
        )
