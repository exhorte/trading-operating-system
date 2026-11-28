"""Hours during which a worker claims no **heavy** job (a backtest, a study): research must not slow real trading on the same machine
(risk A2.6 of docs/strategy-platform/04, decision 13 §5).

Today the windows are a setting (``RESEARCH_QUIET_WINDOWS``, local times in ``RESEARCH_QUIET_TIMEZONE``), empty by default: there is no
DEMO or LIVE deployment yet. When the Deployment Manager exists (lot G3), the windows will come from the trading windows of the running
DEMO and LIVE deployments.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from typing import Protocol
from zoneinfo import ZoneInfo

from trading_os.shared.errors import ValidationFailed


class QuietWindow(Protocol):
    def active(self, now: datetime) -> bool: ...


class NeverQuiet:
    def active(self, now: datetime) -> bool:
        return False


NEVER_QUIET = NeverQuiet()


@dataclass(frozen=True)
class DailyQuietWindows:
    windows: tuple[tuple[time, time], ...]
    zone: ZoneInfo

    @classmethod
    def parse(cls, text: str, zone: str) -> QuietWindow:
        """``"08:00-11:00,13:00-16:00"`` in ``zone`` (a window may cross midnight: ``"22:00-02:00"``). Empty text: never quiet."""
        if not text.strip():
            return NEVER_QUIET
        try:
            tz = ZoneInfo(zone)
        except (KeyError, ValueError) as error:
            raise ValidationFailed(f"unknown time zone {zone!r}") from error
        windows: list[tuple[time, time]] = []
        for part in text.split(","):
            try:
                start_text, end_text = part.strip().split("-")
                start, end = time.fromisoformat(start_text.strip()), time.fromisoformat(end_text.strip())
            except ValueError as error:
                raise ValidationFailed(f"a quiet window is HH:MM-HH:MM, not {part.strip()!r}") from error
            if start == end:
                raise ValidationFailed(f"an empty quiet window: {part.strip()!r}")
            windows.append((start, end))
        return cls(tuple(windows), tz)

    def active(self, now: datetime) -> bool:
        local = now.astimezone(self.zone).time()
        for start, end in self.windows:
            if start < end and start <= local < end:
                return True
            if start > end and (local >= start or local < end):
                return True
        return False
