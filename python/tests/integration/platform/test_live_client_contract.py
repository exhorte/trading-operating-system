"""Live-client contract (lot G2-a): the trial of hypotheses H1 and H2 (13 §13), kept as a test so a Nautilus upgrade that breaks them
is seen at once.

H1 — a ``DataClient`` and an ``ExecutionClient`` written in Python run inside a v2 rc9 ``LiveNode`` on Windows, and carry the SDK's
orders to another process over a pipe and back: an entry with its target (an order list), the fill, the position, the exit, the
children cancelled; a refusal by the core reaches the strategy as an ``OrderRejected`` with the core's reason.
H2 — PAPER: Nautilus' sandbox client fills the same strategy against the live quotes the pipe brings.

Each test starts one node and one fake core process (``tests/support/fake_core_pipe.py``); nothing touches a broker.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from tests.integration.platform.test_engine_contract import MAPPING, XAU
from tests.support.live_pipe import run_live
from trading_os.domain.primitives import Side
from trading_os.platform.engine.risk_gate import LocalRiskGate
from trading_os.platform.sdk.strategy import TradingOsStrategy

pytestmark = pytest.mark.skipif(
    __import__("sys").platform != "win32",
    reason="the trial is about the Windows host; the clients are portable but unproven elsewhere",
)


class Probe(TradingOsStrategy):
    """Enters on the 3rd quote with a target, exits on the 9th. The notes are what the contract reads."""

    def __init__(self) -> None:
        super().__init__(mapping=MAPPING, risk_gate=LocalRiskGate(spec=XAU), initial_balance=10_000.0)
        self.n = 0
        self.notes: list[tuple[Any, ...]] = []

    def on_start(self) -> None:
        self.subscribe_quotes(MAPPING.instrument_id)

    def on_quote(self, tick: Any) -> None:
        self.n += 1
        ask = float(tick.ask_price)
        if self.n == 3:
            self.notes.append(("entry", self.enter(Side.BUY, ask - 8.0, ask + 16.0)))
        elif self.n == 9:
            for position_id in self.open_position_ids():
                self.notes.append(("exit", self.exit(position_id, reason="contract")))

    def on_order_rejected(self, event: Any) -> None:
        self.notes.append(("rejected", str(event.reason)))

    def on_position_opened(self, event: Any) -> None:
        self.notes.append(("opened", str(event.position_id)))

    def on_position_closed(self, event: Any) -> None:
        self.notes.append(("closed", str(event.position_id)))

    def kinds(self) -> list[str]:
        return [note[0] for note in self.notes]


def test_h1_an_entry_goes_to_the_core_over_the_pipe_and_its_fill_opens_and_closes_the_position() -> None:
    strategy = Probe()
    run = asyncio.run(run_live(strategy, MAPPING, until=lambda: "closed" in strategy.kinds()))
    assert run.stopped_by_condition, strategy.notes
    assert strategy.faults == []
    entry = strategy.notes[0][1]
    assert entry.allowed and entry.volume_lots > 0
    assert strategy.kinds() == ["entry", "opened", "exit", "closed"]
    sent = [m for m in run.link.trace if m.get("to") == "core" and m["op"] == "submit"]
    # the order list (entry, stop, target) then the closing order, all through the pipe
    assert [m["type"] for m in sent[:3]] == ["MARKET", "STOP_MARKET", "LIMIT"] and sent[3]["reduce_only"]
    assert sent[0]["units"] == pytest.approx(entry.volume_lots * XAU.contract_size)
    statuses = sorted(str(o.status) for o in run.node.cache.orders())
    assert statuses == ["CANCELED", "CANCELED", "FILLED", "FILLED"]


def test_h1_a_refusal_by_the_core_reaches_the_strategy_with_the_core_reason() -> None:
    strategy = Probe()
    run = asyncio.run(
        run_live(strategy, MAPPING, until=lambda: "rejected" in strategy.kinds(), core_args=("--reject-entries",))
    )
    assert run.stopped_by_condition, strategy.notes
    assert strategy.notes[0][1].allowed  # the local decision was a preview: the core's refusal is what counts
    assert ("rejected", "risk:open_risk_too_high") in strategy.notes
    assert "opened" not in strategy.kinds()


def test_h2_paper_the_sandbox_fills_the_same_strategy_on_the_pipe_quotes() -> None:
    strategy = Probe()
    run = asyncio.run(run_live(strategy, MAPPING, paper=True, until=lambda: "closed" in strategy.kinds()))
    assert run.stopped_by_condition, strategy.notes
    assert strategy.faults == []
    assert strategy.kinds() == ["entry", "opened", "exit", "closed"]
    # nothing went to the core but the market data: a paper fill never reaches the account's side
    assert not any(m.get("to") == "core" and m["op"] == "submit" for m in run.link.trace)
