"""Speed advice for an EV leg: how fast is still worth it at the day's temperature.

Air drag grows with the square of speed and cold makes it worse (denser air, heating, cold cells), so above
some speed every extra km/h costs a lot of energy – and in winter often one more charging stop. The leg is
simulated again with lower cruise limits; a lower limit is suggested only when the saved money outweighs
the extra time (valued like everywhere else in the planner) by a clear margin.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime

from ..models import Charger, EVProfile
from ..providers.routing import Route
from .context import Ctx
from .legs import LegResult, simulate_ev_leg, time_value_per_min

SPEED_CANDIDATES = (90.0, 100.0, 110.0, 120.0, 130.0)
MIN_GAIN = 5.0  # trip currency – smaller differences are noise, keep the driver's own limit
# Time behind the wheel is worth more to most drivers than waiting at a charger: at the planner's usual value
# of time almost any trip would come out "drive 100 km/h".
DRIVE_TIME_VALUE_PLN_H = 60.0


@dataclass
class SpeedOption:
    cap_kmh: float
    consumption_per_100: float
    drive_min: float
    stop_min: float
    stops: int
    cost: float  # charging en route + the energy difference at the end, valued at the home price
    feasible: bool

    @property
    def total_min(self) -> float:
        return self.drive_min + self.stop_min


@dataclass
class SpeedAdvice:
    avg_temp_c: float
    baseline: SpeedOption  # the trip's own speed limit
    best: SpeedOption
    options: list[SpeedOption] = field(default_factory=list)
    cheapest: SpeedOption | None = None  # lowest cost, whatever the time
    value_per_min: float = 0.0  # what a minute longer behind the wheel was worth in the choice of `best`

    @property
    def economy_saving(self) -> float:
        return self.baseline.cost - self.cheapest.cost if self.cheapest else 0.0

    @property
    def economy_extra_min(self) -> float:
        return self.cheapest.total_min - self.baseline.total_min if self.cheapest else 0.0

    @property
    def suggest(self) -> bool:
        return self.best.cap_kmh < self.baseline.cap_kmh

    @property
    def saving(self) -> float:
        return self.baseline.cost - self.best.cost

    @property
    def extra_min(self) -> float:
        return self.best.total_min - self.baseline.total_min


def speed_advice(
    ctx: Ctx,
    ev: EVProfile,
    route: Route,
    depart: datetime,
    leg: LegResult,
    chargers: list[Charger],
    arrival_target_pct: float,
    energy_value_per_kwh: float,
) -> SpeedAdvice | None:
    """Compare the planned leg with the same leg driven at lower cruise limits (same start and arrival target)."""
    if not isinstance(ctx.cap, float | int):
        return None  # with a trailer the legal limits already keep the speed low
    top = ctx.cap
    caps = [c for c in SPEED_CANDIDATES if c < top - 1]
    if not caps or not leg.feasible:
        return None
    vot = max(time_value_per_min(ctx), ctx.money(DRIVE_TIME_VALUE_PLN_H, "PLN") / 60)

    def option(cap: float, result: LegResult) -> SpeedOption:
        # less energy left at the end has to be bought later (at home or on the next leg)
        missing_kwh = (leg.end_level_pct - result.end_level_pct) / 100 * ev.battery_kwh
        return SpeedOption(cap, result.consumption_per_100, result.drive_min, result.stop_min, len(result.stops),
                           result.stop_cost + missing_kwh * energy_value_per_kwh, result.feasible)

    baseline = option(top, leg)
    options = [baseline]
    for cap in caps:
        slow = Ctx(replace(ctx.trip, max_speed_kmh=cap), ctx.weather, ctx.rates, ctx.fuel)
        result = simulate_ev_leg(slow, ev, route, depart, leg.start_level_pct, chargers, arrival_target_pct,
                                 leg.direction, leg.parked_temp_c)
        options.append(option(cap, result))
    options.sort(key=lambda o: o.cap_kmh)

    def key(o: SpeedOption) -> float:
        return o.cost + o.total_min * vot

    best = min((o for o in options if o.feasible), key=key, default=baseline)
    if key(baseline) - key(best) < MIN_GAIN:
        best = baseline
    cheapest = min((o for o in options if o.feasible), key=lambda o: (round(o.cost, 2), -o.cap_kmh), default=None)
    return SpeedAdvice(leg.avg_temp_c, baseline, best, options, cheapest, vot)
