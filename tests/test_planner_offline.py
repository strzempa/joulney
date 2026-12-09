from datetime import datetime

from joulney.config import trip_from_dict
from joulney.http import Http
from joulney.planner import Planner
from joulney.report import render_text, to_dict

from .offline import fake_plan


async def test_full_report_offline():
    trip = trip_from_dict({
        "trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00", "return_depart": "2026-12-13T10:00",
                 "routes": ["fastest", "no_tolls"]},
        "stay": {"sentry": True, "chargers": [{"name": "Post", "kind": "AC", "power_kw": 11, "price_per_kwh": 0.59,
                 "currency": "EUR", "idle_fees": [{"trigger": "session_start", "grace_minutes": 60,
                                                   "price_per_minute": 0.1, "free_windows": ["22:00-07:00"]}]}]},
        "vehicles": [{"preset": "tesla-model-y-lr", "home_tariff": 0.7}, {"preset": "generic-diesel"}],
    })
    res = await fake_plan(Planner(Http()), trip)
    d = to_dict(res)
    assert len(d["plans"]) == 4
    assert d["cheapest"] and d["verdict"]
    ev = d["plans"][0]
    assert ev["stay"]["soc_arrival_pct"] > 0 and ev["return"] is not None
    text = render_text(res)
    assert "Checklista" in text and "Pułapka" in text
    assert datetime.fromisoformat(d["generated"]).utcoffset() is not None


async def test_eipa_station_brings_registered_power_and_price():
    from joulney.engine.context import Ctx
    from joulney.providers.community import CommunityData
    from joulney.providers.eipa import EipaStations
    from joulney.providers.fx import Rates

    from .offline import flat_weather, straight_route

    trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00"},
                           "vehicles": [{"preset": "tesla-model-y-lr"}]})
    route = straight_route(200)
    planner = Planner(Http(), community_base_url="")
    planner.community = CommunityData(None, "")
    lat, lon = route.point_at(120)
    planner.eipa = EipaStations([[lat, lon, 150, 4, "SzybkaSieć", "MOP Wschód", "Kępno", 2.34]])
    ctx = Ctx(trip, flat_weather(0, trip.depart), Rates({"PLN": 1.0}))
    chargers, assumed = await planner._route_chargers(ctx, route, None)
    assert not assumed and len(chargers) == 1
    c = chargers[0]
    assert c.power_kw == 150 and c.price_confidence == "eipa" and c.tariff.price == 2.34
    assert c.source.startswith("eipa:") and 115 < c.route_km < 125
