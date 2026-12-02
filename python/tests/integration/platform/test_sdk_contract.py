"""SDK contract (lot C3-b, 15 §2): parameters, manifest, exits, stop moves, risk fraction and saved state, in the engine.

Synthetic quotes only (seeded random walk): these tests are about the SDK, never about a strategy's merit.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip(
    "nautilus_trader", reason="platform extra not installed (Python >= 3.13, pip install -e .[platform])"
)

from nautilus_trader.model import Bar, BarType, OrderType

from tests.integration.platform.test_engine_contract import MAPPING, XAU, synthetic_quotes
from trading_os.domain.primitives import Side
from trading_os.domain.risk.policy import RiskProfile
from trading_os.platform.engine.backtest import QuoteSeries, StrategyFaultError, run_backtest
from trading_os.platform.engine.risk_gate import LocalRiskGate
from trading_os.platform.sdk import (
    ExitPlan,
    InvalidParamsError,
    TradingOsStrategy,
    config_sha256,
    load_entrypoint,
    load_manifest,
)
from trading_os.platform.sdk.strategy import STATE_KEY, StateSchemaMismatchError, StateTooLargeError

TEMPLATE = Path(__file__).resolve().parents[3] / "strategies" / "_template"


@pytest.fixture(scope="module")
def quotes() -> QuoteSeries:
    return synthetic_quotes()


@pytest.fixture(scope="module")
def template_class() -> Any:
    manifest = load_manifest(TEMPLATE)
    cls = load_entrypoint(TEMPLATE, manifest.strategy.entrypoint)
    assert cls.params_model is load_entrypoint(TEMPLATE, manifest.strategy.params)
    return cls


def template(cls: Any, **params: Any) -> Any:
    return cls(mapping=MAPPING, risk_gate=LocalRiskGate(spec=XAU), initial_balance=10_000.0, params=params)


# ----- the template, end to end -----------------------------------------------------------------------------------------
def test_the_template_backtests_with_validated_parameters(template_class: Any, quotes: QuoteSeries) -> None:
    strategy = template(template_class, fast=8, slow=24)
    report = run_backtest(
        mapping=MAPPING, quotes=quotes, strategy=strategy, strategy_config=strategy.params.model_dump(mode="json")
    )
    allowed = [d for d in report.decisions if d.decision.allowed]
    assert allowed, "the template produced no entry: the contract cannot be checked"
    assert len(report.positions) == len(allowed)
    assert {d.tag for d in allowed} <= {"cross_up", "cross_down"}
    assert report.manifest["strategy"]["config"] == {**strategy.params.model_dump(mode="json")}
    assert config_sha256(strategy.params) == config_sha256(template_class.params_model(fast=8, slow=24))


@pytest.mark.parametrize(
    "bad", [{"stop_usd": 0.1}, {"fast": 30, "slow": 20}, {"risk_fraction": 1.5}, {"colour": "red"}]
)
def test_a_parameter_out_of_bounds_is_refused_before_anything_runs(template_class: Any, bad: dict[str, Any]) -> None:
    with pytest.raises(InvalidParamsError):
        template(template_class, **bad)


def test_the_state_is_saved_then_reloaded_identically(template_class: Any, quotes: QuoteSeries) -> None:
    first = template(template_class)
    run_backtest(mapping=MAPPING, quotes=quotes, strategy=first)
    saved = first.on_save()
    assert set(saved) >= {STATE_KEY} and all(isinstance(v, bytes) for v in saved.values())
    assert first.closes, "nothing to save: the state round trip would prove nothing"

    second = template(template_class)
    second.on_load(saved)
    assert second.closes == first.closes
    assert second.on_save() == saved  # byte for byte


def test_a_state_too_large_or_from_another_schema_is_refused(template_class: Any) -> None:
    strategy = template(template_class)
    strategy.closes = [1.0] * 300_000
    with pytest.raises(StateTooLargeError):
        strategy.on_save()
    assert strategy.faults and strategy.faults[-1].callback == "on_save"
    strategy.closes = [1.0]
    saved = strategy.on_save()
    with pytest.raises(StateSchemaMismatchError):
        strategy.on_load({**saved, "tradingos.state_schema": b"2"})


def test_a_strategy_without_a_parameter_model_takes_no_parameters() -> None:
    with pytest.raises(TypeError):
        Scripted(script={}, params={"x": 1})


# ----- exits, stop moves, risk fraction ---------------------------------------------------------------------------------
class Scripted(TradingOsStrategy):
    """Runs ``script[n](self, close)`` on the n-th 5-minute bar. Only exists to drive the SDK at chosen moments."""

    def __init__(self, script: dict[int, Any], gate: LocalRiskGate | None = None, **kwargs: Any) -> None:
        super().__init__(mapping=MAPPING, risk_gate=gate or LocalRiskGate(spec=XAU), initial_balance=10_000.0, **kwargs)
        self.script = script
        self.n = 0
        self.notes: list[Any] = []
        self.bar_type = BarType.from_str("XAUUSD.SIM-5-MINUTE-MID-INTERNAL")

    def on_start(self) -> None:
        self.subscribe_quotes(MAPPING.instrument_id)
        self.subscribe_bars(self.bar_type)

    def on_bar(self, bar: Bar) -> None:
        self.n += 1
        if self.n in self.script:
            self.script[self.n](self, float(bar.close))

    def stop_of(self, position_id: str) -> float | None:
        from nautilus_trader.model import PositionId

        for o in self.cache.orders_for_position(PositionId(position_id)):
            if o.is_open and o.order_type == OrderType.STOP_MARKET:
                return float(o.trigger_price)
        return None


def run(strategy: Scripted, quotes: QuoteSeries) -> Any:
    return run_backtest(mapping=MAPPING, quotes=quotes, strategy=strategy)


def test_move_stop_tightens_never_loosens_and_exit_closes(quotes: QuoteSeries) -> None:
    def open_long(s: Scripted, close: float) -> None:
        s.notes.append(s.enter(Side.BUY, close - 8.0, close + 16.0, tag="probe"))

    def manage(s: Scripted, close: float) -> None:
        (pid,) = s.open_position_ids()
        before = s.stop_of(pid)
        s.notes.append(("looser", s.move_stop(pid, before - 1.0)))
        s.notes.append(("beyond", s.move_stop(pid, close + 50.0)))
        s.notes.append(("tighter", s.move_stop(pid, before + 1.0)))
        s.notes.append(("pid", pid, before))

    def check_and_exit(s: Scripted, close: float) -> None:
        (pid,) = s.open_position_ids()
        s.notes.append(("stop_now", s.stop_of(pid)))
        s.notes.append(("exit", s.exit(pid, reason="test")))
        s.notes.append(("again", s.exit(pid, reason="test")))

    def after(s: Scripted, close: float) -> None:
        s.notes.append(("left", s.open_position_ids()))
        s.notes.append(("closed", s.exit(s.notes[-2][1].position_id, reason="test")))
        s.notes.append(("unknown", s.exit("P-NOPE", reason="test")))

    strategy = Scripted({3: open_long, 4: manage, 5: check_and_exit, 6: after})
    report = run(strategy, quotes)
    notes = {n[0]: n[1:] for n in strategy.notes if isinstance(n, tuple)}
    assert strategy.notes[0].allowed
    assert notes["looser"][0].refusal == "stop_further_from_price" and not notes["looser"][0].done
    assert notes["beyond"][0].refusal == "stop_beyond_market"
    assert notes["tighter"][0].done
    _, before = notes["pid"]
    assert notes["stop_now"][0] == pytest.approx(before + 1.0)
    assert notes["exit"][0].done and notes["exit"][0].reason == "test"
    assert notes["again"][0].refusal == "exit_pending"
    assert notes["left"][0] == []
    assert notes["closed"][0].refusal == "position_closed"
    assert notes["unknown"][0].refusal == "unknown_position"
    assert len(report.positions) == 1 and report.positions[0].is_closed
    assert len(strategy.management) == 7


def test_a_risk_fraction_reduces_the_risk_and_never_raises_it(quotes: QuoteSeries) -> None:
    def entries(fraction: float) -> Any:
        s = Scripted({3: lambda s, c: s.notes.append(s.enter(Side.BUY, c - 8.0, c + 16.0, risk_fraction=fraction))})
        run(s, quotes)
        return s.notes[0]

    full, half = entries(1.0), entries(0.5)
    assert full.allowed and half.allowed
    assert half.risk_percent == pytest.approx(full.risk_percent / 2)
    assert half.binding == "strategy_risk_fraction"
    assert half.volume_lots <= full.volume_lots / 2 + 0.01
    with pytest.raises(StrategyFaultError):
        entries(1.5)


def test_a_stop_on_the_wrong_side_is_refused_not_sent(quotes: QuoteSeries) -> None:
    s = Scripted(
        {
            3: lambda s, c: s.notes.append(s.enter(Side.BUY, c + 5.0, c + 16.0)),
            4: lambda s, c: s.notes.append(s.enter(Side.SELL, c + 5.0, c + 16.0)),
        }
    )
    report = run(s, quotes)
    assert [d.refusal for d in s.notes] == ["invalid:stop_loss_side", "invalid:take_profit_side"]
    assert report.orders == 0


def test_a_time_exit_closes_the_position_and_the_stop_is_placed_at_the_fill(quotes: QuoteSeries) -> None:
    def open_timed(s: Scripted, close: float) -> None:
        s.notes.append(s.enter(Side.SELL, close + 30.0, exit_plan=ExitPlan(max_duration=timedelta(minutes=12))))

    def look(s: Scripted, close: float) -> None:
        ids = s.open_position_ids()
        s.notes.append(("stop", s.stop_of(ids[0]) if ids else None))

    s = Scripted({3: open_timed, 4: look})
    report = run(s, quotes)
    assert s.notes[0].allowed
    assert s.notes[1][1] is not None, "the stop was not placed on the position after the fill"
    exits = [m for m in s.management if m.action == "exit"]
    assert [m.reason for m in exits] == ["max_duration"] and exits[0].done
    assert len(report.positions) == 1 and report.positions[0].is_closed
    assert report.orders == 3  # entry, its stop, the time exit — and the stop was cancelled, not filled


def test_an_entry_needs_an_exit(quotes: QuoteSeries) -> None:
    s = Scripted({3: lambda s, c: s.enter(Side.BUY, c - 8.0)})
    with pytest.raises(StrategyFaultError):
        run(s, quotes)
    with pytest.raises(ValueError):
        ExitPlan()


def test_the_gate_sees_open_positions_with_their_stops_and_counts_their_risk(quotes: QuoteSeries) -> None:
    """Lot C7: the snapshot carries the open positions and their stops, so the core's open-risk checks run in a backtest too."""

    def open_long(s: Scripted, close: float) -> None:
        s.notes.append(s.enter(Side.BUY, close - 8.0, close + 16.0))

    def look(s: Scripted, close: float) -> None:
        snap = s.snapshot()
        s.notes.append(("positions", snap.positions))
        # a second entry whose risk, added to the first's, passes the account's open-risk ceiling is refused by the core's check
        s.notes.append(("second", s.enter(Side.BUY, close - 8.0, close + 16.0)))

    tight = LocalRiskGate(spec=XAU, profile=RiskProfile(configured=True, max_open_risk_percent=1.6))
    strategy = Scripted({3: open_long, 4: look}, gate=tight)
    run(strategy, quotes)
    first = strategy.notes[0]
    notes = {n[0]: n[1:] for n in strategy.notes if isinstance(n, tuple)}
    (position,) = notes["positions"][0]
    assert first.allowed and position.volume == pytest.approx(first.volume_lots)
    assert position.stop_loss > 0 and position.side is Side.BUY
    second = notes["second"][0]
    assert not second.allowed and "open_risk_too_high" in second.reasons
