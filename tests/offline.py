"""Offline stand-in for Planner.plan used by the Home Assistant tests (no network)."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from joulney.engine.context import Ctx
from joulney.http import Http
from joulney.models import Charger, EnergyTariff, EVProfile, Location, PHEVProfile, Trip
from joulney.planner import Planner, PlanResult, RouteInfo
from joulney.providers.community import TollEstimate
from joulney.providers.fx import Rates
from joulney.providers.routing import Route, Segment
from joulney.providers.weather import WeatherGrid, WeatherSample


def flat_weather(temp: float, start: datetime, wind_kmh: float = 10.0, wind_dir: float | None = None) -> WeatherGrid:
    t0 = start.astimezone(ZoneInfo("UTC")).replace(minute=0, second=0, microsecond=0) - timedelta(days=1)
    hours = [t0 + timedelta(hours=i) for i in range(24 * 10)]
    return WeatherGrid([(52.0, 17.0)], [hours], [[WeatherSample(temp, 0.0, wind_kmh, wind_dir) for _ in hours]])


def straight_route(km: float, speed: float = 120.0) -> Route:
    segs, x = [], 0.0
    while x < km - 1e-9:
        seg_len = min(10.0, km - x)
        segs.append(Segment(km0=x, km1=x + seg_len, duration_s=seg_len / speed * 3600, lat=52.0,
                            lon=17.0 + x / 70, highway=True, country="PL", bearing=90.0))
        x += seg_len
    o, d = Location(lat=52.0, lon=17.0, name="A"), Location(lat=52.0, lon=17.0 + km / 70, name="B")
    return Route("fastest", o, d, km, km / speed * 3600, [(52.0, 17.0), (52.0, 17.0 + km / 70)], [0.0, km],
                 segs, False, ["PL"])


async def fake_plan(self: Planner, trip: Trip) -> PlanResult:
    for loc in {id(x): x for x in trip.points}.values():
        if not loc.resolved:
            loc.lat, loc.lon, loc.name = 52.0, 21.0, loc.query or "X"
    ctx = Ctx(trip, flat_weather(-2.0, trip.depart), Rates({"PLN": 1.0, "EUR": 4.25}))
    route = straight_route(420)
    chargers = [Charger(f"DC{k}", "DC", 150, EnergyTariff(2.5), lat=52.0, lon=17.0, route_km=k,
                        price_confidence="estimate") for k in (140, 280)]
    legs = [route if i % 2 == 0 else route.reversed() for i in range(len(trip.departures))]
    infos = {}
    for variant in dict.fromkeys(trip.routes):
        infos[variant] = RouteInfo(variant, legs, TollEstimate(), 0.0, [chargers] * len(legs),
                                   round_trip=trip.round_trip)
    plans = []
    p = Planner(Http())
    for v in trip.vehicles:
        for info in infos.values():
            if isinstance(v, PHEVProfile):
                plans.append(p._plan_phev(ctx, v, info))
            else:
                plans.append(p._plan_ev(ctx, v, info) if isinstance(v, EVProfile) else p._plan_ice(ctx, v, info))
    return PlanResult(trip, infos, plans, {"test": "offline"}, [], datetime.now(ZoneInfo(trip.timezone)))
