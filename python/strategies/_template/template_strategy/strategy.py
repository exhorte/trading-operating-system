"""Template strategy: a moving-average cross, only to show the SDK. It is not a strategy to run on an account.

What a strategy does, and only that: it reads its data, says where to enter and where to protect itself (``enter``), may close or
tighten its own positions (``exit``, ``move_stop``), and keeps a small JSON state (``on_save`` / ``on_load``). It never chooses a
volume: Trading OS sizes every entry, and may refuse it.
"""

from __future__ import annotations

from typing import Any

from nautilus_trader.model import Bar, BarType

from template_strategy.params import TemplateParams
from trading_os.platform.sdk import Side, TradingOsStrategy


class TemplateStrategy(TradingOsStrategy):
    params_model = TemplateParams

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        assert isinstance(self.params, TemplateParams)
        self.p: TemplateParams = self.params
        self.closes: list[float] = []
        self.bar_type = BarType.from_str(f"{self.mapping.instrument_id}-{self.p.bar_minutes}-MINUTE-MID-INTERNAL")

    def on_start(self) -> None:
        self.subscribe_quotes(self.mapping.instrument_id)
        self.subscribe_bars(self.bar_type)

    def on_bar(self, bar: Bar) -> None:
        self.closes.append(float(bar.close))
        self.closes = self.closes[-(self.p.slow + 1) :]
        if len(self.closes) <= self.p.slow or self.open_position_ids():
            return
        fast, slow = self._mean(self.p.fast, 0), self._mean(self.p.slow, 0)
        prev_fast, prev_slow = self._mean(self.p.fast, 1), self._mean(self.p.slow, 1)
        close, stop = self.closes[-1], self.p.stop_usd
        if prev_fast <= prev_slow and fast > slow:
            self.enter(
                Side.BUY,
                close - stop,
                close + self.p.reward_r * stop,
                risk_fraction=self.p.risk_fraction,
                tag="cross_up",
            )
        elif prev_fast >= prev_slow and fast < slow:
            self.enter(
                Side.SELL,
                close + stop,
                close - self.p.reward_r * stop,
                risk_fraction=self.p.risk_fraction,
                tag="cross_down",
            )

    def _mean(self, length: int, back: int) -> float:
        window = self.closes[len(self.closes) - length - back : len(self.closes) - back]
        return sum(window) / len(window)

    # ----- state: plain JSON, restored identically on restart -----------------------------------------------------------
    def on_save(self) -> dict[str, Any]:
        return {"closes": self.closes}

    def on_load(self, state: dict[str, Any]) -> None:
        self.closes = [float(c) for c in state.get("closes", [])]
