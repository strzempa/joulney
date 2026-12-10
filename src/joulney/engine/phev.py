"""Plug-in hybrids: where the battery goes (on electricity where it saves the most fuel, as a hybrid elsewhere),
a DC stop on the way when it pays off, and the driving modes that follow from it."""

from __future__ import annotations

import bisect
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ..models import Charger, PHEVProfile
from ..providers.routing import Route
from .charging import simulate_charge
from .context import Ctx
from .legs import DETOUR_SPEED_KMH, STOP_OVERHEAD_MIN, Stop
from .physics import ev_segment_kwh, ice_segment_l, road_speeds, segment_hours
from .tou import stop_note

MIN_BLOCK_KM = 3.0  # shorter stretches of one kind of road join the one before
RATIO_STEP = 0.1  # fuel saved per kWh within 10% counts as the same – the earlier stretch goes first
SHOW_MODE_KM = 1.0  # stretches shorter than this are folded into their neighbours when shown
DC_TARGET_PCT = 80.0  # a DC stop charges to this (the curve flattens above)
DC_MIN_KW = 20.0
DC_BATTERY_C = 20.0  # driven for a while: the pack is warm enough
DC_MIN_GAIN_PCT = 20.0  # a stop that adds less is not considered


@dataclass
class PSeg:
    """One route segment for a plug-in hybrid."""

    leg: int
    j: int  # index in the leg's route
    km0: float
    km: float
    litres: float  # as a hybrid, the whole segment
    kwh: float  # on electricity, the part it can drive on electricity
    elig: float  # that part (0–1): above the electric top speed the engine runs anyway
    t: datetime  # when the car gets there, stops not counted
    name: str
    country: str | None
    kmh: float = 50.0  # average speed

    @property
    def road(self) -> int:
        """0 town, 1 ordinary road, 2 fast road, 3 too fast to drive on electricity."""
        if self.elig < 0.5:
            return 3
        return 0 if self.kmh <= 60 else 1 if self.kmh <= 95 else 2

    @property
    def saved(self) -> float:
        """Litres the battery saves here if it drives every electric-capable km."""
        return self.litres * self.elig

    @property
    def ratio(self) -> float:
        return self.saved / self.kwh if self.kwh > 1e-6 else 0.0


@dataclass
class Mode:
    km0: float
    km1: float
    ev: bool
    place: str = ""  # a road or place name at the start of the stretch


@dataclass
class PhevLeg:
    soc_start_pct: float
    soc_end_pct: float
    kwh: float  # from the battery on this leg
    ev_km: float
    litres: float
    modes: list[Mode] = field(default_factory=list)
    empty_km: float | None = None  # where the battery runs out, if it does


@dataclass
class DCStop:
    pos: int  # index in the pool's segments: charge before it
    charger: Charger
    gain_l: float  # fuel it saves
    cost: float  # trip currency (energy), at the planned time
    minutes: float
    benefit: float  # money saved minus the value of the time


def phev_segments(ctx: Ctx, phev: PHEVProfile, route: Route, depart: datetime, leg: int) -> tuple[list[PSeg], datetime]:
    """Every segment with its fuel as a hybrid and its electricity on the battery, and the arrival time."""
    ev = phev.ev_view()
    cap = ctx.trip.max_speed_kmh
    t = depart
    out = []
    for j, s in enumerate(route.segments):
        wx = ctx.weather.at(s.lat, s.lon, t)
        pieces = road_speeds(s, cap)
        total = sum(km for km, _ in pieces) or 1.0
        elig = sum(km for km, v in pieces if v <= phev.ev_max_kmh + 0.5) / total
        h = segment_hours(s, cap)
        out.append(PSeg(leg, j, s.km0, s.length_km, ice_segment_l(phev, s, wx, cap),
                        ev_segment_kwh(ev, s, wx, cap) * elig, elig, t, s.names[0] if s.names else "", s.country,
                        s.length_km / h if h > 0 else 50.0))
        t += timedelta(hours=h)
    return out, t


class Saver:
    """Fuel that b kWh saves when spent where they save the most (fractional – a bound to compare choices with)."""

    def __init__(self, segs: list[PSeg]) -> None:
        items = sorted(((s.ratio, s.kwh) for s in segs if s.ratio > 0), reverse=True)
        self.k, self.litres, self.r = [0.0], [0.0], []
        for r, k in items:
            self.k.append(self.k[-1] + k)
            self.litres.append(self.litres[-1] + r * k)
            self.r.append(r)

    @property
    def need(self) -> float:
        """kWh to drive every electric-capable km on electricity."""
        return self.k[-1]

    def saved(self, b: float) -> float:
        if b >= self.k[-1]:
            return self.litres[-1]
        if b <= 0:
            return 0.0
        i = bisect.bisect_right(self.k, b) - 1
        return self.litres[i] + (b - self.k[i]) * self.r[i]


def _runs(segs: list[PSeg], ev: list[bool]) -> list[tuple[int, int]]:
    """[a, b) index ranges of the same mode, never across legs."""
    out, a = [], 0
    for i in range(1, len(segs) + 1):
        if i == len(segs) or ev[i] != ev[a] or segs[i].leg != segs[a].leg:
            out.append((a, i))
            a = i
    return out


def blocks(segs: list[PSeg]) -> list[tuple[int, int]]:
    """[a, b) stretches of one kind of road (town, ordinary, fast, too fast), never across legs; stretches
    shorter than MIN_BLOCK_KM join the one before."""
    out: list[list[int]] = []
    for i, s in enumerate(segs):
        if out and segs[out[-1][0]].leg == s.leg and segs[out[-1][0]].road == s.road:
            out[-1][1] = i + 1
        else:
            out.append([i, i + 1])
    merged: list[list[int]] = []
    for a, b in out:
        if merged and segs[merged[-1][0]].leg == segs[a].leg and (
                sum(x.km for x in segs[a:b]) < MIN_BLOCK_KM
                or sum(x.km for x in segs[merged[-1][0]:merged[-1][1]]) < MIN_BLOCK_KM):
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged]


def _rank(segs: list[PSeg], a: int, b: int) -> int:
    kwh = sum(s.kwh for s in segs[a:b])
    if kwh <= 1e-6:
        return -10**6
    return math.floor(math.log(sum(s.saved for s in segs[a:b]) / kwh) / math.log(1 + RATIO_STEP))


def allocate(segs: list[PSeg], b: float) -> tuple[list[bool], list[float], float]:
    """Spend b kWh where they save the most fuel: whole stretches of road, the best ones first (nearly as good
    counts as equal – then the earlier one), the last one until the battery is empty. Returns the stretches
    driven in EV mode, the electric share of every segment and what is left."""
    bl = blocks(segs)
    order = sorted((k for k in range(len(bl)) if segs[bl[k][0]].road < 3 or _rank(segs, *bl[k]) > -10**6),
                   key=lambda k: (-_rank(segs, *bl[k]), bl[k][0]))
    fr = [0.0] * len(segs)
    on = [False] * len(segs)
    left = b
    for k in order:
        if left <= 1e-9:
            break
        a, z = bl[k]
        for i in range(a, z):
            on[i] = True
            if segs[i].kwh > 0 and left > 1e-9:
                use = min(segs[i].kwh, left)
                fr[i] = use / segs[i].kwh
                left -= use
    return on, fr, left


def spend(segs: list[PSeg], ev: list[bool], b: float) -> tuple[list[float], float]:
    """Share of each segment's electric-capable part driven on electricity in driving order (EV mode where
    ``ev``), and what is left."""
    out, left = [], b
    for s, e in zip(segs, ev, strict=True):
        if e and s.kwh > 0 and left > 1e-9:
            use = min(s.kwh, left)
            out.append(use / s.kwh)
            left -= use
        else:
            out.append(0.0)
    return out, left


def litres_after(segs: list[PSeg], fr: list[float]) -> list[float]:
    return [s.litres * (1 - s.elig * f) for s, f in zip(segs, fr, strict=True)]


def modes_of(segs: list[PSeg], ev: list[bool], fr: list[float]) -> list[Mode]:
    """The stretches to drive in EV mode or to hold the battery in, for one leg."""
    if not segs:
        return []
    on = [e and (f > 0 or s.kwh <= 1e-6) for s, e, f in zip(segs, ev, fr, strict=True)]
    # an ineligible bit after the battery ran out is not electric either
    for i in range(len(on) - 1, -1, -1):
        if on[i] and fr[i] == 0 and not any(f > 0 for f in fr[i:]) and segs[i].kwh <= 1e-6:
            on[i] = False
        elif on[i]:
            break
    out: list[Mode] = []
    for a, b in _runs(segs, on):
        km0, km1 = segs[a].km0, segs[b - 1].km0 + segs[b - 1].km
        if out and (km1 - km0 < SHOW_MODE_KM or out[-1].ev == on[a]):
            out[-1].km1 = km1
            continue
        out.append(Mode(km0, km1, on[a], segs[a].name))
    merged: list[Mode] = []
    for m in out:
        if merged and merged[-1].ev == m.ev:
            merged[-1].km1 = m.km1
        else:
            merged.append(m)
    return merged


def fuel_price(ctx: Ctx, phev: PHEVProfile, segs: list[PSeg], home: float) -> float:
    """What a litre saved is worth: fuel is bought where it is cheap along the way (or at home after the trip),
    so the cheaper quarter of the route's prices, never above the home price."""
    pts = sorted((ctx.fuel_price(s.country, phev.fuel)[0], s.km) for s in segs)
    total = sum(km for _, km in pts)
    if not pts or total <= 0:
        return home
    run = 0.0
    for price, km in pts:
        run += km
        if run >= total / 4:
            return min(home, price)
    return min(home, pts[-1][0])


def choose_dc(ctx: Ctx, phev: PHEVProfile, segs: list[PSeg], b: float, chargers: list[list[Charger]],
              price: float, vot: float, hassle: float) -> DCStop | None:
    """The DC stop on these segments that pays off best (fuel saved against energy and time), if any does."""
    ev = phev.ev_view()
    bat = phev.battery_kwh
    base = Saver(segs).saved(b)
    legs = sorted({s.leg for s in segs})
    best: DCStop | None = None
    for leg in legs:
        idx = [i for i, s in enumerate(segs) if s.leg == leg]
        kms = [segs[i].km0 for i in idx]
        for c in chargers[leg] if leg < len(chargers) else []:
            if c.kind != "DC" or c.route_km is None or c.power_kw < DC_MIN_KW:
                continue
            k = bisect.bisect_right(kms, c.route_km) - 1
            if k < 1:
                continue
            pos = idx[k]
            pre, post = segs[:pos], segs[pos:]
            sp = Saver(pre)
            left = max(0.0, b - sp.need)
            soc_from = 100 * left / bat
            if DC_TARGET_PCT - soc_from < DC_MIN_GAIN_PCT:
                continue
            wx = ctx.weather.at(c.lat or 0.0, c.lon or 0.0, segs[pos].t)
            sess = simulate_charge(ev, c, segs[pos].t, soc_from, DC_TARGET_PCT, DC_BATTERY_C, wx.temp_c)
            gain = sp.saved(b) + Saver(post).saved(bat * DC_TARGET_PCT / 100) - base
            minutes = sess.minutes + STOP_OVERHEAD_MIN + 2 * c.detour_km / DETOUR_SPEED_KMH * 60
            cost = ctx.money(sess.energy_cost + c.session_fee, c.currency)
            benefit = gain * price - cost - (minutes + hassle) * vot
            if benefit > 0 and (best is None or benefit > best.benefit):
                best = DCStop(pos, c, gain, cost, minutes, benefit)
    return best


def dc_stop_maker(ctx: Ctx, phev: PHEVProfile, c: Charger, soc_from: float, soc_to: float, vot: float,
                  country: str | None) -> Callable[[datetime], Stop]:
    """Builds the charging stop once the leg knows when the car gets there."""
    ev = phev.ev_view()

    def make(arrive: datetime) -> Stop:
        detour = 2 * c.detour_km / DETOUR_SPEED_KMH * 60
        plug = arrive + timedelta(minutes=detour / 2 + STOP_OVERHEAD_MIN)
        wx = ctx.weather.at(c.lat or 0.0, c.lon or 0.0, arrive)
        sess = simulate_charge(ev, c, plug, soc_from, soc_to, DC_BATTERY_C, wx.temp_c)
        return Stop(
            kind="charge", name=c.name, route_km=c.route_km or 0.0, arrive=arrive,
            depart=sess.done + timedelta(minutes=detour / 2), level_in_pct=soc_from, level_out_pct=soc_to,
            amount=sess.kwh_grid, cost=ctx.money(sess.energy_cost + c.session_fee, c.currency),
            unit_price=ctx.money(c.tariff.price_at(plug), c.currency), operator=c.operator, power_kw=c.power_kw,
            power_assumed=c.power_assumed, lat=c.lat, lon=c.lon, price_confidence=c.price_confidence,
            country=country, tariff_note=stop_note(c.tariff, plug, sess.kwh_grid, sess.energy_cost, ctx.money, vot),
        )

    return make
