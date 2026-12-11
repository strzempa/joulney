"""A departure time with less headwind: the leg's wind at other departure hours within the forecast.

Only the wind is compared (the same nominal timeline, shifted): a later start is often warmer too, but that is
not a reason the driver can act on as easily, and the wind is what changes most from hour to hour. A shift is
suggested when it saves a clear amount for at least one vehicle; leaving between 22:00 and 05:00, before now or
outside the forecast is never suggested.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ..models import EVProfile, ICEProfile
from ..providers.routing import Route
from .context import Ctx
from .physics import ev_wind_kwh, headwind_kmh, ice_wind_l, segment_hours

SHIFTS_H = (-3, -2, -1, 1, 2, 3, 4)
EARLIEST_H, LATEST_H = 5, 22  # departures worth suggesting, local time
MIN_GAIN_PLN = 8.0
MIN_SHARE = 0.03  # of the vehicle's energy on the leg
NOT_BEFORE = timedelta(minutes=30)


@dataclass
class WindSaving:
    vehicle: str
    saved: float  # kWh or litres
    unit: str  # "kWh" | "l"
    value: float  # trip currency


@dataclass
class WindTime:
    variant: str
    leg: int
    depart: datetime
    better: datetime
    head_kmh: float  # average against the direction of travel at the planned time (negative: tailwind)
    better_head_kmh: float
    items: list[WindSaving] = field(default_factory=list)

    @property
    def shift_h(self) -> float:
        return (self.better - self.depart).total_seconds() / 3600


Vehicle = tuple[EVProfile | ICEProfile, float, float]  # profile, energy used on the leg, price per kWh / l


def leg_wind(ctx: Ctx, v: EVProfile | ICEProfile, route: Route, depart: datetime) -> tuple[float, float, datetime]:
    """(wind energy, mean headwind km/h, end of the drive) along the leg's nominal timeline."""
    t, wind, head = depart, 0.0, 0.0
    for s in route.segments:
        wx = ctx.weather.at(s.lat, s.lon, t)
        wind += ev_wind_kwh(v, s, wx, ctx.cap) if isinstance(v, EVProfile) else ice_wind_l(v, s, wx, ctx.cap)
        head += headwind_kmh(s, wx) * s.length_km
        t += timedelta(hours=segment_hours(s, ctx.cap))
    return wind, head / max(route.distance_km, 1e-6), t


def forecast_span(ctx: Ctx) -> tuple[datetime, datetime] | None:
    hours = [h for h in ctx.weather.hours if h]
    if not hours:
        return None
    return min(h[0] for h in hours), max(h[-1] for h in hours)


def best_departure(ctx: Ctx, variant: str, leg: int, route: Route, depart: datetime, vehicles: list[Vehicle],
                   now: datetime | None = None) -> WindTime | None:
    span = forecast_span(ctx)
    if span is None or not vehicles or not route.segments:
        return None
    base = [leg_wind(ctx, v, route, depart) for v, _, _ in vehicles]
    head0 = base[0][1]
    best: tuple[float, datetime, list[WindSaving], float] | None = None
    for dh in SHIFTS_H:
        t = depart + timedelta(hours=dh)
        if not EARLIEST_H <= t.hour < LATEST_H or (now is not None and t < now + NOT_BEFORE) or t < span[0]:
            continue
        items, total, head, ok = [], 0.0, 0.0, True
        for (v, _used, price), (w0, _, _) in zip(vehicles, base, strict=True):
            w, head, end = leg_wind(ctx, v, route, t)
            if end > span[1]:
                ok = False
                break
            saved = w0 - w
            items.append(WindSaving(v.name, saved, "kWh" if isinstance(v, EVProfile) else "l", saved * price))
            total += saved * price
        if not ok:
            continue
        enough = any(i.value >= ctx.money(MIN_GAIN_PLN, "PLN") and i.saved >= MIN_SHARE * used
                     for i, (_, used, _) in zip(items, vehicles, strict=True))
        if enough and (best is None or total > best[0] + 1e-9
                       or (abs(total - best[0]) < 1e-9 and abs(dh) < abs((best[1] - depart).total_seconds()))):
            best = (total, t, items, head)
    if best is None:
        return None
    return WindTime(variant, leg, depart, best[1], head0, best[3], best[2])
