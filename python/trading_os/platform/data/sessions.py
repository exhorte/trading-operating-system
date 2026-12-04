"""When the market is closed, so that a pause in the data is told apart from a hole (15 §1.5).

The default calendar is that of spot metals and FX CFDs, in New York time (DST-aware, ADR 0030): closed from Friday 17:00 to Sunday 18:00,
and every weekday from 17:00 to 18:00 (the daily rollover). Public holidays and a broker's own shortened sessions are **not** in it:
the quality report says so (``not_checked``), and a gap on such a day is reported as a gap.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

NS = 1_000_000_000
NEW_YORK = ZoneInfo("America/New_York")


def to_ns(moment: datetime) -> int:
    if moment.tzinfo is None:
        raise ValueError("a time without a zone: give it in UTC")
    delta = moment.astimezone(UTC) - datetime(1970, 1, 1, tzinfo=UTC)
    return (delta.days * 86_400 + delta.seconds) * NS + delta.microseconds * 1000


def from_ns(ns: int) -> datetime:
    return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=ns // 1000)


@dataclass(frozen=True)
class MarketCalendar:
    zone: ZoneInfo = NEW_YORK
    daily_close: time = time(17, 0)
    daily_open: time = time(18, 0)
    weekend_close_day: int = 4  # Friday
    weekend_open_day: int = 6  # Sunday
    name: str = "metals-fx-cfd (New York 17:00 rollover, Friday 17:00 → Sunday 18:00)"

    def _local(self, day: date, at: time) -> datetime:
        return datetime.combine(day, at, tzinfo=self.zone).astimezone(UTC)

    def closures(self, start: datetime, end: datetime) -> Iterator[tuple[datetime, datetime]]:
        """The closed periods that meet ``[start, end)``, in UTC, in order (a weekend is one period)."""
        day = start.astimezone(self.zone).date() - timedelta(days=3)
        last = end.astimezone(self.zone).date() + timedelta(days=1)
        while day <= last:
            weekday = day.weekday()
            if weekday == self.weekend_close_day:
                closed = (
                    self._local(day, self.daily_close),
                    self._local(day + timedelta(days=(self.weekend_open_day - weekday) % 7), self.daily_open),
                )
            elif weekday in (5, 6):
                closed = None  # inside the weekend
            else:
                closed = (self._local(day, self.daily_close), self._local(day, self.daily_open))
            if closed is not None and closed[1] > start and closed[0] < end:
                yield closed
            day += timedelta(days=1)

    def open_intervals(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        cursor, found = start, []
        for closed_from, closed_to in self.closures(start, end):
            if closed_from > cursor:
                found.append((cursor, min(closed_from, end)))
            cursor = max(cursor, closed_to)
        if cursor < end:
            found.append((cursor, end))
        return found

    def is_open(self, moment: datetime) -> bool:
        return not any(a <= moment < b for a, b in self.closures(moment, moment + timedelta(microseconds=1)))

    def closed_between(self, earlier_ns: int, later_ns: int) -> bool:
        """Whether a closure lies between two observations: then the pause between them is the market's, not a hole."""
        return any(True for _ in self.closures(from_ns(earlier_ns), from_ns(later_ns)))


DEFAULT_CALENDAR = MarketCalendar()
