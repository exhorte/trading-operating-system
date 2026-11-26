"""One conversion point between a broker symbol specification and a NautilusTrader instrument (ADR 0050 §3).

MT5 speaks lots; Nautilus speaks units of the base asset. For Exness XAUUSDm a lot is 100 oz and the step is 0.01 lot, so one Nautilus
unit is 1 oz. Everything that converts between the two goes through ``InstrumentMapping`` — nowhere else multiplies by a contract size.
The specification is read, never assumed: a mapping refuses a step that is not a whole number of units' increments.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from nautilus_trader.model import AssetClass, Cfd, Currency, InstrumentId, Price, Quantity, Symbol, Venue

from trading_os.domain.market.models import SymbolSpec


def _decimals(value: Decimal) -> int:
    exponent = value.normalize().as_tuple().exponent
    return max(0, -exponent) if isinstance(exponent, int) else 0


@dataclass(frozen=True)
class InstrumentMapping:
    spec: SymbolSpec
    symbol: str  # platform-side symbol, without the broker suffix (e.g. "XAUUSD" for "XAUUSDm")
    venue: str = "SIM"
    # 1:100 by default for simulation; in live the broker's real margin is read, never assumed.
    margin_init: Decimal = Decimal("0.01")
    margin_maint: Decimal = Decimal("0.005")

    @property
    def unit_step(self) -> Decimal:
        """Base-asset units in one volume step (0.01 lot × 100 oz = 1 oz)."""
        return Decimal(str(self.spec.contract_size)) * Decimal(str(self.spec.volume_step))

    @property
    def size_precision(self) -> int:
        return _decimals(self.unit_step)

    @property
    def instrument_id(self) -> InstrumentId:
        return InstrumentId(Symbol(self.symbol), Venue(self.venue))

    def lots_to_units(self, lots: float) -> Decimal:
        units = Decimal(str(lots)) * Decimal(str(self.spec.contract_size))
        steps = units / self.unit_step
        if steps != steps.to_integral_value():
            raise ValueError(f"{lots} lots is not a whole number of volume steps of {self.spec.name}")
        return units.quantize(Decimal(1).scaleb(-self.size_precision))

    def units_to_lots(self, units: Decimal | float) -> float:
        return float(Decimal(str(units)) / Decimal(str(self.spec.contract_size)))

    def quantity(self, lots: float) -> Quantity:
        return Quantity(float(self.lots_to_units(lots)), self.size_precision)

    def price(self, value: float) -> Price:
        return Price(round(value, self.spec.digits), self.spec.digits)

    def to_nautilus(self, asset_class: AssetClass = AssetClass.COMMODITY) -> Cfd:
        quote = Currency.from_str(self.spec.currency_profit)
        tick = Decimal(str(self.spec.tick_size))
        if _decimals(tick) > self.spec.digits:
            raise ValueError(
                f"{self.spec.name}: tick size {tick} has more decimals than the price ({self.spec.digits})"
            )
        return Cfd(
            instrument_id=self.instrument_id,
            raw_symbol=Symbol(self.spec.name),
            asset_class=asset_class,
            quote_currency=quote,
            price_precision=self.spec.digits,
            size_precision=self.size_precision,
            price_increment=Price(float(tick), self.spec.digits),
            size_increment=Quantity(float(self.unit_step), self.size_precision),
            lot_size=Quantity(float(self.spec.contract_size), self.size_precision),
            max_quantity=self.quantity(self.spec.volume_max),
            min_quantity=self.quantity(self.spec.volume_min),
            margin_init=self.margin_init,
            margin_maint=self.margin_maint,
            ts_event=0,
            ts_init=0,
        )
