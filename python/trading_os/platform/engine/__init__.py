"""The single boundary between Trading OS and NautilusTrader v2 (ADR 0050).

The engine version is pinned exactly: NautilusTrader's API still changes between v2 release candidates. ``assert_pinned_engine`` fails
loudly when the installed version is not the pinned one, so a silent upgrade cannot change backtest results unnoticed.
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

PINNED_NAUTILUS_VERSION = "2.0.0rc9"


class EngineVersionError(RuntimeError):
    """The installed engine is missing or is not the pinned version."""


def installed_engine_version() -> str | None:
    try:
        return version("nautilus_trader")
    except PackageNotFoundError:
        return None


def assert_pinned_engine() -> str:
    found = installed_engine_version()
    if found is None:
        raise EngineVersionError(
            "nautilus_trader is not installed: install the platform extra (pip install -e .[platform], Python >= 3.13)"
        )
    if found != PINNED_NAUTILUS_VERSION:
        raise EngineVersionError(
            f"nautilus_trader {found} is installed, the platform is pinned to {PINNED_NAUTILUS_VERSION}: "
            "an engine upgrade is its own lot (ADR 0050 §2)"
        )
    return found
