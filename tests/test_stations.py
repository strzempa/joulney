from datetime import datetime
from zoneinfo import ZoneInfo

from joulney.config import trip_from_dict
from joulney.engine.context import Ctx
from joulney.engine.stations import EXIT_MIN, detour_min
from joulney.http import Http
from joulney.planner import Planner, PlanResult, RouteInfo
from joulney.providers.community import TollEstimate
from joulney.providers.fx import Rates
from joulney.providers.stations import FuelStation, along, parse_econtrol, parse_prix_carburants
from joulney.report import render_text, to_dict

from .offline import flat_weather, straight_route

TZ = ZoneInfo("Europe/Warsaw")


def test_austrian_stations_and_opening_hours():
    rows = [{"id": 1, "name": "OMV Graz", "location": {"address": "Wiener Straße 1", "city": "Graz",
                                                        "latitude": 47.07, "longitude": 15.44},
             "openingHours": [{"day": d, "from": "06:00", "to": "22:00"} for d in ("MO", "DI", "MI", "DO", "FR")],
             "prices": [{"fuelType": "DIE", "amount": 1.689}]},
            {"id": 2, "name": "BP", "location": {"latitude": 47.0, "longitude": 15.4}, "prices": []}]
    st = parse_econtrol(rows, "diesel")
    assert len(st) == 1 and st[0].prices == {"diesel": 1.689} and st[0].label == "OMV Graz, Wiener Straße 1"
    assert st[0].open_at(datetime(2026, 12, 11, 12, 0)) and not st[0].open_at(datetime(2026, 12, 12, 12, 0))
    assert not st[0].open_at(datetime(2026, 12, 11, 23, 0))


def test_french_stations_e10_hours_and_old_prices():
    now = datetime(2026, 12, 11, 9, 0)
    rows = [{"id": 7, "pop": "A", "adresse": "AIRE DE BEAUNE", "ville": "MERCEUIL", "geom": {"lat": 47.0, "lon": 4.8},
             "horaires_automate_24_24": "Non", "horaires_jour": "Lundi07.00-21.00, Samedi08.00-12.00",
             "sp95_prix": 1.98, "sp95_maj": "2026-12-10T07:00:00+00:00",
             "e10_prix": 1.91, "e10_maj": "2026-12-10T07:00:00+00:00",
             "gazole_prix": 1.70, "gazole_maj": "2026-10-01T07:00:00+00:00"}]
    st = parse_prix_carburants(rows, now)[0]
    assert st.prices == {"pb95": 1.91} and st.e10 and st.on_motorway  # the old diesel price is left out
    assert st.open_at(datetime(2026, 12, 12, 9, 0)) and not st.open_at(datetime(2026, 12, 13, 9, 0))


def test_detour():
    st = FuelStation("x", "", "", "", "FR", 0, 0, {}, on_motorway=True, off_km=0.2)
    assert detour_min(st, highway=True) == 0 and detour_min(st, highway=False) is None
    town = FuelStation("y", "", "", "", "FR", 0, 0, {}, on_motorway=False, off_km=1.0)
    assert detour_min(town, highway=True) > EXIT_MIN and detour_min(town, highway=False) > 0
    town.off_km = 5
    assert detour_min(town, highway=True) is None


def test_refuelling_at_a_station():
    trip = trip_from_dict({"lang": "pl", "currency": "PLN",
                           "trip": {"origin": {"lat": 52.0, "lon": 17.0}, "destination": {"lat": 52.0, "lon": 23.0},
                                    "depart": "2026-12-12T08:00"},
                           "vehicles": [{"preset": "generic-diesel", "start_fuel_pct": 25}]})
    ctx = Ctx(trip, flat_weather(5.0, trip.depart), Rates({"PLN": 1.0, "EUR": 4.25}))
    route = straight_route(420)
    def station(i, km, off, price, motorway):
        return FuelStation(f"t:{i}", f"Stacja {i}", "", "", "PL", 52.0 + off / 111, 17.0 + km / 70,
                           {"diesel": price}, on_motorway=motorway)
    sts = [station(1, 60, 0.0, 1.40, True), station(2, 62, 2.5, 1.39, False), station(3, 300, 0.0, 1.60, True)]
    samples = [(52.0, 17.0 + k / 70) for k in range(0, 421)]
    route.fuel_stations = along(sts, samples, [float(k) for k in range(0, 421)], 3.0)
    info = RouteInfo("fastest", [route], TollEstimate(), 0.0, [[]], round_trip=False)
    plan = Planner(Http())._plan_ice(ctx, trip.vehicles[0], info)
    stop = plan.legs[0].stops[0]
    # the station on the road wins: a cent less a litre does not pay for 15 minutes off the motorway
    assert stop.station is not None and stop.station.station.id == "t:1" and stop.price_confidence == "station"
    assert stop.unit_price == 1.40 * 4.25 and stop.minutes > 0
    assert [c.station.id for c, _ in stop.alternatives] == ["t:2"]
    res = PlanResult(trip, {"fastest": info}, [plan], {"fuel_stations": "test"}, [], datetime.now(TZ))
    text = render_text(res)
    assert "tankowanie: Stacja 1" in text and "inne w pobliżu: Stacja 2" in text and "są z dziś" in text
    d = to_dict(res)["plans"][0]["legs"][0]["stops"][0]
    assert d["station"]["id"] == "t:1" and d["alternatives"][0]["id"] == "t:2"
    # 20 cents a litre less is worth the detour
    route.fuel_stations[1].prices["diesel"] = 1.20
    stop = Planner(Http())._plan_ice(ctx, trip.vehicles[0], info).legs[0].stops[0]
    assert stop.station.station.id == "t:2" and stop.station.extra_min > EXIT_MIN

