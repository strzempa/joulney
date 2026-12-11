"""Shared, already-fetched data passed to the simulation (keeps the engine free of I/O)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache, cached_property
from importlib import resources

from ..models import FuelType, Trip
from ..providers.fuel import FuelPrices
from ..providers.fx import Rates
from ..providers.weather import WeatherGrid
from .physics import Cap, SpeedCap
from .queues import Holidays

# Box and bike carrier makers allow at most this (and recommend driving gently).
ROOF_LOAD_MAX_KMH = 130.0
# Most chargers are nose-in bays: with a trailer you unhitch to charge and hitch up again (or block several bays).
UNHITCH_MIN = 10.0
STOP_OVERHEAD_MIN = 4.0  # parking, plugging in, paying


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
    holidays: Holidays | None = None  # public and school holidays (queues at peak times)

    @cached_property
    def cap(self) -> Cap:
        """Cruise limit for the physics: the driver's, lower with something on the roof, per country with a
        trailer."""
        top, load = self.trip.max_speed_kmh, self.trip.load
        if load is None:
            return top
        if not load.towing:
            return min(top, ROOF_LOAD_MAX_KMH)
        d = towing_limits()
        lim = {cc: (float(v["motorway"]), float(v["rural"])) for cc, v in d["countries"].items()}
        return SpeedCap(top, lim, (float(d["default"]["motorway"]), float(d["default"]["rural"])))

    @property
    def charge_overhead_min(self) -> float:
        """Minutes at a charging stop besides charging: parking, plugging in, paying – and the trailer."""
        load = self.trip.load
        return STOP_OVERHEAD_MIN + (UNHITCH_MIN if load is not None and load.towing else 0.0)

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


@cache
def towing_limits() -> dict:  # type: ignore[type-arg]
    return json.loads(resources.files("joulney.data").joinpath("towing_limits.json").read_text("utf-8"))
