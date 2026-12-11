"""Simulate one driving leg for an EV (with charging stops) or an ICE car (with refuelling)."""

from __future__ import annotations

import bisect
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal

from ..geo import haversine_km
from ..models import Charger, EnergyTariff, EVProfile, ICEProfile
from ..providers.routing import Route, Segment
from .breaks import Break
from .charging import simulate_charge
from .context import Ctx
from .physics import (
    DC_EFFICIENCY,
    battery_temp_estimate,
    cold_start_kwh,
    curve_kw,
    dc_temp_factor,
    ev_load_kwh,
    ev_segment_kwh,
    ev_wind_kwh,
    headwind_kmh,
    ice_load_l,
    ice_segment_l,
    ice_wind_l,
    segment_hours,
)
from .queues import (
    MOTORWAY_DETOUR_KM,
    PEAK_TIME_VALUE,
    QUIET_MAX_KM,
    QUIETER_BY_MIN,
    SHOW_MIN,
    QueueRisk,
    Quieter,
    peak,
    queue_minutes,
)
from .refuel import PriceNote
from .stations import WINDOW_KM, StationChoice, best, choices
from .tou import TariffNote, stop_note

DETOUR_SPEED_KMH = 40.0
LAST_STOP_MARGIN = 1.03
# Planning-only weights (they steer the choice of stops, they are not added to the reported time):
STOP_HASSLE_MIN = 6.0  # every extra stop is a nuisance beyond its minutes – avoids 3-km hops
SLOW_CHARGER_PENALTY_MIN = 25.0  # a stop below Trip.min_charger_kw – used only when it clearly pays off
OFF_NETWORK_PENALTY_MIN = 45.0  # with EVProfile.charging_networks: other networks only to bridge the gaps
MIN_CHARGE_PCT = 5.0
# Plan B: if the chosen charger is down, another site (not just another stall) within this many route km,
# reachable from the level the car arrives with, keeping at least PLAN_B_MIN_PCT.
PLAN_B_MAX_KM = 60.0
PLAN_B_MIN_PCT = 3.0
PLAN_B_SAME_SITE_KM = 0.5
DEFAULT_TIME_VALUE_PLN_H = 30.0
PLAN_MARGIN_L = 1.0  # on top of a planned partial fill: the plan was timed without the stops


@dataclass
class Backup:
    """Where to go if the planned charger does not work."""

    name: str
    route_km: float
    level_pct: float  # arriving there instead (from the level at the planned stop)
    power_kw: float
    unit_price: float  # trip currency per kWh
    operator: str | None = None
    lat: float | None = None
    lon: float | None = None
    behind: bool = False  # back along the route
    power_assumed: bool = False
    distance_km: float = 0.0  # straight line from the planned charger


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
    power_assumed: bool = False
    lat: float | None = None
    lon: float | None = None
    country: str | None = None
    price_confidence: str = ""
    last_before_destination: bool = False
    battery_temp_c: float | None = None
    preconditioned: bool = False
    rest_min: float = 0.0  # added to the stop so it makes a full break (see breaks.py)
    member_unit_price: float | None = None  # with the network's membership (e.g. Tesla for other brands)
    paid_with: str | None = None  # the subscription / card the price is for (the driver's, or one advised)
    backup: Backup | None = None  # charging stops: the nearest working alternative, if any is reachable
    backup_checked: bool = False
    price_note: PriceNote | None = None  # bought more or less here because of prices further on
    queue: QueueRisk | None = None  # charging stops at peak times: the expected wait and a quieter site
    tariff_note: TariffNote | None = None  # time-of-day prices: cheaper hours used, or starting soon
    station: StationChoice | None = None  # refuelling where station prices are published: the station
    alternatives: list[tuple[StationChoice, float]] = field(default_factory=list)  # others nearby, cost difference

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
    parked_temp_c: float | None = None  # where the car stood before the leg (garage) – None: outside
    warmup_kwh: float = 0.0  # warming a cold-soaked cabin and pack at the start
    breaks: list[Break] = field(default_factory=list)  # driver breaks on the way, besides the stops
    break_min: float = 0.0  # breaks + stops stretched to a full break
    wind_energy: float = 0.0  # kWh or litres the wind adds (negative: saves) – included in energy_used
    load_energy: float = 0.0  # kWh or litres the roof box, bikes or trailer add – included in energy_used
    headwind_kmh: float = 0.0  # average wind against the direction of travel at 10 m (negative: tailwind)
    phev: Any = None  # plug-in hybrids: battery use on this leg (engine.phev.PhevLeg)

    @property
    def stop_cost(self) -> float:
        return sum(s.cost for s in self.stops)

    @property
    def total_min(self) -> float:
        return self.drive_min + self.stop_min + self.break_min


class _Profile:
    """Cumulative energy & driving-time lookups along the route (nominal timeline)."""

    def __init__(self, km: list[float], energy: list[float], hours: list[float], wind: float = 0.0,
                 head_kmh: float = 0.0, load: float = 0.0) -> None:
        self.km, self.energy, self.hours = km, energy, hours
        self.wind, self.head_kmh, self.load = wind, head_kmh, load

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


def _profile_ev(ctx: Ctx, ev: EVProfile, route: Route, depart: datetime,
                parked_c: float | None = None) -> tuple[_Profile, list[float], float]:
    t = depart
    km, en, hr, temps = [route.segments[0].km0 if route.segments else 0.0], [0.0], [0.0], []
    warmup = 0.0
    if route.segments:
        s0 = route.segments[0]
        air = ctx.weather.at(s0.lat, s0.lon, depart).temp_c
        warmup = cold_start_kwh(ev, air if parked_c is None else max(air, parked_c))
    wind = head = load = 0.0
    for s in route.segments:
        wx = ctx.weather.at(s.lat, s.lon, t)
        temps.append(wx.temp_c)
        h = segment_hours(s, ctx.cap)
        km.append(s.km1)
        en.append(en[-1] + ev_segment_kwh(ev, s, wx, ctx.cap) + (warmup if len(en) == 1 else 0.0))
        wind += ev_wind_kwh(ev, s, wx, ctx.cap)
        load += ev_load_kwh(ev, s, wx, ctx.cap)
        head += headwind_kmh(s, wx) * s.length_km
        hr.append(hr[-1] + h)
        t += timedelta(hours=h)
    return _Profile(km, en, hr, wind, head / max(route.distance_km, 1e-6), load), temps, warmup


def segment_at(route: Route, km: float) -> Segment | None:
    for s in route.segments:
        if s.km0 <= km <= s.km1:
            return s
    return route.segments[-1] if route.segments else None


def country_at(route: Route, km: float) -> str | None:
    for s in route.segments:
        if s.km0 <= km <= s.km1:
            return s.country
    return route.segments[-1].country if route.segments else None


DEARER_BY = 0.03  # a country counts as dearer when it typically costs this much more


def country_prices(countries: list[str | None], prices: list[float]) -> dict[str, float]:
    """The typical (median) price per country."""
    by: dict[str, list[float]] = {}
    for cc, x in zip(countries, prices, strict=False):
        if cc:
            by.setdefault(cc, []).append(x)
    return {cc: sorted(xs)[len(xs) // 2] for cc, xs in by.items()}


def time_value_per_min(ctx: Ctx) -> float:
    """What a minute is worth in trip currency (trading stop time against charging price)."""
    if ctx.time_value_per_min is not None:
        return ctx.time_value_per_min
    per_h = ctx.trip.time_value_per_hour
    if per_h is None:
        per_h = ctx.money(DEFAULT_TIME_VALUE_PLN_H, "PLN")
    return per_h / 60


class _ChargeTimes:
    """Minutes to charge between two SoCs on a charger of given power – cumulative tables, cached per power."""

    def __init__(self, ev: EVProfile) -> None:
        self.ev = ev
        self._tables: dict[tuple[float, float], list[float]] = {}

    def table(self, power_kw: float, temp_factor: float) -> list[float]:
        key = (power_kw, round(temp_factor, 2))
        tab = self._tables.get(key)
        if tab is None:
            tab, acc = [0.0], 0.0
            for i in range(200):
                p = max(1.0, min(power_kw, curve_kw(self.ev.charge_curve, i * 0.5)) * temp_factor)
                acc += self.ev.battery_kwh * 0.005 / p * 60
                tab.append(acc)
            self._tables[key] = tab
        return tab

    def minutes(self, power_kw: float, temp_factor: float, a_pct: float, b_pct: float) -> float:
        tab = self.table(power_kw, temp_factor)
        return self._at(tab, b_pct) - self._at(tab, a_pct)

    @staticmethod
    def _at(tab: list[float], pct: float) -> float:
        x = min(200.0, max(0.0, pct * 2))
        i = min(199, int(x))
        return tab[i] + (tab[i + 1] - tab[i]) * (x - i)


def _optimal_stops(
    ctx: Ctx,
    ev: EVProfile,
    prof: _Profile,
    depart: datetime,
    start_kwh: float,
    dc: list[Charger],
    target_end: float,
    parked_c: float | None = None,
    charge_more: list[bool] | None = None,
) -> list[tuple[Charger, float, bool]] | None:
    """Choose charging stops for the whole leg at once (cheapest in time *and* money), not greedily.

    Each stop charges just enough to reach the next one with the reserve (or the destination with the
    target), so energy is bought where it is fast and cheap. Returns [(charger, charge_to_kwh, last)] or
    None when no combination of stops reaches the destination. Where ``charge_more[i]`` is set (a dearer
    country follows) a stop may also charge up to the DC limit, to buy less energy there.
    """
    end_km = prof.km[-1]
    reserve = ev.kwh(ev.min_soc_pct)
    cap = ev.battery_kwh
    min_step = ev.kwh(MIN_CHARGE_PCT)
    vot = time_value_per_min(ctx)
    times = _ChargeTimes(ev)
    min_kw = ctx.trip.min_charger_kw
    dc_cap = ev.kwh(ev.dc_max_pct)

    # Everything that does not depend on the label, once per charger (this loop runs millions of times).
    n = len(dc)
    km = [c.route_km or 0.0 for c in dc]
    e_at = [prof.E(x) for x in km]
    h_at = [prof.H(x) for x in km]
    e_end = prof.E(end_km)
    to_pct = 100 / ev.battery_kwh
    hassle = STOP_HASSLE_MIN if ctx.stop_hassle_min is None else ctx.stop_hassle_min
    rate = [ctx.money(1.0, c.currency) for c in dc]
    fee = [c.session_fee * r for c, r in zip(dc, rate, strict=True)]
    base_min = [ctx.charge_overhead_min + 2 * c.detour_km / DETOUR_SPEED_KMH * 60 for c in dc]
    pen = [hassle + (SLOW_CHARGER_PENALTY_MIN if c.power_kw < min_kw else 0.0)
           + (OFF_NETWORK_PENALTY_MIN if ev.charging_networks and not c.in_network(ev.charging_networks) else 0.0)
           for c in dc]
    flat_price = [c.tariff.price if isinstance(c.tariff, EnergyTariff) and not c.tariff.windows else None
                  for c in dc]
    at = _ChargeTimes._at

    # labels per charger: arrival % -> (objective, extra hours so far, arrival kWh, previous label key,
    # charge_to at previous)
    Label = tuple[float, float, float, tuple[int, int] | None, float]
    labels: list[dict[int, Label]] = [{} for _ in range(n)]
    for j in range(n):
        arr = start_kwh - e_at[j]
        if arr >= reserve - 1e-6:
            labels[j][round(arr * to_pct)] = (0.0, 0.0, arr, None, 0.0)
    best_end: tuple[float, tuple[int, int], float] | None = None

    def at_stop(i: int, arr: float, extra_h: float) -> tuple[list[float], float, float]:
        """What charging at dc[i] costs for a car arriving with ``arr`` after ``extra_h`` of stops so far:
        (charge-time table, its minutes at ``arr``, money per kWh added to the battery)."""
        c = dc[i]
        plug = None
        if ev.preconditioning:
            factor = 1.0
        else:
            plug = depart + timedelta(hours=h_at[i] + extra_h)
            wx = ctx.weather.at(c.lat or 0.0, c.lon or 0.0, plug)
            factor = dc_temp_factor(battery_temp_estimate(wx.temp_c, h_at[i], False, parked_c))
        price = flat_price[i]
        if price is None:
            price = c.tariff.price_at(plug or depart + timedelta(hours=h_at[i] + extra_h))
        tab = times.table(c.power_kw, factor)
        return tab, at(tab, arr * to_pct), price * rate[i] / DC_EFFICIENCY

    for i in range(n):
        for pk, (obj, extra_h, arr, _prev, _out) in list(labels[i].items()):
            key = (i, pk)
            tab, a_min, unit = at_stop(i, arr, extra_h)

            def edge(out: float, i: int = i, tab: list[float] = tab, a_min: float = a_min, unit: float = unit,
                     arr: float = arr) -> tuple[float, float]:
                minutes = base_min[i] + at(tab, out * to_pct) - a_min
                return (out - arr) * unit + fee[i] + (minutes + pen[i]) * vot, minutes

            # to the destination
            need = (e_end - e_at[i] + target_end) * LAST_STOP_MARGIN
            if arr < need <= cap + 1e-6:
                out = min(cap, max(need, arr + min_step))
                o, _m = edge(out)
                if best_end is None or obj + o < best_end[0]:
                    best_end = (obj + o, key, out)
            # to a later charger
            more = bool(charge_more and charge_more[i])
            full = edge(dc_cap) if more else None
            for j in range(i + 1, n):
                if km[j] <= km[i] + 0.5:
                    continue
                hop = e_at[j] - e_at[i]
                need = hop + reserve
                if need > cap + 1e-6:
                    break
                if need <= arr:
                    continue  # no need to stop at c to reach d: that path is covered without this stop
                out = min(cap, max(need, arr + min_step))
                options = [(out, edge(out))]
                if full is not None and dc_cap > out + min_step:
                    options.append((dc_cap, full))
                for out, (o, m) in options:
                    nk = round((out - hop) * to_pct)
                    cand = (obj + o, extra_h + m / 60, out - hop, key, out)
                    have = labels[j].get(nk)
                    if have is None or cand[0] < have[0]:
                        labels[j][nk] = cand
    if best_end is None:
        return None
    plan: list[tuple[Charger, float, bool]] = []
    _o, key, out = best_end
    last = True
    k: tuple[int, int] | None = key
    while k is not None:
        plan.append((dc[k[0]], out, last))
        _obj, _eh, _arr, prev, prev_out = labels[k[0]][k[1]]
        k, out, last = prev, prev_out, False
    return plan[::-1]


def simulate_ev_leg(
    ctx: Ctx,
    ev: EVProfile,
    route: Route,
    depart: datetime,
    start_soc_pct: float,
    chargers: list[Charger],
    arrival_target_pct: float,
    direction: Literal["outbound", "return"] = "outbound",
    parked_c: float | None = None,
) -> LegResult:
    """One EV leg (``parked_c``: temperature where the car stood before it, e.g. a garage; None = outside).

    With ``ev.charging_networks`` only those networks are used en route – unless they cannot get
    the car there, in which case every charger is allowed and the leg carries a ``networks_fallback`` warning."""
    if ev.charging_networks:
        mine = [c for c in chargers if c.in_network(ev.charging_networks)]
        leg = _simulate_ev_leg(ctx, ev, route, depart, start_soc_pct, mine, arrival_target_pct, direction, parked_c,
                               backups=chargers)
        if leg.feasible and "arrival_below_target" not in leg.warnings:
            return leg
        leg = _simulate_ev_leg(ctx, ev, route, depart, start_soc_pct, chargers, arrival_target_pct, direction,
                               parked_c)
        if any(not c.in_network(ev.charging_networks) for c in _charger_stops(leg, chargers)):
            leg.warnings.append("networks_fallback")
        return leg
    return _simulate_ev_leg(ctx, ev, route, depart, start_soc_pct, chargers, arrival_target_pct, direction, parked_c)


def _charger_stops(leg: LegResult, chargers: list[Charger]) -> list[Charger]:
    by_pos = {(c.name, round(c.route_km or 0, 1)): c for c in chargers}
    return [by_pos[k] for s in leg.stops if (k := (s.name, round(s.route_km, 1))) in by_pos]


def _simulate_ev_leg(
    ctx: Ctx,
    ev: EVProfile,
    route: Route,
    depart: datetime,
    start_soc_pct: float,
    chargers: list[Charger],
    arrival_target_pct: float,
    direction: Literal["outbound", "return"] = "outbound",
    parked_c: float | None = None,
    backups: list[Charger] | None = None,
) -> LegResult:
    prof, temps, warmup = _profile_ev(ctx, ev, route, depart, parked_c)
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
    dc = sorted((c.for_brand(ev.brand) for c in chargers if c.kind == "DC" and c.route_km is not None),
                key=lambda c: c.route_km)

    spare = dc if backups is None else sorted(
        (c.for_brand(ev.brand) for c in backups if c.kind == "DC" and c.route_km is not None),
        key=lambda c: c.route_km)
    per_km = (prof.E(end_km) - prof.E(prof.km[0])) / max(end_km - prof.km[0], 1.0)

    def plan_b(c: Charger, soc_in: float, when: datetime) -> Backup | None:
        """The best other site reachable from the planned stop with what the car arrives with."""
        best: tuple[tuple, Backup] | None = None
        for b in spare:
            dist = b.route_km - c.route_km
            if abs(dist) > PLAN_B_MAX_KM or b.lat is None or c.lat is None:
                continue
            if haversine_km(c.lat, c.lon or 0.0, b.lat, b.lon or 0.0) < PLAN_B_SAME_SITE_KM:
                continue
            along = abs(prof.E(b.route_km) - prof.E(c.route_km))
            arrive = soc_in - along - per_km * (c.detour_km + b.detour_km)
            if arrive < ev.kwh(PLAN_B_MIN_PCT):
                continue
            extra_km = c.detour_km + b.detour_km + (2 * -dist if dist < 0 else 0.0)
            key = (b.power_kw < min_kw_b, round(extra_km / 5), -min(b.power_kw, 150))
            if best is None or key < best[0]:
                best = (key, Backup(b.name, b.route_km, ev.pct(arrive), b.power_kw,
                                    ctx.money(b.tariff.price_at(when), b.currency), b.operator, b.lat, b.lon,
                                    dist < 0, b.power_assumed,
                                    haversine_km(c.lat, c.lon or 0.0, b.lat, b.lon or 0.0)))
        return best[1] if best else None

    min_kw_b = ctx.trip.min_charger_kw
    countries = [country_at(route, c.route_km) for c in dc]
    prices = [ctx.money(c.tariff.price, c.currency) for c in dc]
    typical = country_prices(countries, prices)
    reach = dc_cap - reserve

    def dearer_ahead(i: int) -> tuple[str, float] | None:
        """The first country within one charge ahead where charging typically costs more than at dc[i]."""
        for j in range(i + 1, len(dc)):
            if prof.E(dc[j].route_km) - prof.E(dc[i].route_km) > reach:
                break
            cc = countries[j]
            if cc and cc != countries[i] and typical.get(cc, 0.0) > prices[i] * (1 + DEARER_BY):
                return cc, typical[cc]
        return None

    ahead = [dearer_ahead(i) for i in range(len(dc))]

    times = _ChargeTimes(ev)

    def motorway(c: Charger) -> bool:
        seg = segment_at(route, c.route_km or 0.0)
        return bool(seg and seg.highway) and c.detour_km <= MOTORWAY_DETOUR_KM

    def queue_at(c: Charger, soc_in: float, to_kwh: float, when: datetime) -> QueueRisk | None:
        """The expected wait at a peak time, and a nearby site where queue, detour and charging take less."""
        here_cc = country_at(route, c.route_km)
        home = ctx.trip.origin.country_code
        pk = peak(when, here_cc, home, ctx.holidays)
        if pk is None:
            return None
        level, reason, whose = pk
        mw = motorway(c)
        wait = queue_minutes(level, c.stalls, mw)
        if wait < SHOW_MIN:
            return None
        own = whose is None or reason in ("xmas", "friday") or \
            (whose == (home or "").upper() and (here_cc or whose).upper() == whose)
        risk = QueueRisk(level, reason, wait, c.stalls, mw, country=None if own else whose)

        def total(x: Charger, wait_x: float, a: float, b: float) -> float:
            return wait_x + 2 * x.detour_km / DETOUR_SPEED_KMH * 60 + times.minutes(x.power_kw, 1.0, ev.pct(a),
                                                                                       ev.pct(b))

        here = total(c, wait, soc_in, to_kwh)
        here_cost = ctx.money((to_kwh - soc_in) / DC_EFFICIENCY * c.tariff.price_at(when) + c.session_fee,
                              c.currency)
        best: tuple[float, Quieter] | None = None
        for b in spare:
            if abs(b.route_km - c.route_km) > QUIET_MAX_KM or b.lat is None or c.lat is None:
                continue
            if haversine_km(c.lat, c.lon or 0.0, b.lat, b.lon or 0.0) < PLAN_B_SAME_SITE_KM:
                continue
            along = prof.E(b.route_km) - prof.E(c.route_km)
            arrive = soc_in - along - per_km * b.detour_km
            out = to_kwh - along  # leaves b as if it had charged at c
            if arrive < ev.kwh(PLAN_B_MIN_PCT) or out > max(ev.kwh(ev.dc_max_pct), to_kwh) + 1e-6 or out <= arrive:
                continue
            wait_b = queue_minutes(level, b.stalls, motorway(b))
            t = total(b, wait_b, arrive, out)
            if t > here - QUIETER_BY_MIN:
                continue
            cost = ctx.money((out - arrive) / DC_EFFICIENCY * b.tariff.price_at(when) + b.session_fee, b.currency)
            peak_vot = PEAK_TIME_VALUE * time_value_per_min(ctx)
            if cost - here_cost > (here - t) * peak_vot:
                continue  # quicker, but dearer than the time is worth even at a peak
            q = Quieter(b.name, b.route_km, b.detour_km, b.power_kw, b.stalls,
                        ctx.money(b.tariff.price_at(when), b.currency), wait_b, here - t, cost - here_cost,
                        ev.pct(arrive), b.operator, b.lat, b.lon)
            key = t + (cost - here_cost) / peak_vot
            if best is None or key < best[0]:
                best = (key, q)
        risk.quieter = best[1] if best else None
        return risk

    def stop_at(c: Charger, soc_in: float, to_kwh: float, last: bool, note: PriceNote | None = None) -> None:
        nonlocal extra_h
        arrive = depart + timedelta(hours=prof.H(c.route_km) + extra_h)
        wx = ctx.weather.at(c.lat or 0.0, c.lon or 0.0, arrive)
        precond = ev.preconditioning
        btemp = battery_temp_estimate(wx.temp_c, prof.H(c.route_km), precond, parked_c)
        detour_min = 2 * c.detour_km / DETOUR_SPEED_KMH * 60
        plug = arrive + timedelta(minutes=detour_min / 2 + ctx.charge_overhead_min)
        sess = simulate_charge(ev, c, plug, ev.pct(soc_in), ev.pct(to_kwh), btemp, wx.temp_c)
        leave = sess.done + timedelta(minutes=detour_min / 2)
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
                cost=ctx.money(sess.energy_cost + c.session_fee, c.currency),
                unit_price=ctx.money(c.tariff.price_at(plug), c.currency),
                operator=c.operator,
                power_kw=c.power_kw,
                power_assumed=c.power_assumed,
                lat=c.lat,
                lon=c.lon,
                price_confidence=c.price_confidence,
                paid_with=c.tariff.label if c.price_confidence == "subscription" else None,
                last_before_destination=last,
                battery_temp_c=btemp,
                preconditioned=precond,
                member_unit_price=ctx.money(c.owner_tariff.price_at(plug), c.currency) if c.owner_tariff else None,
                country=country_at(route, c.route_km),
                backup=plan_b(c, soc_in, arrive),
                backup_checked=True,
                price_note=note,
                queue=queue_at(c, soc_in, to_kwh, arrive),
                tariff_note=stop_note(c.tariff, plug, sess.kwh_grid, sess.energy_cost, ctx.money,
                                      time_value_per_min(ctx)),
            )
        )
        extra_h += (leave - arrive).total_seconds() / 3600

    need_total = prof.E(end_km) - prof.E(pos)
    plan = None if soc - need_total >= target_end - 1e-6 else _optimal_stops(
        ctx, ev, prof, depart, soc, dc, target_end, parked_c, [a is not None for a in ahead])
    index = {id(c): i for i, c in enumerate(dc)}
    for k, (c, to_kwh, last) in enumerate(plan or []):
        soc_in = soc - (prof.E(c.route_km) - prof.E(pos))
        min_soc = min(min_soc, soc_in)
        note = None
        if not last and plan is not None:
            i, j = index[id(c)], index[id(plan[k + 1][0])]
            need = prof.E(dc[j].route_km) - prof.E(c.route_km) + reserve
            if ahead[i] and (to_kwh > need + ev.kwh(MIN_CHARGE_PCT) or to_kwh >= ev.kwh(ev.dc_max_pct) - ev.kwh(1)):
                note = PriceNote("charge_before", *ahead[i])
            elif (to_kwh <= need + ev.kwh(2) and countries[j] != countries[i]
                  and prices[j] < prices[i] * (1 - DEARER_BY)):
                note = PriceNote("charge_less", countries[j], prices[j])
        stop_at(c, soc_in, to_kwh, last, note)
        soc, pos = to_kwh, c.route_km

    for _ in range(0 if plan is not None else 60):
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
        stop_at(c, soc_in, to_kwh, last)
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
        parked_temp_c=parked_c,
        warmup_kwh=warmup,
        wind_energy=prof.wind,
        load_energy=prof.load,
        headwind_kmh=prof.head_kmh,
    )


def simulate_ice_leg(
    ctx: Ctx,
    ice: ICEProfile,
    route: Route,
    depart: datetime,
    start_fuel_pct: float,
    direction: Literal["outbound", "return"] = "outbound",
    fills: dict[int, tuple[float, PriceNote | None]] | None = None,
    litres_by_seg: list[float] | None = None,
    charge_before: dict[int, Callable[[datetime], Stop]] | None = None,
    vot_per_min: float = 0.0,
) -> LegResult:
    """One combustion-car leg. ``fills`` (segment index -> fill to litres) comes from ``plan_refuels``; without
    it the car fills up whenever it would drop below the reserve. Plug-in hybrids pass the fuel each segment
    takes after the battery's share (``litres_by_seg``) and charging stops to make before a segment."""
    tank = ice.tank_l
    fuel = tank * start_fuel_pct / 100
    reserve = tank * ice.reserve_pct / 100
    t = depart
    drive_h = stop_h = used = 0.0
    stops: list[Stop] = []
    temps: list[float] = []
    min_fuel = fuel
    wind = head = load = 0.0
    for j, s in enumerate(route.segments):
        wx = ctx.weather.at(s.lat, s.lon, t)
        temps.append(wx.temp_c)
        if charge_before and j in charge_before:
            st = charge_before[j](t)
            stops.append(st)
            stop_h += st.minutes / 60
            t = st.depart
        litres = ice_segment_l(ice, s, wx, ctx.cap)
        share = 1.0
        if litres_by_seg is not None:
            share = litres_by_seg[j] / litres if litres > 1e-9 else 0.0
            litres = litres_by_seg[j]
        wind += ice_wind_l(ice, s, wx, ctx.cap) * share
        load += ice_load_l(ice, s, wx, ctx.cap) * share
        head += headwind_kmh(s, wx) * s.length_km
        planned = fills.get(j) if fills else None
        if planned is not None or fuel - litres < reserve:
            price, exact = ctx.fuel_price(s.country, ice.fuel)
            to = tank if planned is None else min(tank, max(planned[0] + PLAN_MARGIN_L, litres + reserve))
            amount = max(0.0, to - fuel)
            arrive = t
            here = best(choices(ctx, route, s.km0, s.km1, ice.fuel, t), amount, vot_per_min)
            pick = here[0] if here else None
            extra = pick.extra_min if pick else 0.0
            alts: list[tuple[StationChoice, float]] = []
            if pick is not None:
                price = pick.price
                near = best(choices(ctx, route, s.km0 - WINDOW_KM, s.km1 + WINDOW_KM, ice.fuel, t), amount, vot_per_min)
                alts = [(c, c.price * amount - pick.price * amount) for c in near
                        if c.station.id != pick.station.id][:3]
            leave = t + timedelta(minutes=ice.refuel_minutes + extra)
            stops.append(
                Stop(
                    kind="refuel",
                    name=pick.station.label if pick else
                    (f"{s.country or ''} {'/'.join(s.names[:1])}".strip() or "fuel station"),
                    route_km=pick.station.route_km if pick else s.km0,
                    arrive=arrive,
                    depart=leave,
                    level_in_pct=100 * fuel / tank,
                    level_out_pct=100 * (fuel + amount) / tank,
                    amount=amount,
                    cost=amount * price,
                    unit_price=price,
                    lat=pick.station.lat if pick else s.lat,
                    lon=pick.station.lon if pick else s.lon,
                    country=s.country,
                    price_confidence="station" if pick else "national average" if exact else "estimate",
                    price_note=planned[1] if planned else None,
                    station=pick,
                    alternatives=alts,
                )
            )
            min_fuel = min(min_fuel, fuel)
            fuel += amount
            stop_h += (ice.refuel_minutes + extra) / 60
            t = leave
        h = segment_hours(s, ctx.cap)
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
        wind_energy=wind,
        load_energy=load,
        headwind_kmh=head / max(route.distance_km, 1e-6),
    )
