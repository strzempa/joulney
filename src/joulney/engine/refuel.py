"""Where to fill up when fuel prices differ between the countries on the way.

Fuel is a national average per country (EU Oil Bulletin), so the price only changes at borders – and at
home, where whatever is left in the tank is refilled at the home price. A short dynamic programme over the
route (all legs in a row) chooses at which points to stop and how much to buy: fill up before a dearer
country, or buy only enough to reach a cheaper one (or home). Each stop costs its minutes at the trip's
value of time, so it never adds a stop that saves less than it costs.

Only used when the prices on the way differ; otherwise the car keeps the simple rule (fill up when the
reserve is reached).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Literal

from .physics import ice_segment_l, segment_hours
from .stations import TYPICAL_FILL, best, choices

if TYPE_CHECKING:
    from ..models import ICEProfile
    from ..providers.routing import Route
    from .context import Ctx

MIN_SPREAD = 0.01  # relative price difference below which prices count as equal
MIN_BUY_L = 5.0  # a stop buys at least this much
MIN_SAVING_EUR = 1.0  # the price-aware plan must beat the simple one by this much


@dataclass
class PriceNote:
    """Why a stop buys as much as it does."""

    kind: Literal["fill_before", "only_to", "only_home", "charge_before", "charge_less"]
    country: str | None
    unit_price: float  # trip currency per litre / kWh where it is cheaper or dearer
    where: str | None = None  # station prices: the cheaper station (only_to), or None for "further on"


@dataclass
class RefuelPlan:
    fills: list[dict[int, tuple[float, PriceNote | None]]]  # per leg: segment index -> fill to litres, note
    saving: float  # money saved against filling up whenever the reserve is reached
    extra_stops: int  # stops added (negative: fewer)


@dataclass
class _Point:
    leg: int
    seg: int
    litres: float
    price: float
    country: str | None
    extra_min: float = 0.0  # to reach the station that sets the price, and back
    where: str | None = None  # that station, where station prices are known


def _points(ctx: Ctx, ice: ICEProfile, routes: list[Route], departs: list[datetime],
            litres: list[list[float]] | None = None, vot_per_min: float = 0.0) -> list[_Point]:
    out = []
    for i, (route, depart) in enumerate(zip(routes, departs, strict=False)):
        t = depart
        for j, s in enumerate(route.segments):
            wx = ctx.weather.at(s.lat, s.lon, t)
            used = litres[i][j] if litres is not None else ice_segment_l(ice, s, wx, ctx.trip.max_speed_kmh)
            opts = best(choices(ctx, route, s.km0, s.km1, ice.fuel, t), ice.tank_l * TYPICAL_FILL, vot_per_min)
            if opts:
                c = opts[0]
                out.append(_Point(i, j, used, c.price, s.country, c.extra_min, c.station.label))
            else:
                out.append(_Point(i, j, used, ctx.fuel_price(s.country, ice.fuel)[0], s.country))
            t += timedelta(hours=segment_hours(s, ctx.trip.max_speed_kmh))
    return out


def plan_refuels(
    ctx: Ctx, ice: ICEProfile, routes: list[Route], departs: list[datetime], start_pct: float,
    home_price: float, vot_per_min: float, hassle_min: float, litres: list[list[float]] | None = None,
) -> RefuelPlan | None:
    """The price-aware refuelling plan, or None when prices do not differ or it would not save anything.
    ``litres``: fuel per leg and segment when it is not the car's own table (plug-in hybrids)."""
    pts = _points(ctx, ice, routes, departs, litres, vot_per_min)
    if not pts:
        return None
    prices = [p.price for p in pts] + [home_price]
    if max(prices) - min(prices) < MIN_SPREAD * min(prices):
        return None
    tank = ice.tank_l
    reserve = tank * ice.reserve_pct / 100
    stop_cost = (ice.refuel_minutes + hassle_min) * vot_per_min
    n = len(pts)
    suffix = [0.0] * (n + 1)  # litres from point i to the end
    for i in range(n - 1, -1, -1):
        suffix[i] = suffix[i + 1] + pts[i].litres
    cheaper: list[int | None] = [None] * n  # first later point where fuel is cheaper
    for i in range(n):
        for q in range(i + 1, n):
            if pts[q].price < pts[i].price * (1 - MIN_SPREAD):
                cheaper[i] = q
                break
            if suffix[i] - suffix[q] > tank:
                break

    # labels per point: fuel key -> (objective, fuel, previous key, fill or None, money)
    Label = tuple[float, float, int | None, tuple[float, str] | None, float]
    start = tank * start_pct / 100
    cur: dict[int, Label] = {round(100 * start / tank): (0.0, start, None, None, 0.0)}
    history: list[dict[int, Label]] = []
    for i, p in enumerate(pts):
        nxt: dict[int, Label] = {}
        for key, (obj, fuel, _prev, _fill, money) in cur.items():
            options: list[tuple[float, str | None]] = [(fuel, None), (tank, "full"),
                                                      (suffix[i] + reserve, "end")]
            q = cheaper[i]
            if q is not None:
                options.append((suffix[i] - suffix[q] + reserve, "cheaper"))
            for to, why in options:
                to = min(tank, to)
                buy = to - fuel
                if why is not None and buy < MIN_BUY_L:
                    continue
                left = to - p.litres
                if left < reserve - 1e-6:
                    continue
                cost = buy * p.price + stop_cost + p.extra_min * vot_per_min if why else 0.0
                k = round(100 * left / tank)
                cand: Label = (obj + cost, left, key, None if why is None else (to, why),
                               money + (buy * p.price if why else 0.0))
                if k not in nxt or cand[0] < nxt[k][0] - 1e-9:
                    nxt[k] = cand
        history.append(nxt)
        cur = nxt
        if not cur:
            return None
    end_key = min(cur, key=lambda k: cur[k][0] - cur[k][1] * home_price)
    best = cur[end_key][0] - cur[end_key][1] * home_price
    best_money = cur[end_key][4] - cur[end_key][1] * home_price

    simple = _simple(pts, tank, reserve, start, stop_cost, home_price, vot_per_min)
    if simple is not None:
        s_obj, s_money, s_stops = simple
        if best > s_obj - ctx.money(MIN_SAVING_EUR, "EUR"):
            return None
    fills: list[dict[int, tuple[float, PriceNote | None]]] = [{} for _ in routes]
    k: int | None = end_key
    stops = 0
    for i in range(n - 1, -1, -1):
        assert k is not None
        _o, _f, prev, fill, _m = history[i][k]
        if fill is not None:
            stops += 1
            fills[pts[i].leg][pts[i].seg] = (fill[0], _note(pts, i, fill, cheaper, tank, home_price))
        k = prev
    return RefuelPlan(fills, (s_money - best_money) if simple else 0.0, stops - (s_stops if simple else 0))


def _note(pts: list[_Point], i: int, fill: tuple[float, str], cheaper: list[int | None], tank: float,
          home_price: float) -> PriceNote | None:
    to, why = fill
    here = pts[i].price
    if why == "cheaper" and cheaper[i] is not None and to < tank - 1e-6:
        q = pts[cheaper[i]]  # type: ignore[index]
        return PriceNote("only_to", q.country, q.price, q.where)
    if why == "end" and to < tank - 1e-6 and home_price < here * (1 - MIN_SPREAD):
        return PriceNote("only_home", None, home_price)
    if to >= tank - 1e-6:
        for q in pts[i + 1:]:
            if q.price > here * (1 + MIN_SPREAD):
                # a dearer stretch in the same country (station prices): say "further on", not the country
                return PriceNote("fill_before", q.country if q.country != pts[i].country else None, q.price)
            if q.price < here * (1 - MIN_SPREAD):
                break
    return None


def _simple(pts: list[_Point], tank: float, reserve: float, start: float, stop_cost: float,
            home_price: float, vot_per_min: float = 0.0) -> tuple[float, float, int] | None:
    """The default rule (fill up when the reserve would be crossed): objective, money, stops."""
    fuel, obj, money, stops = start, 0.0, 0.0, 0
    for p in pts:
        if fuel - p.litres < reserve:
            buy = tank - fuel
            obj += buy * p.price + stop_cost + p.extra_min * vot_per_min
            money += buy * p.price
            stops += 1
            fuel = tank
        fuel -= p.litres
        if fuel < 0:
            return None
    return obj - fuel * home_price, money - fuel * home_price, stops
