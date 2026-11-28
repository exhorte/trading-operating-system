"""Quiet windows (lot C5): when heavy research jobs wait, so that real trading is not slowed on the same machine."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from trading_os.runtime.jobs.quiet_window import NEVER_QUIET, DailyQuietWindows
from trading_os.shared.errors import ValidationFailed


def paris(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, 27, hour - 1, minute, tzinfo=UTC)  # Paris is UTC+1 in November


def test_a_window_is_local_time_and_its_end_is_excluded() -> None:
    quiet = DailyQuietWindows.parse("08:00-11:00, 13:00-16:00", "Europe/Paris")
    assert quiet.active(paris(8)) and quiet.active(paris(10, 59)) and quiet.active(paris(15, 30))
    assert not quiet.active(paris(11)) and not quiet.active(paris(12)) and not quiet.active(paris(16))


def test_a_window_may_cross_midnight() -> None:
    quiet = DailyQuietWindows.parse("22:00-02:00", "Europe/Paris")
    assert quiet.active(paris(23)) and quiet.active(datetime(2026, 11, 27, 0, 30, tzinfo=UTC))  # 01:30 in Paris
    assert not quiet.active(paris(12))


def test_no_window_means_never_quiet_and_a_malformed_one_is_refused() -> None:
    assert DailyQuietWindows.parse("", "Europe/Paris") is NEVER_QUIET
    for bad in ("8h-11h", "10:00", "10:00-10:00"):
        with pytest.raises(ValidationFailed):
            DailyQuietWindows.parse(bad, "Europe/Paris")
    with pytest.raises(ValidationFailed, match="unknown time zone"):
        DailyQuietWindows.parse("08:00-11:00", "Mars/Olympus")
