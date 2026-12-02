"""The simulated ``TradingContext`` (lot C7): the core's own decision input, built from what a backtest or a simulation knows.

Pure: no engine import. The account snapshot (balance, equity, the day's and week's starting equity, open positions with their stops,
today's trades, the loss streak, the recent realised results) becomes the same ``RiskInputs`` / ``HealthFlags`` / ``TradingContext`` the
core builds in ``services/risk.py``, so ``domain/risk/decision.decide`` runs unchanged on both sides (ADR 0007, 0046).

What a simulation does not replay is said here rather than hidden, and listed in ``NOT_MODELLED`` (the parity test P1 compares the two
sides outside that list):

- the economic calendar — known and empty (no news restriction);
- the broker connection, the terminal, the execution agent and the market feed — healthy;
- the account's « Disable Trading » switch, the kill switch, lockouts and the autonomy state — off / none / permitting;
- the provider's rules (ADR 0036) — not asked;
- the trading windows — open, unless the configuration gives the account's windows;
- N8 (ADR 0031) — no cap, unless the configuration gives a policy (then it reads the recent realised results of the snapshot).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trading_os.domain.market.models import SymbolSpec
from trading_os.domain.market.sessions import TradingWindow, in_trading_window, window_name_at
from trading_os.domain.risk.decision import HealthFlags, TradingContext
from trading_os.domain.risk.dynamic_risk import AppliedCap
from trading_os.domain.risk.evaluate import RiskInputs
from trading_os.domain.risk.exposure import currency_exposure, max_correlated_exposure, open_risk
from trading_os.domain.risk.n8 import N8Policy, evaluate_n8
from trading_os.domain.risk.policy import RiskProfile

if TYPE_CHECKING:
    from trading_os.platform.engine.risk_gate import AccountSnapshot

NOT_MODELLED: tuple[str, ...] = (
    "economic_calendar",
    "broker_connection",
    "mt5_health",
    "execution_agent",
    "account_trading_switch",
    "kill_switch_and_lockouts",
    "autonomy",
    "provider_rules",
    "allowed_symbols",
)


@dataclass(frozen=True)
class SimulatedAccountRules:
    """What of the account's own configuration the simulation replays. Every field left empty is one more item of ``NOT_MODELLED``."""

    # The account's trading windows; ``None`` = not modelled (the strategy's own time filter decides), an empty tuple = never open.
    trading_windows: tuple[TradingWindow, ...] | None = None
    spread_cap: float | None = None  # the user's spread ceiling for the symbol, price units
    n8: N8Policy | None = None  # None = N8 not modelled (no cap)


def build_context(
    snapshot: AccountSnapshot,
    *,
    account_id: str,
    profile: RiskProfile,
    spec: SymbolSpec,
    spread: float | None,
    rules: SimulatedAccountRules | None = None,
    extra_caps: Sequence[AppliedCap] = (),
) -> TradingContext:
    """The ``TradingContext`` the core would build for this account state, with the simulation's known limits (module docstring)."""
    rules = rules or SimulatedAccountRules()
    positions = tuple(snapshot.positions)
    specs = {spec.name: spec}
    report = open_risk(positions, specs, snapshot.balance)
    correlated, key = max_correlated_exposure(
        currency_exposure(positions, specs, report.per_position, snapshot.balance)
    )
    n8_cap: AppliedCap | None = None
    if rules.n8 is not None:
        n8 = evaluate_n8(
            rules.n8,
            pnl_oldest_first=snapshot.recent_realized_pnl,
            history_known=True,
            equity=snapshot.equity,
            starting_capital=snapshot.initial_balance,
        )
        if n8.state == "restricted" and n8.cap_percent is not None:
            n8_cap = AppliedCap(code="n8_flatlining", limit_percent=n8.cap_percent, detail=n8.detail)
    windows = rules.trading_windows
    inputs = RiskInputs(
        account_id=account_id,
        now=snapshot.now,
        profile=profile,
        initial_balance=snapshot.initial_balance,
        reference_fixed=True,
        day_start_equity=snapshot.day_start_equity,
        week_start_equity=snapshot.week_start_equity,
        equity=snapshot.equity,
        balance=snapshot.balance,
        open_risk_percent=report.percent,
        unprotected_positions=tuple(report.unprotected),
        unmeasured_positions=tuple(report.unknown_spec),
        correlated_exposure_percent=correlated,
        correlated_key=key,
        open_positions=snapshot.open_positions,
        trades_today=snapshot.trades_today,
        consecutive_losses=snapshot.consecutive_losses,
        spread=spread,
        spread_cap=rules.spread_cap,
        agent_connected=True,  # not replayed: the simulated venue is always connected
        in_trading_window=True if windows is None else in_trading_window(snapshot.now, list(windows)),
        window_label=None if windows is None else window_name_at(snapshot.now, list(windows)),
        calendar=(),  # not replayed: known and empty
        n8_cap=n8_cap,
        extra_caps=tuple(extra_caps),
    )
    return TradingContext(risk=inputs, health=HealthFlags(), positions=positions, specs=specs)


__all__ = ["NOT_MODELLED", "SimulatedAccountRules", "build_context"]
