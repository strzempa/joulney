""""Will I make it?" – the recommended plan driven again in worse conditions than forecast.

The plan is not changed: the same charging stops and the same charge-to levels, but colder air, a headwind
(more consumption), slower charging and a short queue at every stop. The result says whether the battery
still lasts, how low it gets and where, and what to do if it does not.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime

from ..models import EVProfile
from ..providers.routing import Route
from ..providers.weather import WeatherSample
from .context import Ctx
from .legs import LegResult, _ChargeTimes, _profile_ev
from .stay import StayResult

COLDER_C = 5.0
MORE_CONSUMPTION = 1.10  # headwind, wet road
CHARGE_SPEED = 0.75  # a slower or shared charger
QUEUE_MIN = 10.0  # waiting at every stop
TIGHT_PCT = 5.0  # below this (but above 0) the plan is "tight"
FIX_MARGIN_PCT = 5.0


class _Colder:
    """The forecast, a few degrees colder."""

    def __init__(self, base: object, delta: float) -> None:
        self.base, self.delta = base, delta

    def at(self, lat: float, lon: float, when: datetime) -> WeatherSample:
        s = self.base.at(lat, lon, when)  # type: ignore[attr-defined]
        return replace(s, temp_c=s.temp_c - self.delta)

    def min_temp(self, lat: float, lon: float, start: datetime, end: datetime) -> float:
        return self.base.min_temp(lat, lon, start, end) - self.delta  # type: ignore[attr-defined]


@dataclass
class StressLeg:
    start_pct: float
    arrival_pct: float  # in the worse scenario
    planned_arrival_pct: float
    lowest_pct: float
    lowest_before: str | None  # the stop it is lowest before (None = the destination of the leg)
    fix_at: str | None  # where to charge more: the stop before the low point (None = at the start)
    fix_from_pct: float  # what the plan charges to there
    fix_to_pct: float | None  # charge there to this level to keep FIX_MARGIN_PCT (over 100 = an extra stop)
    extra_min: float  # slower charging + queues


@dataclass
class StressResult:
    colder_c: float
    more_consumption: float
    charge_speed: float
    queue_min: float
    legs: list[StressLeg]
    stops_without_backup: int

    @property
    def lowest(self) -> StressLeg:
        return min(self.legs, key=lambda x: x.lowest_pct)

    @property
    def status(self) -> str:
        low = self.lowest.lowest_pct
        return "fails" if low < 0 else "tight" if low < TIGHT_PCT else "ok"

    @property
    def extra_min(self) -> float:
        return sum(x.extra_min for x in self.legs)


def stress_test(ctx: Ctx, ev: EVProfile, routes: list[Route], legs: list[LegResult],
                stays: list[StayResult | None]) -> StressResult:
    worse = replace(ctx, weather=_Colder(ctx.weather, COLDER_C))
    hungry = replace(ev, consumption={k: v * MORE_CONSUMPTION for k, v in ev.consumption.items()})
    times = _ChargeTimes(ev)
    out: list[StressLeg] = []
    deficit = 0.0  # kWh short at the end of the previous leg, carried over when nothing charged overnight
    for i, (route, leg) in enumerate(zip(routes, legs, strict=True)):
        prev_stay = stays[i - 1] if i > 0 and i - 1 < len(stays) else None
        if prev_stay is not None and prev_stay.best.charger is not None:
            deficit = 0.0  # charged overnight to a target – a bit longer at the plug covers it
        prof, _, _ = _profile_ev(worse, hungry, route, leg.depart, leg.parked_temp_c)
        start = ev.kwh(leg.start_level_pct) - deficit
        soc, pos = start, prof.km[0]
        lowest, lowest_before, fix_at, prev_name, prev_out = ev.pct(start), None, None, None, start
        fix_from, fix_to = ev.pct(start), 0.0
        extra = 0.0
        for s in leg.stops:
            if s.kind != "charge":
                continue
            soc_in = soc - (prof.E(s.route_km) - prof.E(pos))
            if ev.pct(soc_in) < lowest:
                lowest, lowest_before, fix_at = ev.pct(soc_in), s.name, prev_name
                fix_from, fix_to = ev.pct(prev_out), ev.pct(prev_out) - ev.pct(soc_in) + FIX_MARGIN_PCT
            out_kwh = max(soc_in, ev.kwh(s.level_out_pct))
            power = s.power_kw or 50.0
            normal = times.minutes(power, 1.0, s.level_in_pct, s.level_out_pct)
            slow = times.minutes(power * CHARGE_SPEED, 1.0, max(0.0, ev.pct(soc_in)), ev.pct(out_kwh))
            extra += max(0.0, slow - normal) + QUEUE_MIN
            soc, pos, prev_name, prev_out = out_kwh, s.route_km, s.name, out_kwh
        end = soc - (prof.E(prof.km[-1]) - prof.E(pos))
        if ev.pct(end) < lowest:
            lowest, lowest_before, fix_at = ev.pct(end), None, prev_name
            fix_from, fix_to = ev.pct(prev_out), ev.pct(prev_out) - ev.pct(end) + FIX_MARGIN_PCT
        deficit = max(0.0, ev.kwh(leg.end_level_pct) - end)
        out.append(StressLeg(ev.pct(start), ev.pct(end), leg.end_level_pct, lowest, lowest_before, fix_at,
                             fix_from, fix_to if lowest < FIX_MARGIN_PCT else None, extra))
    without = sum(1 for leg in legs for s in leg.stops if s.kind == "charge" and s.backup_checked and not s.backup)
    return StressResult(COLDER_C, MORE_CONSUMPTION, CHARGE_SPEED, QUEUE_MIN, out, without)
