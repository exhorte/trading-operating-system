"""``TradingOsStrategy``: a NautilusTrader strategy that cannot choose its own size (ADR 0046, 0050 ; contract 15 §2).

A strategy says where to enter and where to protect itself; Trading OS says how much.

* ``enter(side, stop_loss, take_profit | exit_plan, risk_fraction=…, tag=…)`` asks the risk gate (Trading OS risk engine + money
  management) with the account view, then submits the order with the volume the gate chose. No method takes a volume.
* ``exit(position_id, reason=…)`` closes one of the strategy's own positions; ``move_stop(position_id, new_stop)`` moves its stop, never
  further from the price. Both return a ``ManagementResult`` (done, or refused with a stable code) and are kept in ``management``.
* Parameters: a strategy class declares ``params_model`` (a ``StrategyParams``); the constructor validates ``params`` against it and a
  value outside its bounds is refused (``InvalidParamsError``).
* State: a strategy may define ``on_save() -> dict`` (JSON, ≤ 1 MiB) and ``on_load(state: dict)``; the base class turns them into the
  engine's ``dict[str, bytes]`` and back, with the state schema version of the manifest.
* Every decision (allowed or refused) is kept in ``decisions``; every exception raised in a callback is kept in ``faults`` and re-raised.

The account view is injectable (``account_view``): by default the engine's simulated venue (``EngineAccountView``); in live, the view the
core pushes (lot G2).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar, Literal

from nautilus_trader.model import ClientOrderId, OrderSide, OrderType, PositionId
from nautilus_trader.trading import Strategy, StrategyConfig

from trading_os.domain.primitives import Side
from trading_os.platform.engine.instruments import InstrumentMapping
from trading_os.platform.engine.manifest import canonical_json
from trading_os.platform.engine.risk_gate import AccountSnapshot, EntryDecision, EntryRequest, RiskGate
from trading_os.platform.sdk.account import AccountView, EngineAccountView
from trading_os.platform.sdk.manifest import StrategyManifest
from trading_os.platform.sdk.params import StrategyParams, validate_params

STATE_KEY = "tradingos.state"
STATE_SCHEMA_KEY = "tradingos.state_schema"
STATE_LIMIT_BYTES = 1024 * 1024


@dataclass(frozen=True)
class ExitPlan:
    """How a position leaves, besides its stop: a target, a maximum holding time, or both. At least one is given."""

    take_profit: float | None = None
    max_duration: timedelta | None = None

    def __post_init__(self) -> None:
        if self.take_profit is None and self.max_duration is None:
            raise ValueError("an exit plan needs a take_profit, a max_duration, or both")
        if self.max_duration is not None and self.max_duration <= timedelta(0):
            raise ValueError("max_duration must be positive")


@dataclass(frozen=True)
class RecordedDecision:
    at: datetime
    side: Side
    entry_price: float
    stop_loss: float
    take_profit: float | None
    decision: EntryDecision
    risk_fraction: float = 1.0
    tag: str | None = None
    max_duration: timedelta | None = None


@dataclass(frozen=True)
class ManagementResult:
    """What became of an ``exit`` or a ``move_stop``. ``refusal`` is a stable code when ``done`` is false."""

    at: datetime
    action: Literal["exit", "move_stop"]
    position_id: str
    done: bool
    refusal: str | None = None
    reason: str | None = None  # exit: the strategy's reason
    new_stop: float | None = None  # move_stop: the requested stop


@dataclass(frozen=True)
class StrategyFault:
    callback: str
    error: str


class StateTooLargeError(ValueError):
    code = "state_too_large"


class StateSchemaMismatchError(ValueError):
    code = "state_schema_mismatch"


def encode_state(state: Mapping[str, Any], schema_version: int = 1) -> dict[str, bytes]:
    """A strategy's JSON state as the engine stores it. Not JSON-serialisable or over 1 MiB: refused, never truncated."""
    if not isinstance(state, Mapping):
        raise TypeError(f"on_save must return a dict, got {type(state).__name__}")
    payload = canonical_json(dict(state)).encode("utf-8")
    if len(payload) > STATE_LIMIT_BYTES:
        raise StateTooLargeError(f"strategy state is {len(payload)} bytes, the limit is {STATE_LIMIT_BYTES}")
    return {STATE_KEY: payload, STATE_SCHEMA_KEY: str(schema_version).encode("ascii")}


def decode_state(raw: Mapping[str, bytes], schema_version: int = 1) -> dict[str, Any]:
    if STATE_KEY not in raw:
        return {}
    saved = int(raw.get(STATE_SCHEMA_KEY, b"1").decode("ascii"))
    if saved != schema_version:
        raise StateSchemaMismatchError(f"state saved with schema {saved}, the strategy expects {schema_version}")
    state = json.loads(raw[STATE_KEY].decode("utf-8"))
    if not isinstance(state, dict):
        raise TypeError("saved state is not a JSON object")
    return state


CALLBACKS = (
    "on_start",
    "on_stop",
    "on_bar",
    "on_quote",
    "on_trade",
    "on_data",
    "on_order_event",
    "on_order_filled",
    "on_order_rejected",
    "on_order_denied",
    "on_position_opened",
    "on_position_changed",
    "on_position_closed",
    "on_event",
    "on_save",
    "on_load",
)

# Callbacks where the base class keeps its own books before the strategy's code runs, whether or not the strategy overrides them.
_BOOKKEEPING = {"on_order_filled": "_tos_order_filled", "on_position_closed": "_tos_position_closed"}


def _recording(name: str, method: Any) -> Any:
    def wrapper(self: TradingOsStrategy, *args: Any, **kwargs: Any) -> Any:
        try:
            if name in _BOOKKEEPING:
                getattr(self, _BOOKKEEPING[name])(*args, **kwargs)
            return method(self, *args, **kwargs)
        except Exception as exc:
            # NautilusTrader v2 logs a callback exception and carries on: a strategy could silently stop trading and the run would
            # still look complete. The fault is recorded, then re-raised for the engine to log as it does.
            self.faults.append(StrategyFault(name, f"{type(exc).__name__}: {exc}"))
            raise

    wrapper.__name__ = name
    wrapper.__qualname__ = getattr(method, "__qualname__", name)
    wrapper.__doc__ = method.__doc__
    wrapper.__tradingos_wrapped__ = True  # type: ignore[attr-defined]
    return wrapper


def _json_save(user: Callable[[Any], Any]) -> Callable[[Any], dict[str, bytes]]:
    def on_save(self: TradingOsStrategy) -> dict[str, bytes]:
        return encode_state(user(self), self.state_schema_version)

    return on_save


def _json_load(user: Callable[[Any, dict[str, Any]], None]) -> Callable[[Any, Mapping[str, bytes]], None]:
    def on_load(self: TradingOsStrategy, state: Mapping[str, bytes]) -> None:
        user(self, decode_state(state, self.state_schema_version))

    return on_load


@dataclass
class _Entry:
    side: Side
    stop_loss: float
    tag: str | None
    stop_order_id: str | None = None  # known at submission for a bracket, at the fill for a stop-only entry
    stop_pending: bool = False


class TradingOsStrategy(Strategy):  # Nautilus is untyped at the boundary (pyproject mypy override: Any)
    params_model: ClassVar[type[StrategyParams] | None] = None
    manifest: ClassVar[StrategyManifest | None] = None

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if "on_save" in cls.__dict__ and not getattr(cls.__dict__["on_save"], "__tradingos_wrapped__", False):
            cls.on_save = _json_save(cls.__dict__["on_save"])  # type: ignore[method-assign,assignment]
        if "on_load" in cls.__dict__ and not getattr(cls.__dict__["on_load"], "__tradingos_wrapped__", False):
            cls.on_load = _json_load(cls.__dict__["on_load"])  # type: ignore[method-assign,assignment]
        for name in CALLBACKS:
            if name in cls.__dict__ and not getattr(cls.__dict__[name], "__tradingos_wrapped__", False):
                setattr(cls, name, _recording(name, cls.__dict__[name]))

    def __new__(cls, *args: Any, **kwargs: Any) -> TradingOsStrategy:
        # The engine's base type (PyO3) only accepts its own ``config`` in ``__new__``: the SDK's keyword arguments are for __init__.
        return super().__new__(cls)

    def __init__(
        self,
        *,
        mapping: InstrumentMapping,
        risk_gate: RiskGate,
        initial_balance: float,
        params: Mapping[str, Any] | StrategyParams | None = None,
        account_view: AccountView | None = None,
        nautilus_config: Any | None = None,
    ) -> None:
        super().__init__(nautilus_config if nautilus_config is not None else StrategyConfig())
        model = type(self).params_model
        if model is None:
            if params is not None:
                raise TypeError(f"{type(self).__name__} declares no params_model: it takes no parameters")
            self.params: StrategyParams | None = None
        else:
            self.params = validate_params(model, params if params is not None else {})
        self.mapping = mapping
        self.risk_gate = risk_gate
        self.initial_balance = initial_balance
        self._account_view = account_view
        self.decisions: list[RecordedDecision] = []
        self.management: list[ManagementResult] = []
        self.faults: list[StrategyFault] = []
        self._entries: dict[str, _Entry] = {}
        self._closed_seen: set[str] = set()
        self._exiting: set[str] = set()

    @property
    def state_schema_version(self) -> int:
        manifest = type(self).manifest
        return manifest.state.schema_version if manifest is not None else 1

    # ----- account view -------------------------------------------------------------------------------------------------
    @property
    def account(self) -> AccountView:
        if self._account_view is None:
            # the portfolio and the cache exist only once the engine registered the strategy: built on first use
            self._account_view = EngineAccountView(
                mapping=self.mapping, initial_balance=self.initial_balance, portfolio=self.portfolio, cache=self.cache
            )
        return self._account_view

    def _now(self) -> datetime:
        return datetime.fromtimestamp(self.clock.timestamp_ns() / 1e9, tz=UTC)

    def snapshot(self) -> AccountSnapshot:
        return self.account.snapshot(self._now())

    # ----- the only way in ----------------------------------------------------------------------------------------------
    def enter(
        self,
        side: Side,
        stop_loss: float,
        take_profit: float | None = None,
        *,
        exit_plan: ExitPlan | None = None,
        risk_fraction: float = 1.0,
        tag: str | None = None,
    ) -> EntryDecision:
        if exit_plan is None:
            if take_profit is None:
                raise ValueError("an entry needs a take_profit or an exit_plan")
            exit_plan = ExitPlan(take_profit=take_profit)
        elif take_profit is not None:
            raise ValueError("give a take_profit or an exit_plan, not both")
        if not 0.0 < risk_fraction <= 1.0:
            raise ValueError(f"risk_fraction must be in ]0, 1], got {risk_fraction}")
        target = exit_plan.take_profit

        def record(entry_price: float, decision: EntryDecision) -> EntryDecision:
            self.decisions.append(
                RecordedDecision(
                    self._now(),
                    side,
                    entry_price,
                    stop_loss,
                    target,
                    decision,
                    risk_fraction,
                    tag,
                    exit_plan.max_duration,
                )
            )
            return decision

        quote = self.cache.quote(self.mapping.instrument_id)
        if quote is None:
            return record(float("nan"), EntryDecision.refuse("no_quote"))
        bid, ask = float(quote.bid_price), float(quote.ask_price)
        entry = ask if side is Side.BUY else bid
        buy = side is Side.BUY
        if (buy and stop_loss >= entry) or (not buy and stop_loss <= entry):
            return record(entry, EntryDecision.refuse("invalid:stop_loss_side"))
        if target is not None and ((buy and target <= entry) or (not buy and target >= entry)):
            return record(entry, EntryDecision.refuse("invalid:take_profit_side"))
        request = EntryRequest(
            side=side, entry_price=entry, stop_loss=stop_loss, spread=round(ask - bid, 10), risk_fraction=risk_fraction,
            take_profit=target or 0.0,
        )  # fmt: skip
        decision = record(entry, self.risk_gate.decide(self.snapshot(), request))
        if not decision.allowed:
            return decision

        order_side = OrderSide.BUY if buy else OrderSide.SELL
        quantity = self.mapping.quantity(decision.volume_lots)
        tags = [f"tag:{tag}"] if tag else None
        if target is not None:
            bracket = self.order_factory.bracket(
                instrument_id=self.mapping.instrument_id,
                order_side=order_side,
                quantity=quantity,
                sl_trigger_price=self.mapping.price(stop_loss),
                tp_price=self.mapping.price(target),
                entry_tags=tags,
            )
            entry_order = bracket[0]
            stop_order = next(o for o in bracket[1:] if o.order_type == OrderType.STOP_MARKET)
            self._entries[str(entry_order.client_order_id)] = _Entry(
                side, stop_loss, tag, stop_order_id=str(stop_order.client_order_id)
            )
            self.submit_order_list(bracket)
        else:
            # Stop-only entry (time exit): the stop is placed on the position as soon as the entry fills (``_tos_order_filled``).
            entry_order = self.order_factory.market(
                instrument_id=self.mapping.instrument_id, order_side=order_side, quantity=quantity, tags=tags
            )
            self._entries[str(entry_order.client_order_id)] = _Entry(side, stop_loss, tag, stop_pending=True)
            self.submit_order(entry_order)
        self.account.entry_submitted(self._now())
        if exit_plan.max_duration is not None:
            entry_id = str(entry_order.client_order_id)
            self.clock.set_time_alert(
                f"tradingos.max_duration:{entry_id}",
                self.clock.utc_now() + exit_plan.max_duration,
                lambda _event, entry_id=entry_id: self._max_duration_reached(entry_id),
            )
        return decision

    # ----- managing an open position ------------------------------------------------------------------------------------
    def _own_open_position(self, position_id: str) -> tuple[Any, str | None]:
        position = self.cache.position(PositionId(position_id))
        if position is None:
            return None, "unknown_position"
        if position.strategy_id != self.strategy_id:
            return None, "not_own_position"
        if position.is_closed:
            return None, "position_closed"
        return position, None

    def exit(self, position_id: str, *, reason: str) -> ManagementResult:
        """Close one of this strategy's open positions (in live, the core sends the close)."""
        if not reason or not reason.strip():
            raise ValueError("an exit needs a reason")
        position, refusal = self._own_open_position(position_id)
        if position is not None and position_id in self._exiting:
            position, refusal = None, "exit_pending"  # a close is already on its way: never two
        if position is not None:
            self._exiting.add(position_id)
            self.close_position(position, tags=[f"exit:{reason}"])
        result = ManagementResult(self._now(), "exit", position_id, position is not None, refusal, reason=reason)
        self.management.append(result)
        return result

    def move_stop(self, position_id: str, new_stop: float) -> ManagementResult:
        """Move the stop of one of this strategy's positions — towards the price, never further from it (rule of the core)."""

        def result(done: bool, refusal: str | None = None) -> ManagementResult:
            outcome = ManagementResult(self._now(), "move_stop", position_id, done, refusal, new_stop=new_stop)
            self.management.append(outcome)
            return outcome

        position, refusal = self._own_open_position(position_id)
        if position is None:
            return result(False, refusal)
        stops = [
            o
            for o in self.cache.orders_for_position(position.id)
            if o.is_open and o.order_type == OrderType.STOP_MARKET
        ]
        if not stops:
            return result(False, "no_stop_order")
        stop = stops[0]
        current = float(stop.trigger_price)
        long = str(position.side) == "LONG"
        if (long and new_stop < current) or (not long and new_stop > current):
            return result(False, "stop_further_from_price")
        quote = self.cache.quote(self.mapping.instrument_id)
        if quote is None:
            return result(False, "no_quote")
        if (long and new_stop >= float(quote.bid_price)) or (not long and new_stop <= float(quote.ask_price)):
            return result(False, "stop_beyond_market")
        if new_stop == current:
            return result(True)
        self.modify_order(stop.client_order_id, trigger_price=self.mapping.price(new_stop))
        return result(True)

    def open_position_ids(self) -> list[str]:
        """This strategy's open positions on its instrument, oldest first."""
        positions = self.cache.positions_open(instrument_id=self.mapping.instrument_id, strategy_id=self.strategy_id)
        return [str(p.id) for p in sorted(positions, key=lambda p: p.ts_opened)]

    def _max_duration_reached(self, entry_id: str) -> None:
        try:
            position_id = self.cache.position_id(ClientOrderId(entry_id))
            if position_id is None:  # the entry never filled
                return
            position = self.cache.position(position_id)
            if position is not None and position.is_open:
                self.exit(str(position_id), reason="max_duration")
        except Exception as exc:
            self.faults.append(StrategyFault("max_duration", f"{type(exc).__name__}: {exc}"))
            raise

    # ----- bookkeeping the simulated venue does not do for Trading OS rules ---------------------------------------------
    def _tos_order_filled(self, event: Any) -> None:
        entry = self._entries.get(str(event.client_order_id))
        if entry is None or not entry.stop_pending:
            return
        entry.stop_pending = False
        position_id = (
            event.position_id if event.position_id is not None else self.cache.position_id(event.client_order_id)
        )
        stop = self.order_factory.stop_market(
            instrument_id=self.mapping.instrument_id,
            order_side=OrderSide.SELL if entry.side is Side.BUY else OrderSide.BUY,
            quantity=event.last_qty,
            trigger_price=self.mapping.price(entry.stop_loss),
            reduce_only=True,
        )
        entry.stop_order_id = str(stop.client_order_id)
        self.submit_order(stop, position_id=position_id)

    def _tos_position_closed(self, event: Any) -> None:
        key = str(event.position_id)
        if key in self._closed_seen:  # a strategy calling super().on_position_closed() must not be counted twice
            return
        self._closed_seen.add(key)
        realized = getattr(event, "realized_pnl", None)
        self.account.position_closed(float(realized.as_double()) if realized is not None else 0.0)
        # what was left of the position's protection goes with it (a stop-only entry has no OCO partner to cancel it)
        for order in self.cache.orders_for_position(event.position_id):
            if order.is_open and not order.is_pending_cancel:
                self.cancel_order(order.client_order_id)

    def on_order_filled(self, event: Any) -> None:
        pass

    def on_position_closed(self, event: Any) -> None:
        pass


# The base class's own callbacks keep the books too (a strategy that overrides neither still has them).
TradingOsStrategy.on_order_filled = _recording("on_order_filled", TradingOsStrategy.on_order_filled)  # type: ignore[method-assign]
TradingOsStrategy.on_position_closed = _recording("on_position_closed", TradingOsStrategy.on_position_closed)  # type: ignore[method-assign]
