from datetime import datetime

import pytest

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


async def test_trip_with_stops_plans_every_leg_and_stay():
    trip = trip_from_dict({
        "trip": {"origin": "A", "destination": "C", "depart": "2026-12-12T08:00",
                 "return_depart": "2026-12-15T10:00",
                 "stops": [{"location": "B", "depart": "2026-12-13T10:00",
                            "chargers": [{"name": "Hotel", "kind": "AC", "power_kw": 11, "price_per_kwh": 0.5}]}]},
        "stay": {"chargers": [{"name": "Garage", "kind": "AC", "power_kw": 11, "price_per_kwh": 0.9}]},
        "vehicles": [{"preset": "tesla-model-y-lr", "home_tariff": 1.1}, {"preset": "generic-diesel"}],
    })
    assert [p.query for p in trip.points] == ["A", "B", "C", "A"]
    res = await fake_plan(Planner(Http()), trip)
    ev = next(p for p in res.plans if p.vehicle.kind == "ev")
    assert len(ev.legs) == 3 and ev.stays[-1] is None and ev.return_leg is ev.legs[-1]
    hotel = ev.stays[0]
    assert hotel is not None and hotel.best.charger is not None and hotel.best.charger.name == "Hotel"
    assert ev.legs[1].start_level_pct > ev.legs[0].end_level_pct  # charged overnight at the hotel
    ice = next(p for p in res.plans if p.vehicle.kind == "ice")
    assert len(ice.legs) == 3 and ice.legs[1].start_level_pct == ice.legs[0].end_level_pct
    d = to_dict(res)
    plan = next(x for x in d["plans"] if x["kind"] == "ev")
    assert [(x["from"], x["to"]) for x in plan["legs"]] == [("A", "B"), ("B", "C"), ("C", "A")]
    assert plan["stays"][0]["place"] == "B" and plan["stays"][2] is None
    text = render_text(res)
    assert "A → B → C" in text and "wyjazd: B" in text and "Postój – B" in text and "Podłącz „Hotel”" in text


def test_stops_must_be_in_order():
    import pytest

    from joulney.config import ConfigError

    with pytest.raises(ConfigError):
        trip_from_dict({"trip": {"origin": "A", "destination": "C", "depart": "2026-12-12T08:00",
                                 "stops": [{"location": "B", "depart": "2026-12-12T07:00"}]},
                        "vehicles": [{"preset": "generic-diesel"}]})


async def test_speed_advice_depends_on_temperature(monkeypatch):
    from . import offline

    def plan_at(temp):
        monkeypatch.setattr(offline, "flat_weather", lambda _t, start, orig=flat: orig(temp, start))
        trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00",
                                        "max_speed_kmh": 140},
                               "vehicles": [{"preset": "tesla-model-y-lr", "home_tariff": 1.1}]})
        return fake_plan(Planner(Http()), trip)

    flat = offline.flat_weather
    cold = (await plan_at(-10)).plans[0].speed_advice[0]
    warm = (await plan_at(15)).plans[0].speed_advice[0]
    assert cold.suggest and cold.best.cap_kmh < 140 and cold.saving > 0
    assert cold.best.stops < cold.baseline.stops  # in the cold, driving fast costs an extra stop
    assert not warm.suggest
    speeds = [o.consumption_per_100 for o in cold.options]
    assert speeds == sorted(speeds)


async def test_charging_alternatives():
    trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00"},
                           "vehicles": [{"preset": "tesla-model-y-lr", "home_tariff": 1.1}]})
    p = (await fake_plan(Planner(Http()), trip)).plans[0]
    alts = p.alternatives
    assert alts[0].keys[0] == "recommended" and alts[0].plan is p
    keys = [k for a in alts for k in a.keys]
    assert len(keys) == len(set(keys)) and {"cheapest", "fastest"} <= set(keys)
    assert all(a.keys for a in alts)
    by = {k: a.plan for a in alts for k in a.keys}
    ok = [a.plan for a in alts if a.plan.feasible]
    # the badges match the numbers: nothing in the table is cheaper than "cheapest" or faster than "fastest"
    assert all(by["cheapest"].total_cost <= q.total_cost + 0.01 for q in ok)
    assert all(by["fastest"].total_min <= q.total_min + 0.5 for q in ok)
    assert all(not a.plan.alternatives and not a.plan.speed_advice for a in alts[1:])


async def test_network_restriction_hides_alternatives():
    trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00"},
                           "vehicles": [{"preset": "tesla-model-y-lr", "home_tariff": 1.1,
                                         "charging_networks": ["tesla"]}]})
    res = await fake_plan(Planner(Http()), trip)
    assert res.plans[0].alternatives == []
    d = to_dict(res)["plans"][0]
    assert d["alternatives_hidden"] and d["alternatives"] == []
    assert "Tesla Supercharger" in render_text(res)



async def test_garage_start_needs_less_warmup(monkeypatch):
    from . import offline

    flat = offline.flat_weather
    monkeypatch.setattr(offline, "flat_weather", lambda _t, start: flat(-8, start))

    async def leg0(garage):
        trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00"},
                               "vehicles": [{"preset": "tesla-model-y-lr", "home_tariff": 1.1,
                                             "start_in_garage": garage}]})
        return (await fake_plan(Planner(Http()), trip)).plans[0].legs[0]

    out, gar = await leg0(False), await leg0(True)
    assert out.parked_temp_c is None and gar.parked_temp_c == 8.0
    assert out.warmup_kwh > gar.warmup_kwh > 0
    assert out.energy_used - gar.energy_used == pytest.approx(out.warmup_kwh - gar.warmup_kwh, abs=0.01)


async def test_most_economical_speed(monkeypatch):
    from . import offline

    flat = offline.flat_weather
    monkeypatch.setattr(offline, "flat_weather", lambda _t, start: flat(5, start))
    trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00",
                                    "max_speed_kmh": 140},
                           "vehicles": [{"preset": "tesla-model-y-lr", "home_tariff": 1.1}]})
    a = (await fake_plan(Planner(Http()), trip)).plans[0].speed_advice[0]
    feasible = [o for o in a.options if o.feasible]
    assert a.cheapest.cost == min(o.cost for o in feasible)
    assert a.cheapest.cap_kmh <= a.best.cap_kmh and a.economy_saving >= a.saving - 1e-9
    assert a.economy_extra_min >= 0


def test_plan_b_for_each_charging_stop():
    from datetime import datetime as dt
    from zoneinfo import ZoneInfo

    from joulney.engine.context import Ctx
    from joulney.engine.legs import simulate_ev_leg
    from joulney.models import Charger, EnergyTariff
    from joulney.providers.fx import Rates

    from .offline import flat_weather, straight_route

    trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00"},
                           "vehicles": [{"preset": "tesla-model-y-lr"}]})
    ev = trip.vehicles[0]
    depart = dt(2026, 12, 12, 8, tzinfo=ZoneInfo("Europe/Warsaw"))
    ctx = Ctx(trip, flat_weather(-2.0, depart), Rates({"PLN": 1.0}))

    def charger(name, km, lat):
        return Charger(name, "DC", 150, EnergyTariff(2.5), lat=lat, lon=17.0, route_km=km)

    main, near, far = charger("Main", 200, 52.0), charger("Near", 215, 52.2), charger("Far", 445, 53.0)
    leg = simulate_ev_leg(ctx, ev, straight_route(450), depart, 100.0, [main, near, far], 15.0)
    stop = leg.stops[0]
    assert stop.name in ("Main", "Near")
    assert stop.backup_checked and stop.backup is not None
    assert stop.backup.name == ({"Main", "Near"} - {stop.name}).pop()
    assert 0 < stop.backup.level_pct < stop.level_in_pct

    # the only charger in reach: no plan B, and the report says so
    leg = simulate_ev_leg(ctx, ev, straight_route(450), depart, 100.0, [main], 15.0)
    assert leg.stops[0].backup_checked and leg.stops[0].backup is None


def test_subscription_advice():
    from datetime import datetime as dt
    from zoneinfo import ZoneInfo

    from joulney.engine.context import Ctx
    from joulney.models import Charger, EnergyTariff
    from joulney.planner import RouteInfo
    from joulney.providers.community import TollEstimate
    from joulney.providers.fx import Rates

    from .offline import flat_weather, straight_route

    trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00"},
                           "vehicles": [{"preset": "vw-id4-77", "home_tariff": 1.1}]})
    for loc in (trip.origin, trip.destination):
        loc.lat, loc.lon, loc.name = 52.0, 21.0, "X"
    ctx = Ctx(trip, flat_weather(-2.0, dt(2026, 12, 12, 8, tzinfo=ZoneInfo("Europe/Warsaw"))), Rates({"PLN": 1.0}))
    route = straight_route(420)
    for s in route.segments:
        s.country = "PL"
    gw = [Charger(f"GreenWay {k}", "DC", 150, EnergyTariff(3.0), operator="GreenWay", lat=52.0 + k / 1000,
                  lon=17.0, route_km=k) for k in (150, 280)]
    other = [Charger(f"Other {k}", "DC", 150, EnergyTariff(2.2), operator="Other", lat=52.5 + k / 1000,
                     lon=17.0, route_km=k + 5) for k in (150, 280)]
    info = RouteInfo("fastest", [route], TollEstimate(), 0.0, [gw + other])

    def advise(fee, price):
        p = Planner(Http())
        p.subscription_data = {"plans": [{"network": "greenway", "name": "GW", "monthly_fee": fee,
                                          "dc_price": price}]}
        return p._plan_ev(ctx, trip.vehicles[0], info).subscriptions

    cheap = advise(5.0, 1.0)  # a big discount for a small fee: worth it, and the plan with it uses GreenWay
    assert len(cheap) == 1 and cheap[0].saving > 0 and cheap[0].stops >= 1
    assert all(n.startswith("GreenWay") for n in cheap[0].stop_names)
    dear = advise(500.0, 2.0)
    assert len(dear) == 1 and dear[0].saving < 0
    # the recommended plan itself never changes
    assert Planner(Http())._plan_ev(ctx, trip.vehicles[0], info).total_cost == pytest.approx(cheap[0].cost_without)


def test_stress_test_flags_a_tight_plan():
    from datetime import datetime as dt
    from zoneinfo import ZoneInfo

    from joulney.engine.context import Ctx
    from joulney.engine.stress import stress_test
    from joulney.models import Charger, EnergyTariff
    from joulney.planner import RouteInfo
    from joulney.providers.community import TollEstimate
    from joulney.providers.fx import Rates

    from .offline import flat_weather, straight_route

    def run(km, cold):
        trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00"},
                               "vehicles": [{"preset": "vw-id4-77", "home_tariff": 1.1}]})
        for loc in (trip.origin, trip.destination):
            loc.lat, loc.lon, loc.name = 52.0, 21.0, "X"
        ctx = Ctx(trip, flat_weather(cold, dt(2026, 12, 12, 8, tzinfo=ZoneInfo("Europe/Warsaw"))),
                  Rates({"PLN": 1.0}))
        route = straight_route(km)
        chargers = [Charger(f"C{k}", "DC", 150, EnergyTariff(2.2), operator="X", lat=52.0 + k / 1000, lon=17.0,
                            route_km=k) for k in range(60, km, 60)]
        plan = Planner(Http())._plan_ev(ctx, trip.vehicles[0], RouteInfo("fastest", [route], TollEstimate(), 0.0,
                                                                          [chargers]))
        return plan, stress_test(ctx, trip.vehicles[0], [route], plan.legs, plan.stays)

    short, st = run(120, 15.0)  # well within range: the worse scenario still holds
    assert st.status == "ok" and st.legs[0].fix_to_pct is None
    assert st.legs[0].arrival_pct < short.legs[0].end_level_pct  # but it costs battery
    long, st = run(520, -5.0)  # charging down to the buffer: the worse scenario eats it
    assert any(s.kind == "charge" for s in long.legs[0].stops)
    low = st.lowest
    assert low.lowest_pct < long.legs[0].end_level_pct
    if low.fix_to_pct is not None:  # the advice raises the charge-to level where it matters
        assert low.fix_to_pct > low.fix_from_pct
    assert st.extra_min >= 10  # at least one queue


def test_dc_price_break_even():
    from types import SimpleNamespace as NS

    from joulney.report import Fmt, break_even_lines, break_evens

    def plan(kind, name, cost, stops=()):
        legs = [NS(stops=[NS(kind="charge", amount=a, unit_price=p) for a, p in stops])]
        return NS(vehicle=NS(kind=kind, name=name), variant="fastest", total_cost=cost, legs=legs)

    ev = plan("ev", "EV", 500.0, [(100, 2.0), (100, 2.4)])  # 200 kWh at 2.20 on average + 60 zł else
    res = NS(plans=[ev, plan("ice", "ICE", 560.0)])
    (b,) = break_evens(res)
    assert b.price_now == pytest.approx(2.2) and b.price_max == pytest.approx(2.5)  # 60 zł spare over 200 kWh
    assert "nie przekroczy 2,50 zł/kWh" in break_even_lines(res, Fmt("pl", "PLN"))[0]
    res = NS(plans=[ev, plan("ice", "ICE", 400.0)])
    assert "spadła poniżej 1,70 zł/kWh" in break_even_lines(res, Fmt("pl", "PLN"))[0]
    res = NS(plans=[ev, plan("ice", "ICE", 50.0)])  # cheaper than the EV's other costs
    assert "nawet przy darmowych" in break_even_lines(res, Fmt("pl", "PLN"))[0]
    assert break_evens(NS(plans=[plan("ev", "EV", 50.0), plan("ice", "ICE", 100.0)])) == []  # no charging on the way


def test_breaks_you_would_take_anyway():
    from datetime import datetime as dt
    from datetime import timedelta as td
    from zoneinfo import ZoneInfo

    from joulney.engine.breaks import apply_breaks
    from joulney.engine.legs import LegResult, Stop

    t0 = dt(2026, 12, 12, 8, tzinfo=ZoneInfo("Europe/Warsaw"))

    def leg(drive_min, stops=()):
        out, stopped = [], 0.0
        for at_drive, mins, km in stops:
            a = t0 + td(minutes=at_drive + stopped)
            out.append(Stop("charge", f"S{km}", km, a, a + td(minutes=mins), 10, 60, 30, 60, 2.0))
            stopped += mins
        return LegResult("car", "fastest", "outbound", t0, t0 + td(minutes=drive_min + stopped), drive_min,
                         drive_min, stopped, 0, 100, 20, 20, stops=out)

    # petrol car, 5 h straight: breaks after 2 h and 4 h of driving
    a = apply_breaks(leg(300), 2.0, 15.0)
    assert [round(b.route_km) for b in a.breaks] == [120, 240] and a.break_min == 30
    assert a.arrive == t0 + td(minutes=330) and a.total_min == 330
    # 2 h 10 min: the destination is close – no break
    assert apply_breaks(leg(130), 2.0, 15.0).break_min == 0
    # EV charging 25 min after 1 h 50 min: that is the break; the next one 2 h after it
    e = apply_breaks(leg(300, [(110, 25, 110)]), 2.0, 15.0)
    assert e.break_min == 15 and [round(b.route_km) for b in e.breaks] == [230]
    # a 10 min stop after 1 h 30 min is stretched to a full break, and later times shift
    s = apply_breaks(leg(200, [(90, 10, 90)]), 2.0, 15.0)
    assert s.stops[0].rest_min == 5 and s.break_min == 5 and s.breaks == []
    # switched off
    assert apply_breaks(leg(300), 0, 15.0).break_min == 0


def test_prices_in_other_countries():
    from datetime import datetime as dt
    from zoneinfo import ZoneInfo

    from joulney.engine.context import Ctx
    from joulney.engine.legs import simulate_ev_leg, simulate_ice_leg
    from joulney.engine.refuel import plan_refuels
    from joulney.models import Charger, EnergyTariff
    from joulney.providers.fuel import FuelPrices
    from joulney.providers.fx import Rates

    from .offline import flat_weather, straight_route

    def border(km: float, at: float):
        r = straight_route(km)
        for s in r.segments:
            s.country = "PL" if s.km1 <= at else "DE"
        r.countries = ["PL", "DE"]
        return r

    trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00"},
                           "vehicles": [{"preset": "generic-diesel"}, {"preset": "tesla-model-y-lr"}]})
    ice, ev = trip.vehicles[1], trip.vehicles[0]
    if ice.kind != "ice":
        ice, ev = ev, ice
    depart = dt(2026, 12, 12, 8, tzinfo=ZoneInfo("Europe/Warsaw"))
    fuel = FuelPrices(None, {"PL": {"diesel": 1.5}, "DE": {"diesel": 2.0}})
    ctx = Ctx(trip, flat_weather(5.0, depart), Rates({"PLN": 1.0, "EUR": 4.0}), fuel)

    # diesel, 900 km, Germany from km 400: fill up in Poland instead of running low in Germany
    route = border(900, 400)
    plain = simulate_ice_leg(ctx, ice, route, depart, 100.0)
    assert [s.country for s in plain.stops] == ["DE"]
    plan = plan_refuels(ctx, ice, [route], [depart], 100.0, 6.0, 0.5, 6.0)
    assert plan is not None and plan.saving > 10 and plan.extra_stops == 0
    leg = simulate_ice_leg(ctx, ice, route, depart, 100.0, "outbound", plan.fills[0])
    assert [s.country for s in leg.stops] == ["PL"]
    assert leg.stops[0].price_note.kind == "fill_before" and leg.stops[0].price_note.country == "DE"
    # same prices everywhere: the simple rule stays
    flat = Ctx(trip, ctx.weather, ctx.rates, FuelPrices(None, {"PL": {"diesel": 1.5}, "DE": {"diesel": 1.5}}))
    assert plan_refuels(flat, ice, [route], [depart], 100.0, 6.0, 0.5, 6.0) is None

    # EV: cheap charger just before the border, dear ones after it – charge up to the DC limit there
    def charger(name, km, price):
        return Charger(name, "DC", 150, EnergyTariff(price), lat=52.0, lon=17.0 + km / 70, route_km=km)

    route = border(650, 260)
    cs = [charger("PL", 250, 1.2), charger("DE1", 380, 3.2), charger("DE2", 500, 3.2)]
    leg = simulate_ev_leg(ctx, ev, route, depart, 90.0, cs, 15.0)
    first = leg.stops[0]
    assert first.name == "PL" and first.level_out_pct >= ev.dc_max_pct - 1
    assert first.price_note is not None and first.price_note.kind == "charge_before"
    assert first.price_note.country == "DE"


async def test_night_on_the_way(monkeypatch):
    from datetime import datetime as dt
    from zoneinfo import ZoneInfo

    import joulney.planner as planner_mod
    from joulney.engine.context import Ctx
    from joulney.engine.night import hotel_departure, nights_needed
    from joulney.models import Charger, EnergyTariff
    from joulney.planner import PlanResult, RouteInfo
    from joulney.providers.chargers import OsmCharger
    from joulney.providers.community import TollEstimate
    from joulney.providers.fx import Rates
    from joulney.providers.hotels import Hotel, pair_hotels

    from .offline import flat_weather, straight_route

    tz = ZoneInfo("Europe/Warsaw")
    # the morning after, at least 8 h after arriving; never in the afternoon
    assert hotel_departure(dt(2026, 12, 12, 20, 30, tzinfo=tz)) == dt(2026, 12, 13, 8, tzinfo=tz)
    assert hotel_departure(dt(2026, 12, 13, 1, 10, tzinfo=tz)) == dt(2026, 12, 13, 10, tzinfo=tz)
    assert hotel_departure(dt(2026, 12, 12, 13, 0, tzinfo=tz)) == dt(2026, 12, 13, 8, tzinfo=tz)

    # a charger 80 m from the hotel belongs to it, one 2 km away does not
    data = {"elements": [
        {"type": "node", "id": 1, "lat": 52.0, "lon": 24.0, "tags": {"tourism": "hotel", "name": "Halfway Inn"}},
        {"type": "node", "id": 2, "lat": 52.0007, "lon": 24.0,
         "tags": {"amenity": "charging_station", "socket:type2:output": "11 kW"}},
        {"type": "node", "id": 3, "lat": 52.0, "lon": 24.5, "tags": {"tourism": "motel", "name": "Far Motel"}},
        {"type": "node", "id": 4, "lat": 52.02, "lon": 24.5, "tags": {"amenity": "charging_station"}},
    ]}
    hotels = pair_hotels(data, [(52.0, 17.0 + x / 70) for x in range(0, 1001, 5)], list(range(0, 1001, 5)))
    inn = next(h for h in hotels if h.name == "Halfway Inn")
    assert inn.charger is not None and inn.charger.power_kw == 11 and inn.charger_m < 100
    assert next(h for h in hotels if h.name == "Far Motel").charger is None

    # 1000 km each way: too long for one day, both ways
    route = straight_route(1000)
    for s in route.segments:
        s.country = "PL"
    a, b = route.split(490)
    assert a.distance_km == pytest.approx(490) and a.distance_km + b.distance_km == pytest.approx(1000)
    assert b.segments[0].km0 == pytest.approx(0)
    trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00",
                                    "return_depart": "2026-12-16T08:00"},
                           "vehicles": [{"preset": "vw-id4-77", "home_tariff": 1.1}, {"preset": "generic-diesel"}]})
    for loc in (trip.origin, trip.destination):
        loc.lat, loc.lon, loc.name = 52.0, 21.0, "X"
    ctx = Ctx(trip, flat_weather(2.0, dt(2026, 12, 12, 8, tzinfo=tz)), Rates({"PLN": 1.0, "EUR": 4.25}))
    chargers = [Charger(f"DC{k}", "DC", 150, EnergyTariff(2.5), lat=52.0, lon=17.0 + k / 70, route_km=k)
                for k in range(100, 1000, 120)]
    info = RouteInfo("fastest", [route, route.reversed()], TollEstimate(), 0.0, [chargers, chargers], round_trip=True)
    p = Planner(Http())
    plans = [p._plan_ev(ctx, trip.vehicles[0], info, extras=False), p._plan_ice(ctx, trip.vehicles[1], info)]
    needed = nights_needed(trip, info, plans)
    assert [n.leg for n in needed] == [0, 1] and needed[0].reason in ("long", "both")

    async def hotels_along(_overpass, samples, sample_km, radius_m=3000):
        return [Hotel("node/9", "Halfway Inn", 52.0, 17.0 + 495 / 70, 495.0, 0.3,
                      charger=OsmCharger("node/8", "Inn charger", None, 52.0, 17.0 + 495 / 70, 11.0, False, 0, 0,
                                         None, None, False), charger_m=40.0)]

    async def tariff(*_args):
        return EnergyTariff(1.2), [], "estimate"

    monkeypatch.setattr(planner_mod, "hotels_along", hotels_along)
    monkeypatch.setattr(p.community, "charger_tariff", tariff)
    opt = await p._night_option(ctx, info, plans)
    assert opt is not None and len(opt.stops) == 2
    night = opt.stops[0]
    assert night.hotel.name == "Halfway Inn" and night.route_km == pytest.approx(495)
    assert night.depart.hour == 8 and night.depart.date() == dt(2026, 12, 13).date()
    ev = opt.plans[0]
    assert len(ev.night.legs) == 4 and ev.night.feasible
    assert ev.night.legs[0].distance_km == pytest.approx(500, abs=10)
    assert ev.night.legs[1].depart == night.depart
    # it charges overnight at the hotel and needs fewer stops on the way than driving through
    assert ev.night.stays[0].best.soc_departure_pct > ev.night.legs[0].end_level_pct
    assert ev.stops_night < ev.stops_base
    assert all(x.night.total_min < x.base.total_min + 60 for x in opt.plans)

    res = PlanResult(trip, {"fastest": info}, plans, {}, [], dt.now(tz), nights=[opt])
    text = render_text(res)
    assert "Nocleg po drodze?" in text and "Halfway Inn" in text and "do hotelu" in text
    d = to_dict(res)
    assert d["nights"][0]["stops"][0]["hotel"]["charger"]["power_kw"] == 11
    assert d["night_lines"] and d["night_note"]


def test_queues_at_peak_times():
    from datetime import datetime as dt
    from zoneinfo import ZoneInfo

    from joulney.engine.context import Ctx
    from joulney.engine.legs import simulate_ev_leg
    from joulney.engine.queues import bundled_holidays, peak, queue_minutes
    from joulney.models import Charger, EnergyTariff
    from joulney.providers.fx import Rates

    from .offline import flat_weather, straight_route

    tz = ZoneInfo("Europe/Warsaw")
    # Corpus Christi 2026 is a Thursday: Friday is a bridge day, Thu–Sun is a long weekend
    assert (dt(2026, 6, 4).date(), dt(2026, 6, 7).date()) in bundled_holidays().calendar("PL").long_weekends(2026)
    assert peak(dt(2026, 6, 3, 16, tzinfo=tz)) == (2, "before_long", "PL")
    assert peak(dt(2026, 6, 7, 15, tzinfo=tz)) == (2, "end_long", "PL")
    assert peak(dt(2026, 7, 10, 15, tzinfo=tz)) == (2, "summer_weekend", "PL")
    assert peak(dt(2026, 12, 11, 15, tzinfo=tz)) == (1, "friday", "PL")
    assert peak(dt(2026, 12, 9, 11, tzinfo=tz)) is None  # an ordinary Wednesday
    # a small motorway site queues longer than a big one or one away from the motorway
    assert queue_minutes(2, 2, True) > queue_minutes(2, 12, True) > queue_minutes(2, 12, False)

    trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-06-03T14:00"},
                           "vehicles": [{"preset": "tesla-model-y-lr"}]})
    ev = trip.vehicles[0]
    depart = dt(2026, 6, 3, 14, tzinfo=tz)
    ctx = Ctx(trip, flat_weather(20.0, depart), Rates({"PLN": 1.0}))
    small = Charger("Small MOP", "DC", 150, EnergyTariff(2.0), lat=52.0, lon=17.0 + 200 / 70, route_km=200,
                    stalls=2)
    big = Charger("Big hub", "DC", 150, EnergyTariff(2.1), lat=52.03, lon=17.0 + 210 / 70, route_km=210,
                  detour_km=2.0, stalls=12)
    leg = simulate_ev_leg(ctx, ev, straight_route(450), depart, 85.0, [small, big], 15.0)
    stop = leg.stops[0]
    assert stop.name == "Small MOP" and stop.queue is not None
    assert stop.queue.reason == "before_long" and stop.queue.motorway and stop.queue.stalls == 2
    assert stop.queue.quieter is not None and stop.queue.quieter.name == "Big hub"
    assert stop.queue.quieter.saves_min >= 10
    # the same trip on an ordinary day: no warning
    calm = dt(2026, 12, 9, 9, tzinfo=tz)
    leg = simulate_ev_leg(Ctx(trip, flat_weather(20.0, calm), Rates({"PLN": 1.0})), ev, straight_route(450), calm,
                          85.0, [small, big], 15.0)
    assert all(s.queue is None for s in leg.stops)


def test_hotels_with_a_charger_at_the_destination():
    import asyncio

    from joulney.planner import Planner, PlanResult, StayHotels
    from joulney.providers import hotels as hmod
    from joulney.providers.hotels import pair_hotels
    from joulney.report import Fmt, stay_hotel_lines, stay_hotel_note

    data = {"elements": [
        {"type": "node", "id": 1, "lat": 54.350, "lon": 18.650,
         "tags": {"tourism": "hotel", "name": "Hotel Nad Motławą", "addr:city": "Gdańsk"}},
        {"type": "node", "id": 2, "lat": 54.3505, "lon": 18.6505,
         "tags": {"amenity": "charging_station", "name": "GreenWay", "operator": "GreenWay",
                  "socket:type2:output": "22 kW"}},
        {"type": "node", "id": 3, "lat": 54.37, "lon": 18.63, "tags": {"tourism": "hotel", "name": "Bez ładowarki"}},
        {"type": "node", "id": 4, "lat": 54.60, "lon": 18.60, "tags": {"tourism": "hotel", "name": "Za daleko"}},
    ]}
    found = pair_hotels(data, [(54.352, 18.646)], [0.0], 5.0)
    assert {h.name for h in found} == {"Hotel Nad Motławą", "Bez ładowarki"}  # 'Za daleko' is ~28 km away

    class FakeOverpass:
        @staticmethod
        def corridor_boxes(samples, radius_m):
            return ["54.3,18.6,54.4,18.7"]

        async def query(self, q, ttl=0):
            return data

    near = asyncio.run(hmod.hotels_near(FakeOverpass(), 54.352, 18.646))
    assert [h.name for h in near] == ["Hotel Nad Motławą"] and near[0].charger.power_kw == 22

    trip = trip_from_dict({"trip": {"origin": "Wrocław", "destination": "Gdańsk", "depart": "2026-12-12T08:00",
                                    "return_depart": "2026-12-14T10:00"},
                           "vehicles": [{"preset": "tesla-model-y-lr"}]})
    res = PlanResult(trip, {}, [], {}, [], trip.depart, stay_hotels=[StayHotels(1, trip.destination, near)])
    f = Fmt("pl", trip.currency)
    lines = stay_hotel_lines(res, f)
    assert lines[0].startswith("Gdańsk") and "Hotel Nad Motławą (Gdańsk)" in lines[1] and "22 kW AC" in lines[1]
    assert "ładowarkę u celu" in stay_hotel_note(res, f)

    # which places count as a night: the destination of a trip that comes back on a later day, not the same day
    from joulney.engine.context import Ctx
    from joulney.providers.community import CommunityData
    from joulney.providers.fx import Rates

    from .offline import flat_weather

    p = Planner.__new__(Planner)
    p.progress = lambda *_: None
    p.overpass = FakeOverpass()
    p.community = CommunityData(None)
    rates = Rates({"PLN": 1.0, "EUR": 4.25})

    class Leg:
        def __init__(self, lat, lon):
            from joulney.models import Location
            self.destination = Location(lat=lat, lon=lon, name="Gdańsk")

    got = asyncio.run(p._stay_hotels(Ctx(trip, flat_weather(5.0, trip.depart), rates), [Leg(54.352, 18.646)]))
    assert [s.point for s in got] == [1] and got[0].hotels[0].name == "Hotel Nad Motławą"
    h = got[0].hotels[0]
    # the stay's dates (arrival day → return day), a rough price in the trip currency, links
    assert (h.checkin.isoformat(), h.checkout.isoformat(), h.nights) == ("2026-12-12", "2026-12-14", 2)
    assert h.price is not None and 100 < h.price[0] < h.price[1] < 1000  # zł per night
    assert "checkin=2026-12-12" in h.booking_url and "checkout=2026-12-14" in h.booking_url
    assert "Gda%C5%84sk" in h.booking_url and h.osm_url == "https://www.openstreetmap.org/node/1"
    text = stay_hotel_lines(PlanResult(trip, {}, [], {}, [], trip.depart, stay_hotels=got), f)[1]
    assert "za noc, 2 noce" in text and "(szacunek)" in text and "Booking 12–14.12: https://www.booking.com/" in text
    same_day = trip_from_dict({"trip": {"origin": "Wrocław", "destination": "Gdańsk", "depart": "2026-12-12T06:00",
                                        "return_depart": "2026-12-12T18:00"},
                               "vehicles": [{"preset": "tesla-model-y-lr"}]})
    assert asyncio.run(p._stay_hotels(Ctx(same_day, flat_weather(5.0, same_day.depart), rates),
                                      [Leg(54.352, 18.646)])) == []


def test_wind_from_the_forecast():
    from datetime import datetime as dt
    from zoneinfo import ZoneInfo

    from joulney.engine.context import Ctx
    from joulney.engine.legs import simulate_ice_leg
    from joulney.engine.physics import ev_segment_kwh, headwind_kmh
    from joulney.geo import bearing_deg
    from joulney.providers.fx import Rates
    from joulney.providers.routing import Segment
    from joulney.providers.weather import WeatherSample

    from .offline import flat_weather, straight_route

    assert round(bearing_deg(52, 17, 53, 17)) == 0 and round(bearing_deg(52, 17, 52, 18)) == 90
    east = Segment(0, 10, 300, 52, 17, highway=True, bearing=90.0)
    assert headwind_kmh(east, WeatherSample(5, 0, 20, 90)) == 20  # blowing from the east, driving east
    assert round(headwind_kmh(east, WeatherSample(5, 0, 20, 270))) == -20
    assert abs(headwind_kmh(east, WeatherSample(5, 0, 20, 0))) < 1e-9  # crosswind
    assert headwind_kmh(east, WeatherSample(5, 0, 20, None)) == 0  # no forecast (last year's weather)
    assert headwind_kmh(Segment(0, 10, 300, 52, 17), WeatherSample(5, 0, 20, 90)) == 0  # no bearing

    trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00"},
                           "vehicles": [{"preset": "vw-id4-77"}, {"preset": "generic-diesel"}]})
    ev, ice = trip.vehicles
    calm = ev_segment_kwh(ev, east, WeatherSample(5, 0, 0, 90), 130)
    head = ev_segment_kwh(ev, east, WeatherSample(5, 0, 25, 90), 130)
    tail = ev_segment_kwh(ev, east, WeatherSample(5, 0, 25, 270), 130)
    assert tail < calm < head and 0.10 < head / calm - 1 < 0.30  # 25 km/h headwind at motorway speed

    tz = ZoneInfo("Europe/Warsaw")
    depart = dt(2026, 12, 12, 8, tzinfo=tz)
    rates = Rates({"PLN": 1.0})
    route = straight_route(300)  # due east
    legs = {d: simulate_ice_leg(Ctx(trip, flat_weather(5.0, depart, 25.0, d), rates), ice, route, depart, 100.0)
            for d in (90.0, 270.0)}
    legs[None] = simulate_ice_leg(Ctx(trip, flat_weather(5.0, depart, 25.0, None), rates), ice, route, depart, 100.0)
    assert legs[90.0].energy_used > legs[None].energy_used > legs[270.0].energy_used
    assert legs[90.0].wind_energy > 0 > legs[270.0].wind_energy and legs[None].wind_energy == 0
    assert round(legs[90.0].headwind_kmh) == 25 and legs[None].headwind_kmh == 0


def test_chargers_near_the_destination():
    import asyncio

    from joulney.engine.context import Ctx
    from joulney.planner import Planner
    from joulney.providers.chargers import Overpass
    from joulney.providers.community import CommunityData
    from joulney.providers.fx import Rates
    from joulney.report import Fmt, dest_charging, render_text

    from .offline import fake_plan, flat_weather

    trip = trip_from_dict({"lang": "pl", "trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00",
                                                  "return_depart": "2026-12-13T10:00"},
                           "vehicles": [{"preset": "vw-id4-77"}]})
    res = asyncio.run(fake_plan(None, trip))
    ctx = Ctx(trip, flat_weather(-2.0, trip.depart), Rates({"PLN": 1.0, "EUR": 4.25}))
    stations = {"elements": [  # the destination of the fake route is at 52.0, 23.0
        {"type": "node", "id": 1, "lat": 52.003, "lon": 23.0,
         "tags": {"amenity": "charging_station", "name": "Post by the hotel", "socket:type2:output": "22 kW"}},
        {"type": "node", "id": 2, "lat": 52.05, "lon": 23.0,  # ~5.6 km: too far to walk
         "tags": {"amenity": "charging_station", "name": "Far away", "socket:type2:output": "22 kW"}},
    ]}
    p = Planner.__new__(Planner)
    p.progress = lambda *_: None
    p.overpass = Overpass(None)
    p.community = CommunityData(None)
    p.eipa = None
    p.subscription_data = None
    p.dest_found = asyncio.run(p._dest_candidates(ctx, res.routes, stations))
    opts = asyncio.run(p._dest_charging(ctx, res.routes, res.plans))
    assert [o.charger.name for o in opts] == ["Post by the hotel"]
    o = opts[0]
    assert o.charger.kind == "AC" and o.charger.power_kw == 22 and 300 < o.walk_m < 360
    base, alt = o.plans[0]
    # the fake way back has no charger within reach of what is left: only charging overnight makes it work
    assert not base.feasible and alt.feasible
    assert alt.stays[0].best.charger is not None and alt.stays[0].best.soc_departure_pct > 60
    res.dest_charging = opts
    dc = dest_charging(res, Fmt("pl", "PLN"))
    assert dc["best"] == "Najlepiej: Post by the hotel – Volkswagen ID.4 Pro 77 kWh dopiero z nią dojedzie."
    line = dc["options"][0]["lines"][0]
    assert "bez niej plan się nie domyka" in line and "podłącz sob" in line
    assert "Ładowanie u celu" in render_text(res)


def test_roaming_card_and_owned_subscription():
    """A card priced per country at every network (roaming) is advised; once the driver has it, the plan
    itself pays with it and every stop says so."""
    from datetime import datetime as dt
    from zoneinfo import ZoneInfo

    from joulney.engine.context import Ctx
    from joulney.models import Charger, EnergyTariff
    from joulney.planner import RouteInfo
    from joulney.providers.community import TollEstimate
    from joulney.providers.fx import Rates
    from joulney.report import Fmt, _leg_lines, subscription_lines

    from .offline import flat_weather, straight_route

    def trip_with(subs):
        trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00"},
                               "vehicles": [{"preset": "vw-id4-77", "home_tariff": 1.1, "subscriptions": subs}]})
        for loc in (trip.origin, trip.destination):
            loc.lat, loc.lon, loc.name = 52.0, 21.0, "X"
        return trip

    route = straight_route(420)
    for s in route.segments:
        s.country = "DE" if s.km0 >= 200 else "PL"
    chargers = [Charger(f"Other {k}", "DC", 150, EnergyTariff(0.70, "EUR"), operator="Other", lat=52.0,
                        lon=17.0 + k / 70, route_km=k) for k in (150, 280)]
    info = RouteInfo("fastest", [route], TollEstimate(), 0.0, [chargers])
    data = {"plans": [
        {"id": "card", "name": "Card", "networks": [], "monthly_fee": 0, "currency": "EUR",
         "roaming": {"DE": {"DC": 0.45}}},
        {"id": "vw-only", "name": "VW only", "networks": [], "monthly_fee": 0, "currency": "EUR",
         "brands": ["kia"], "roaming": {"*": {"DC": 0.10}}},
    ]}

    def plan(subs):
        trip = trip_with(subs)
        ctx = Ctx(trip, flat_weather(-2.0, dt(2026, 12, 12, 8, tzinfo=ZoneInfo("Europe/Warsaw"))),
                  Rates({"PLN": 1.0, "EUR": 4.25}))
        p = Planner(Http())
        p.subscription_data = data
        return p._plan_ev(ctx, trip.vehicles[0], info)

    base = plan([])
    assert [o.plan_id for o in base.subscriptions] == ["card"]  # the other is for another brand
    o = base.subscriptions[0]
    assert o.no_fee and o.saving > 0 and all(n == "Other 280" for n in o.stop_names)
    assert "bez opłaty miesięcznej" in subscription_lines(base, Fmt("pl", "PLN"))[0]

    mine = plan(["card"])
    assert not mine.subscriptions and mine.total_cost == pytest.approx(o.cost_with)
    de = [s for leg in mine.legs for s in leg.stops if s.country == "DE"]
    pl = [s for leg in mine.legs for s in leg.stops if s.country == "PL"]
    assert de and all(s.paid_with == "Card" for s in de) and all(s.paid_with is None for s in pl)
    text = "\n".join(_leg_lines(mine.outbound, mine, Fmt("pl", "PLN")))
    assert "z Card" in text
