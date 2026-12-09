"""Simulate one driving leg for an EV (with charging stops) or an ICE car (with refuelling)."""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

from ..models import Charger, EVProfile, ICEProfile
from ..providers.routing import Route
from .charging import simulate_charge
from .context import Ctx
from .physics import battery_temp_estimate, ev_segment_kwh, ice_segment_l, segment_hours

STOP_OVERHEAD_MIN = 4.0  # parking, plugging in, paying
DETOUR_SPEED_KMH = 40.0
LAST_STOP_MARGIN = 1.03


@dataclass
class Stop:
    kind: Literal["charge", "refuel"]
    name: str
    route_km: float
    arrive: datetime
    depart: datetime
    level_in_pct: float
    level_out_pct: float
    amount: float  # kWh drawn from grid / litres
    cost: float  # trip currency, incl. session fee
    unit_price: float  # trip currency per kWh / l at arrival
    operator: str | None = None
    power_kw: float | None = None
    lat: float | None = None
    lon: float | None = None
    country: str | None = None
    price_confidence: str = ""
    last_before_destination: bool = False
    battery_temp_c: float | None = None
    preconditioned: bool = False

    @property
    def minutes(self) -> float:
        return (self.depart - self.arrive).total_seconds() / 60


@dataclass
class LegResult:
    vehicle: str
    variant: str
    direction: Literal["outbound", "return"]
    depart: datetime
    arrive: datetime
    distance_km: float
    drive_min: float
    stop_min: float
    energy_used: float  # kWh (battery) or litres
    start_level_pct: float
    end_level_pct: float
    min_level_pct: float
    stops: list[Stop] = field(default_factory=list)
    feasible: bool = True
    warnings: list[str] = field(default_factory=list)
    avg_temp_c: float = 0.0
    min_temp_c: float = 0.0
    consumption_per_100: float = 0.0

    @property
    def stop_cost(self) -> float:
        return sum(s.cost for s in self.stops)

    @property
    def total_min(self) -> float:
        return self.drive_min + self.stop_min


class _Profile:
    """Cumulative energy & driving-time lookups along the route (nominal timeline)."""

    def __init__(self, km: list[float], energy: list[float], hours: list[float]) -> None:
        self.km, self.energy, self.hours = km, energy, hours

    def _interp(self, arr: list[float], x: float) -> float:
        if x <= self.km[0]:
            return arr[0]
        if x >= self.km[-1]:
            return arr[-1]
        i = bisect.bisect_right(self.km, x) - 1
        a, b = self.km[i], self.km[i + 1]
        f = 0.0 if b == a else (x - a) / (b - a)
        return arr[i] + f * (arr[i + 1] - arr[i])

    def E(self, x: float) -> float:  # noqa: N802
        return self._interp(self.energy, x)

    def H(self, x: float) -> float:  # noqa: N802
        return self._interp(self.hours, x)


def _profile_ev(ctx: Ctx, ev: EVProfile, route: Route, depart: datetime) -> tuple[_Profile, list[float]]:
    t = depart
    km, en, hr, temps = [route.segments[0].km0 if route.segments else 0.0], [0.0], [0.0], []
    for s in route.segments:
        wx = ctx.weather.at(s.lat, s.lon, t)
        temps.append(wx.temp_c)
        h = segment_hours(s, ctx.trip.max_speed_kmh)
        km.append(s.km1)
        en.append(en[-1] + ev_segment_kwh(ev, s, wx, ctx.trip.max_speed_kmh))
        hr.append(hr[-1] + h)
        t += timedelta(hours=h)
    return _Profile(km, en, hr), temps


def simulate_ev_leg(
    ctx: Ctx,
    ev: EVProfile,
    route: Route,
    depart: datetime,
    start_soc_pct: float,
    chargers: list[Charger],
    arrival_target_pct: float,
    direction: Literal["outbound", "return"] = "outbound",
) -> LegResult:
    prof, temps = _profile_ev(ctx, ev, route, depart)
    end_km = prof.km[-1]
    cap = ev.battery_kwh
    reserve = ev.kwh(ev.min_soc_pct)
    target_end = ev.kwh(arrival_target_pct)
    dc_cap = ev.kwh(ev.dc_max_pct)
    soc = ev.kwh(start_soc_pct)
    pos = prof.km[0]
    extra_h = 0.0
    stops: list[Stop] = []
    warnings: list[str] = []
    feasible = True
    min_soc = soc
    dc = sorted((c for c in chargers if c.kind == "DC" and c.route_km is not None), key=lambda c: c.route_km)

    for _ in range(60):
        need_end = prof.E(end_km) - prof.E(pos)
        if soc - need_end >= target_end - 1e-6:
            break
        cands = [c for c in dc if c.route_km > pos + 0.5 and soc - (prof.E(c.route_km) - prof.E(pos)) >= reserve]
        if not cands:
            if soc - need_end >= reserve:
                warnings.append("arrival_below_target")
            else:
                feasible = False
                warnings.append("unreachable")
            break
        far = max(c.route_km for c in cands)
        pool = [c for c in cands if c.route_km >= far - 25]
        c = max(pool, key=lambda x: (min(x.power_kw, 150), -x.detour_km, x.route_km))
        soc_in = soc - (prof.E(c.route_km) - prof.E(pos))
        min_soc = min(min_soc, soc_in)
        arrive = depart + timedelta(hours=prof.H(c.route_km) + extra_h)
        need_after = (prof.E(end_km) - prof.E(c.route_km) + target_end) * LAST_STOP_MARGIN
        last = need_after <= dc_cap
        if last:
            to_kwh = need_after
        else:
            to_kwh = dc_cap
            onward = [d for d in dc if d.route_km > c.route_km + 0.5
                      and dc_cap - (prof.E(d.route_km) - prof.E(c.route_km)) >= reserve]
            if not onward:
                to_kwh = min(cap, need_after)
                last = True
                if need_after > cap:
                    warnings.append("full_charge_insufficient")
        to_kwh = min(cap, max(to_kwh, soc_in + ev.kwh(5)))
        wx = ctx.weather.at(c.lat or 0.0, c.lon or 0.0, arrive)
        precond = ev.preconditioning
        btemp = battery_temp_estimate(wx.temp_c, prof.H(c.route_km), precond)
        detour_min = 2 * c.detour_km / DETOUR_SPEED_KMH * 60
        plug = arrive + timedelta(minutes=detour_min / 2 + STOP_OVERHEAD_MIN)
        sess = simulate_charge(ev, c, plug, ev.pct(soc_in), ev.pct(to_kwh), btemp, wx.temp_c)
        leave = sess.done + timedelta(minutes=detour_min / 2)
        cost = ctx.money(sess.energy_cost + c.session_fee, c.currency)
        stops.append(
            Stop(
                kind="charge",
                name=c.name,
                route_km=c.route_km,
                arrive=arrive,
                depart=leave,
                level_in_pct=ev.pct(soc_in),
                level_out_pct=ev.pct(to_kwh),
                amount=sess.kwh_grid,
                cost=cost,
                unit_price=ctx.money(c.tariff.price_at(plug), c.currency),
                operator=c.operator,
                power_kw=c.power_kw,
                lat=c.lat,
                lon=c.lon,
                price_confidence=c.price_confidence,
                last_before_destination=last,
                battery_temp_c=btemp,
                preconditioned=precond,
            )
        )
        extra_h += (leave - arrive).total_seconds() / 3600
        soc, pos = to_kwh, c.route_km

    end_soc = soc - (prof.E(end_km) - prof.E(pos))
    min_soc = min(min_soc, end_soc)
    if end_soc < 0:
        feasible = False
    drive_h = prof.H(end_km)
    used = prof.E(end_km)
    return LegResult(
        vehicle=ev.name,
        variant=route.variant,
        direction=direction,
        depart=depart,
        arrive=depart + timedelta(hours=drive_h + extra_h),
        distance_km=route.distance_km,
        drive_min=drive_h * 60,
        stop_min=extra_h * 60,
        energy_used=used,
        start_level_pct=start_soc_pct,
        end_level_pct=ev.pct(end_soc),
        min_level_pct=ev.pct(min_soc),
        stops=stops,
        feasible=feasible,
        warnings=warnings,
        avg_temp_c=sum(temps) / len(temps) if temps else 0.0,
        min_temp_c=min(temps) if temps else 0.0,
        consumption_per_100=100 * used / max(route.distance_km, 1e-6),
    )


def simulate_ice_leg(
    ctx: Ctx,
    ice: ICEProfile,
    route: Route,
    depart: datetime,
    start_fuel_pct: float,
    direction: Literal["outbound", "return"] = "outbound",
) -> LegResult:
    tank = ice.tank_l
    fuel = tank * start_fuel_pct / 100
    reserve = tank * ice.reserve_pct / 100
    t = depart
    drive_h = stop_h = used = 0.0
    stops: list[Stop] = []
    temps: list[float] = []
    min_fuel = fuel
    for s in route.segments:
        wx = ctx.weather.at(s.lat, s.lon, t)
        temps.append(wx.temp_c)
        litres = ice_segment_l(ice, s, wx, ctx.trip.max_speed_kmh)
        if fuel - litres < reserve:
            price, exact = ctx.fuel_price(s.country, ice.fuel)
            amount = tank - fuel
            arrive = t
            leave = t + timedelta(minutes=ice.refuel_minutes)
            stops.append(
                Stop(
                    kind="refuel",
                    name=f"{s.country or ''} {'/'.join(s.names[:1])}".strip() or "fuel station",
                    route_km=s.km0,
                    arrive=arrive,
                    depart=leave,
                    level_in_pct=100 * fuel / tank,
                    level_out_pct=100.0,
                    amount=amount,
                    cost=amount * price,
                    unit_price=price,
                    lat=s.lat,
                    lon=s.lon,
                    country=s.country,
                    price_confidence="national average" if exact else "estimate",
                )
            )
            min_fuel = min(min_fuel, fuel)
            fuel = tank
            stop_h += ice.refuel_minutes / 60
            t = leave
        h = segment_hours(s, ctx.trip.max_speed_kmh)
        fuel -= litres
        used += litres
        drive_h += h
        t += timedelta(hours=h)
        min_fuel = min(min_fuel, fuel)
    return LegResult(
        vehicle=ice.name,
        variant=route.variant,
        direction=direction,
        depart=depart,
        arrive=t,
        distance_km=route.distance_km,
        drive_min=drive_h * 60,
        stop_min=stop_h * 60,
        energy_used=used,
        start_level_pct=start_fuel_pct,
        end_level_pct=100 * fuel / tank,
        min_level_pct=100 * min_fuel / tank,
        stops=stops,
        avg_temp_c=sum(temps) / len(temps) if temps else 0.0,
        min_temp_c=min(temps) if temps else 0.0,
        consumption_per_100=100 * used / max(route.distance_km, 1e-6),
    )
