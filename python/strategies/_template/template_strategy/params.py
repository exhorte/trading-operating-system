"""Parameters of the template: types and bounds are the contract (15 §2.3). A value outside them is refused, never clamped."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field, model_validator

from trading_os.platform.sdk import StrategyParams


class TemplateParams(StrategyParams):
    bar_minutes: Annotated[
        int, Field(ge=1, le=60, description="Bar length in minutes (mid-price bars built by the engine)")
    ] = 5
    fast: Annotated[int, Field(ge=2, le=50, description="Fast moving average, in bars")] = 10
    slow: Annotated[int, Field(ge=5, le=200, description="Slow moving average, in bars")] = 30
    stop_usd: Annotated[float, Field(ge=0.5, le=50.0, description="Stop distance from the entry, in price units")] = 6.0
    reward_r: Annotated[float, Field(ge=0.5, le=5.0, description="Target distance as a multiple of the stop")] = 2.0
    risk_fraction: Annotated[
        float, Field(gt=0.0, le=1.0, description="Share of the risk Trading OS allows that is used")
    ] = 1.0

    @model_validator(mode="after")
    def _fast_below_slow(self) -> TemplateParams:
        if self.fast >= self.slow:
            raise ValueError("fast must be shorter than slow")
        return self
