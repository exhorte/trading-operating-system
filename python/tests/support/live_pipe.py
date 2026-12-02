"""Minimal Python live clients for NautilusTrader v2 rc9, talking to a core over a pipe (lot G2-a, hypotheses H1 and H2 of 13 §13).

Not production code: the trial that proves a ``DataClient`` and an ``ExecutionClient`` written in Python run inside a ``LiveNode`` on
Windows and carry the SDK's orders to a separate process and back. Lot G2 writes the real ones under ``platform/engine/live/``, on G1's
protocol. What the trial taught (rc9): the strategy callback is ``on_quote``; ``SubmitOrderList.order_list.client_order_ids()`` is a
method and the orders come from the client cache; a sandbox (paper) client is added with ``add_simulated_exec_client`` and needs an
explicit fee model; the factories may be instances (one pipe per node).
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from nautilus_trader.adapters.sandbox import SandboxExecutionClientConfig, SandboxExecutionClientFactory
from nautilus_trader.common import Environment
from nautilus_trader.execution import FixedFeeModel
from nautilus_trader.live import DataClientConfig, ExecutionClientConfig, LiveNode
from nautilus_trader.live.clients import DataClient, DataClientFactory, ExecutionClient, ExecutionClientFactory
from nautilus_trader.model import (
    AccountBalance,
    AccountId,
    AccountType,
    Currency,
    LiquiditySide,
    Money,
    OmsType,
    OrderSide,
    OrderType,
    PositionId,
    Quantity,
    QuoteTick,
    TradeId,
    TraderId,
    VenueOrderId,
)

from trading_os.platform.engine.instruments import InstrumentMapping

FAKE_CORE = Path(__file__).with_name("fake_core_pipe.py")


@dataclass
class CoreLink:
    """The one pipe to the core, shared by the node's data and execution clients (G1's bridge will own it)."""

    core_args: tuple[str, ...] = ()
    process: asyncio.subprocess.Process | None = None
    data: PipeData | None = None
    exec: PipeExec | None = None
    trace: list[dict[str, Any]] = field(default_factory=list)
    account: asyncio.Event = field(default_factory=asyncio.Event)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def start(self) -> None:
        async with self._lock:
            if self.process is None:
                self.process = await asyncio.create_subprocess_exec(
                    sys.executable, "-I", str(FAKE_CORE), *self.core_args,
                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                )  # fmt: skip
                asyncio.get_running_loop().create_task(self._read())

    async def send(self, message: dict[str, Any]) -> None:
        assert self.process is not None and self.process.stdin is not None
        self.trace.append({"to": "core", **message})
        self.process.stdin.write((json.dumps(message) + "\n").encode())
        await self.process.stdin.drain()

    async def _read(self) -> None:
        assert self.process is not None and self.process.stdout is not None
        while line := await self.process.stdout.readline():
            message = json.loads(line)
            if message["op"] == "quote":
                if self.data is not None:
                    self.data.on_core_quote(message)
                continue
            self.trace.append({"from": "core", **message})
            if self.exec is not None:
                self.exec.on_core(message)
            elif message["op"] == "account":
                self.account.set()

    async def stop(self) -> None:
        if self.process is not None and self.process.returncode is None:
            await self.send({"op": "bye"})
            await asyncio.wait_for(self.process.wait(), 5)


class PipeData(DataClient):
    def __init__(self, link: CoreLink, mapping: InstrumentMapping, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.link, self.mapping = link, mapping

    async def _connect(self) -> None:
        await self.link.start()
        self.link.data = self
        self._handle_instrument(self.mapping.to_nautilus())

    async def _disconnect(self) -> None:
        await self.link.stop()

    async def _subscribe_quotes(self, command: Any) -> None:
        await self.link.send({"op": "quotes", "count": 16})

    async def _unsubscribe_quotes(self, command: Any) -> None:
        return None

    def on_core_quote(self, message: dict[str, Any]) -> None:
        ts = self.clock.timestamp_ns()
        self._handle_data(
            QuoteTick(
                self.mapping.instrument_id, self.mapping.price(message["bid"]), self.mapping.price(message["ask"]),
                Quantity(1, 0), Quantity(1, 0), ts, ts,
            )
        )  # fmt: skip


class PipeExec(ExecutionClient):
    def __init__(self, link: CoreLink, mapping: InstrumentMapping, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.link, self.mapping = link, mapping
        self.orders: dict[str, Any] = {}
        self.currency = Currency.from_str(mapping.spec.currency_profit)

    async def _connect(self) -> None:
        await self.link.start()
        self.link.exec = self
        await self.link.send({"op": "hello"})
        await asyncio.wait_for(self.link.account.wait(), 5)

    async def _disconnect(self) -> None:
        return None

    async def _send_order(self, order: Any, position_id: Any) -> None:
        self.orders[str(order.client_order_id)] = order
        self.generate_order_submitted(order)
        await self.link.send(
            {
                "op": "submit", "id": str(order.client_order_id), "side": "BUY" if order.side == OrderSide.BUY else "SELL",
                "type": "MARKET" if order.order_type == OrderType.MARKET else str(order.order_type),
                "units": float(order.quantity), "reduce_only": bool(order.is_reduce_only),
                "position_id": str(position_id) if position_id is not None else None,
            }
        )  # fmt: skip

    async def _submit_order(self, command: Any) -> None:
        await self._send_order(command.order, command.position_id)

    async def _submit_order_list(self, command: Any) -> None:
        for client_order_id in command.order_list.client_order_ids():
            await self._send_order(self.cache.order(client_order_id), command.position_id)

    async def _cancel_order(self, command: Any) -> None:
        await self.link.send({"op": "cancel", "id": str(command.client_order_id)})

    async def _generate_mass_status(self, lookback_mins: int | None = None) -> Any:
        return None  # reconciliation is lot G2's: the trial starts flat

    def on_core(self, message: dict[str, Any]) -> None:
        now = self.clock.timestamp_ns()
        op = message["op"]
        if op == "account":
            total = Money(message["balance"], self.currency)
            self.generate_account_state([AccountBalance(total, Money(0, self.currency), total)], [], True, now)
            self.link.account.set()
            return
        order = self.orders[message["id"]]
        if op == "accepted":
            self.generate_order_accepted(order, VenueOrderId(message["venue_id"]), now)
        elif op == "rejected":
            self.generate_order_rejected(order, message["reason"], now, False)
        elif op == "canceled":
            self.generate_order_canceled(order, None, now)
        elif op == "filled":
            self.generate_order_filled(
                order, VenueOrderId(message["venue_id"]), PositionId(message["position_id"]), TradeId(message["trade_id"]),
                Quantity(message["units"], self.mapping.size_precision), self.mapping.price(message["price"]), self.currency,
                Money(0, self.currency), LiquiditySide.TAKER, now,
            )  # fmt: skip


class PipeDataFactory(DataClientFactory):
    def __init__(self, link: CoreLink, mapping: InstrumentMapping) -> None:
        self.link, self.mapping = link, mapping

    def create(self, *, name: str, config: Any, cache: Any, clock: Any) -> PipeData:  # type: ignore[override]
        return PipeData(
            self.link, self.mapping, name=name, config=config, cache=cache, clock=clock,
            venue=self.mapping.instrument_id.venue,
        )  # fmt: skip


class PipeExecFactory(ExecutionClientFactory):
    def __init__(self, link: CoreLink, mapping: InstrumentMapping) -> None:
        self.link, self.mapping = link, mapping

    def create(self, *, name: str, config: Any, cache: Any, clock: Any, trader_id: Any) -> PipeExec:  # type: ignore[override]
        return PipeExec(
            self.link, self.mapping, name=name, config=config, cache=cache, clock=clock, trader_id=trader_id,
            venue=self.mapping.instrument_id.venue, account_id=AccountId(f"{self.mapping.venue}-001"),
            account_type=AccountType.MARGIN, oms_type=OmsType.HEDGING,
            base_currency=Currency.from_str(self.mapping.spec.currency_profit),
        )  # fmt: skip


@dataclass
class LiveRun:
    node: LiveNode
    link: CoreLink
    stopped_by_condition: bool


async def run_live(
    strategy: Any,
    mapping: InstrumentMapping,
    *,
    until: Callable[[], bool],
    paper: bool = False,
    core_args: tuple[str, ...] = (),
    timeout: float = 10.0,
) -> LiveRun:
    """Run one ``LiveNode`` with the pipe clients (or, ``paper``, the pipe's data and Nautilus' sandbox) until ``until()`` or timeout."""
    link = CoreLink(core_args=core_args)
    builder = (
        LiveNode.builder("g2a", TraderId("TRADINGOS-001"), Environment.LIVE)
        .with_delay_post_stop_secs(0)
        .add_data_client("PIPE", PipeDataFactory(link, mapping), DataClientConfig())
    )
    if paper:
        currency = Currency.from_str(mapping.spec.currency_profit)
        sandbox = SandboxExecutionClientConfig(
            venue=mapping.instrument_id.venue, starting_balances=[Money(10_000, currency)], base_currency=currency,
            oms_type=OmsType.HEDGING, account_type=AccountType.MARGIN, fee_model=FixedFeeModel(Money(0, currency)),
        )  # fmt: skip
        builder = builder.add_simulated_exec_client("SANDBOX", SandboxExecutionClientFactory(), sandbox)
    else:
        builder = builder.add_exec_client("PIPE", PipeExecFactory(link, mapping), ExecutionClientConfig())
    node = builder.build()
    node.add_strategy(strategy)
    handle = node.handle()
    met = False

    async def watch() -> None:
        nonlocal met
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            if until():
                met = True
                break
            await asyncio.sleep(0.05)
        handle.stop()

    watcher = asyncio.create_task(watch())
    await node.run_async()
    await watcher
    return LiveRun(node=node, link=link, stopped_by_condition=met)
