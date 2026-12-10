import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

from joulney.config import trip_from_dict
from joulney.engine.context import Ctx
from joulney.engine.stations import EXIT_MIN, detour_min
from joulney.http import BaseHttp, FetchError, Http
from joulney.planner import Planner, PlanResult, RouteInfo
from joulney.providers.community import TollEstimate
from joulney.providers.fx import Rates
from joulney.providers.stations import (
    FuelStation,
    FuelStationPrices,
    along,
    from_rows,
    parse_econtrol,
    parse_mimit,
    parse_prix_carburants,
    parse_tankerkoenig,
    snapshot_rows,
)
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
    assert "tankowanie: Stacja 1" in text and "inne w pobliżu: Stacja 2" in text and "ostatnie zgłoszone" in text
    d = to_dict(res)["plans"][0]["legs"][0]["stops"][0]
    assert d["station"]["id"] == "t:1" and d["alternatives"][0]["id"] == "t:2"
    # 20 cents a litre less is worth the detour
    route.fuel_stations[1].prices["diesel"] = 1.20
    stop = Planner(Http())._plan_ice(ctx, trip.vehicles[0], info).legs[0].stops[0]
    assert stop.station.station.id == "t:2" and stop.station.extra_min > EXIT_MIN



IT_PRICES = """Estrazione del 2026-12-09
idImpianto|descCarburante|prezzo|isSelf|dtComu
1|Benzina|2.10|0|08/12/2026 07:00:00
1|Benzina|1.90|1|08/12/2026 07:00:00
1|Gasolio|2.00|1|01/10/2026 07:00:00
2|Gasolio|1.95|1|08/12/2026 07:00:00
3|Metano|1.50|0|08/12/2026 07:00:00
"""
IT_REGISTRY = """Estrazione del 2026-12-09
idImpianto|Gestore|Bandiera|Tipo Impianto|Nome Impianto|Indirizzo|Comune|Provincia|Latitudine|Longitudine
1|ENI SPA|Agip Eni|Autostradale|AREA DI SERVIZIO | NORD|A1 KM 10 40100|BOLOGNA|BO|44.5|11.3
2|ROSSI SRL|Pompe Bianche|Stradale|ROSSI|VIA EMILIA 5|MODENA|MO|44.6|10.9
3|X|Q8|Stradale|X|VIA X|PARMA|PR|44.8|10.3
"""


def test_italian_files():
    st = {s.id: s for s in parse_mimit(IT_PRICES, IT_REGISTRY, datetime(2026, 12, 11, 9))}
    assert set(st) == {"it:1", "it:2"}  # 3 sells only methane
    a, b = st["it:1"], st["it:2"]
    assert a.prices == {"pb95": 1.90} and a.on_motorway and a.address == "A1 Km 10" and a.lat == 44.5
    assert b.name == "" and b.prices == {"diesel": 1.95} and b.on_motorway is False
    rows = snapshot_rows(list(st.values()))
    assert set(rows) == {"44_11", "44_10"}
    back = from_rows(rows["44_11"], "IT", "MIMIT")[0]
    assert back.prices == a.prices and back.on_motorway and back.label == "Agip Eni, A1 Km 10, Bologna"


def test_german_stations():
    data = {"ok": True, "stations": [
        {"id": "a", "name": "Autobahntankstelle Fürholzen Ost", "brand": "Aral", "street": "A9", "place": "Neufahrn",
         "lat": 48.3, "lng": 11.6, "e5": 1.89, "e10": 1.83, "diesel": 1.75},
        {"id": "b", "name": "Star", "brand": "STAR", "street": "HAUPTSTR.", "houseNumber": "1", "place": "MÜNCHEN",
         "lat": 48.1, "lng": 11.5, "e5": 1.79, "e10": False, "diesel": None}]}
    a, b = parse_tankerkoenig(data)
    assert a.prices == {"pb95": 1.83, "diesel": 1.75} and a.e10 and a.on_motorway
    assert b.prices == {"pb95": 1.79} and not b.e10 and b.on_motorway is None and b.address == "Hauptstr. 1"


class _Http(BaseHttp):
    def __init__(self, answers):
        super().__init__()
        self.answers, self.urls = answers, []

    async def get_json(self, url, params=None, ttl=3600):
        self.urls.append(url)
        if url not in self.answers:
            raise FetchError("404")
        return self.answers[url]


def test_italy_from_tiles_and_germany_without_a_key():
    run = [(44.5, 11.30), (44.5, 11.35)]
    http = _Http({"s/it/index.json": {"date": "2026-12-09", "tiles": ["44_11", "44_10"]},
                  "s/it/44_11.json": {"stations": [["it:1", "Eni", "A1", "Bologna", 44.5, 11.31, True,
                                                    {"diesel": 1.9}]]}})
    res = asyncio.run(FuelStationPrices(http, "s/").along({"IT": [run], "DE": [run]}, {"diesel"},
                                                           datetime(2026, 12, 11)))
    assert [s.id for s in res.stations] == ["it:1"] and res.sources == ["MIMIT (IT, 2026-12-09)"]
    assert res.no_key == ["DE"] and "s/it/44_10.json" not in http.urls  # only the tiles the road touches
    res = asyncio.run(FuelStationPrices(_Http({}), "s/").along({"IT": [run]}, {"diesel"}, datetime(2026, 12, 11)))
    assert res.failed == ["IT"]
