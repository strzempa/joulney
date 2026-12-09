"""Shared, already-fetched data passed to the simulation (keeps the engine free of I/O)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from ..models import FuelType, Trip
from ..providers.fuel import FuelPrices
from ..providers.fx import Rates
from ..providers.weather import WeatherGrid


@dataclass
class Ctx:
    trip: Trip
    weather: WeatherGrid
    rates: Rates
    fuel: FuelPrices | None = None
    warnings: list[str] = field(default_factory=list)
    # Objective knobs for alternative charging plans (None = the planner's defaults).
    time_value_per_min: float | None = None
    stop_hassle_min: float | None = None

    @property
    def currency(self) -> str:
        return self.trip.currency

    def money(self, amount: float, currency: str) -> float:
        return self.rates.convert(amount, currency, self.trip.currency)

    def fuel_price(self, country: str | None, fuel: FuelType) -> tuple[float, bool]:
        """Price per litre in trip currency, and whether it is an exact national figure."""
        if self.fuel is None:
            return self.money(1.75, "EUR"), False
        eur, exact = self.fuel.price_eur(country, fuel)
        return self.money(eur, "EUR"), exact


PriceFn = Callable[[float, float, str | None], tuple[float, bool]]
