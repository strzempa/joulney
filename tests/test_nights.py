from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

import joulney.planner as planner_mod
from joulney.config import trip_from_dict
from joulney.engine.context import Ctx
from joulney.engine.night import cut_leg, nights_needed, rank_hotels
from joulney.export import plan_legs
from joulney.http import Http
from joulney.models import Charger, EnergyTariff
from joulney.planner import Planner, PlanResult, RouteInfo
from joulney.providers.chargers import OsmCharger
from joulney.providers.community import TollEstimate
from joulney.providers.fx import Rates
from joulney.providers.hotels import Hotel
from joulney.report import render_text

from .offline import flat_weather, straight_route

TZ = ZoneInfo("Europe/Warsaw")


def _hotel(name, km, price=None, charger=True):
    c = OsmCharger(f"node/c{km}", "c", None, 52.0, 17.0 + km / 70, 11.0, False, 0, 0, None, None, False) \
        if charger else None
    h = Hotel(f"node/{name}", name, 52.0, 17.0 + km / 70, km, 0.5, charger=c, charger_m=40.0 if charger else None)
    h.price = price
    return h


def test_ranking_by_charger_place_and_price():
    near_dear, near_cheap = _hotel("dear", 500, (400, 600)), _hotel("cheap", 510, (200, 300), charger=False)
    far = _hotel("far", 560, (100, 150))
    assert [h.name for h in rank_hotels([near_dear, near_cheap, far], 500)] == ["dear", "far", "cheap"]
    # nobody charges overnight: the cheaper room close by wins
    assert [h.name for h in rank_hotels([near_dear, near_cheap, far], 500, need_charger=False)][:2] == \
        ["cheap", "dear"]


async def test_two_nights_on_a_long_leg(monkeypatch):
    route = straight_route(2000)
    trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00"},
                           "vehicles": [{"preset": "vw-id4-77", "home_tariff": 1.1}, {"preset": "generic-diesel"}]})
    for loc in (trip.origin, trip.destination):
        loc.lat, loc.lon, loc.name = 52.0, 21.0, "X"
    ctx = Ctx(trip, flat_weather(5.0, datetime(2026, 12, 12, 8, tzinfo=TZ)), Rates({"PLN": 1.0, "EUR": 4.25}))
    chargers = [Charger(f"DC{k}", "DC", 150, EnergyTariff(2.5), lat=52.0, lon=17.0 + k / 70, route_km=k)
                for k in range(100, 2000, 120)]
    info = RouteInfo("fastest", [route], TollEstimate(), 0.0, [chargers], round_trip=False)
    p = Planner(Http())
    plans = [p._plan_ev(ctx, trip.vehicles[0], info, extras=False), p._plan_ice(ctx, trip.vehicles[1], info)]
    needed = nights_needed(trip, info, plans)
    assert len(needed) >= 2 and all(n.leg == 0 for n in needed)

    async def hotels_along(_overpass, samples, sample_km, radius_m=3000):
        mid = sample_km[len(sample_km) // 2]
        return [_hotel(f"Inn {mid:.0f}", mid)]

    async def tariff(*_args):
        return EnergyTariff(1.2), [], "estimate"

    monkeypatch.setattr(planner_mod, "hotels_along", hotels_along)
    monkeypatch.setattr(p.community, "charger_tariff", tariff)
    opt = await p._night_option(ctx, info, plans)
    k = len(needed)
    assert opt is not None and len(opt.stops) == k
    kms = [n.route_km for n in opt.stops]
    assert kms == sorted(kms) and opt.stops[0].depart < opt.stops[1].depart
    for np_ in opt.plans:
        assert len(np_.night.legs) == k + 1
        assert sum(x.distance_km for x in np_.night.legs[:k + 1]) == pytest.approx(2000, abs=1)
        assert max(x.total_min for x in np_.night.legs) < 10 * 60
    legs = plan_legs(PlanResult(trip, {"fastest": info}, plans, {}, [], datetime.now(TZ)), opt.plans[0].night, opt)
    assert len(legs) == k + 1 and legs[0].points[-1].kind == "hotel" and legs[1].points[0].name.startswith("Inn")
    res = PlanResult(trip, {"fastest": info}, plans, {}, [], datetime.now(TZ), nights=[opt])
    text = render_text(res)
    assert "dzień 1:" in text and f"dzień {k + 1}:" in text and "z hoteli wyjeżdżasz z" in text
    assert text.count("z postojami i przerwami") == 1  # why, once per leg


def test_cut_leg_keeps_every_km():
    route = straight_route(900)
    from joulney.engine.night import NightStop

    t = datetime(2026, 12, 12, 8, tzinfo=TZ)
    parts = cut_leg(route, [NightStop(0, "long", 0, t, 600, t), NightStop(0, "long", 0, t, 300, t)])
    assert [round(o) for _, _, _, o in parts] == [0, 300, 600]
    assert sum(r.distance_km for r, _, _, _ in parts) == pytest.approx(900)
