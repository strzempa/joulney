"""Offline tests of data parsing (fixtures) and community data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from joulney.geo import decode_polyline
from joulney.providers.chargers import parse_element
from joulney.providers.community import CommunityData
from joulney.providers.fuel import parse_bulletin_xlsx

FIX = Path(__file__).parent / "fixtures"


def test_oil_bulletin_parse():
    fp = parse_bulletin_xlsx((FIX / "oil_bulletin_2026-11-30.xlsx").read_bytes())
    assert fp.as_of is not None and fp.as_of.isoformat() == "2026-11-30"
    pl95, exact = fp.price_eur("PL", "pb95")
    assert exact and 1.0 < pl95 < 2.0
    assert fp.price_eur("DE", "diesel")[0] > 1.5
    assert fp.price_eur("PL", "lpg")[0] < pl95
    ch, exact_ch = fp.price_eur("CH", "pb95")  # not in the bulletin -> EU average
    assert not exact_ch and ch == pytest.approx(fp.eu_average["pb95"])
    assert fp.price_eur("PL", "pb98")[0] > pl95


def test_polyline6():
    # Valhalla example: two points
    assert decode_polyline("_izlhA~rlgdF_{geC~ywl@", 6) == [(38.5, -120.2), (40.7, -120.95)]


def test_overpass_parse_supercharger():
    el = {"type": "node", "id": 1, "lat": 52.4, "lon": 16.9, "tags": {
        "amenity": "charging_station", "brand": "Tesla Supercharger", "operator": "Tesla",
        "name": "Poznan Supercharger", "socket:type2_combo": "6", "socket:type2_combo:output": "150 kW",
        "charge": "2,10 PLN/kWh"}}
    _, name, op, lat, lon, power, dc, _cap, price = parse_element(el)
    assert name == "Poznan Supercharger" and op == "Tesla" and dc and power == 150
    assert price == (2.10, "PLN")


async def test_community_tolls_and_tariffs_bundled():
    cd = CommunityData(http=None, base_url="")
    # 60 km of tolled A2 near Poznań
    chunks = [(52.35, 16.0 + i * 0.1, 10.0, ("A2",), "PL") for i in range(6)]
    est = await cd.tolls([chunks], {"PL", "DE", "CZ"})
    labels = [i.label for i in est.items]
    assert any("A2" in label for label in labels)
    a2 = next(i for i in est.items if "A2" in i.label)
    assert a2.amount == pytest.approx(138 * 60 / 255, rel=0.01)
    assert any(i.kind == "vignette" and i.country == "CZ" for i in est.items)
    # round trip: the section is paid in both directions, the vignette once
    full = [(52.35, 15.0 + i * 0.13, 10.0, ("A2",), "PL") for i in range(26)]
    both = await cd.tolls([full, full[::-1]], {"PL", "CZ"})
    a2 = next(i for i in both.items if "A2" in i.label)
    assert a2.amount == pytest.approx(2 * 138) and a2.passes == 2
    assert sum(i.kind == "vignette" for i in both.items) == 1
    tariff, _idle, conf = await cd.charger_tariff("Tesla", "PL", "DC", 250)
    assert tariff.currency == "PLN" and conf == "estimate"
    t2, _, _ = await cd.charger_tariff(None, "FR", "AC", 11)
    assert t2.currency == "EUR"


def test_fuel_snapshot_roundtrip():
    from joulney.providers.fuel import FuelPrices

    fp = parse_bulletin_xlsx((FIX / "oil_bulletin_2026-11-30.xlsx").read_bytes())
    back = FuelPrices.from_dict(json.loads(json.dumps(fp.to_dict())))
    assert back.as_of == fp.as_of
    assert back.price_eur("PL", "pb98") == fp.price_eur("PL", "pb98")
    assert back.price_eur("CH", "diesel") == fp.price_eur("CH", "diesel")


async def test_valhalla_countries_by_km():
    from joulney.models import Location
    from joulney.providers.routing import Route, Valhalla

    class FakeHttp:
        async def _cache_get(self, key, ttl):
            return None

        async def _cache_put(self, key, body):
            pass

        async def post_json(self, url, data=None, ttl=0, retries=0, json_body=None):
            assert url.endswith("/trace_attributes") and json_body["encoded_polyline"] == "abc"
            edges = [{"length": 50, "end_node": {"admin_index": 0}}, {"length": 50, "end_node": {"admin_index": 1}},
                     {"length": 100, "end_node": {"admin_index": 2}}]
            return {"admins": [{"country_code": "PL"}, {"country_code": "pl"}, {"country_code": "DE"}],
                    "edges": edges}

    loc = Location("x", 0, 0)
    route = Route("fastest", loc, loc, 400.0, 0, [], [], [], False, encoded_shape="abc")
    spans = await Valhalla(FakeHttp()).countries_by_km(route)  # type: ignore[arg-type]
    assert spans == [(0.0, "PL"), (200.0, "DE")]  # lengths scaled to the routed distance


async def test_valhalla_trace_gives_road_speed_limits():
    from joulney.engine.physics import road_speeds, segment_hours
    from joulney.models import Location
    from joulney.providers.routing import Route, Segment, Valhalla

    class FakeHttp:
        async def post_json(self, url, data=None, ttl=0, retries=0, json_body=None):
            assert "edge.speed_limit" in json_body["filters"]["attributes"]
            return {"admins": [{"country_code": "PL"}], "edges": [
                {"length": 5, "speed": 40, "speed_limit": 50, "road_class": "primary", "end_node": {"admin_index": 0}},
                {"length": 15, "speed": 101, "speed_limit": 140, "road_class": "motorway",
                 "end_node": {"admin_index": 0}},
                {"length": 10, "speed": 105, "speed_limit": "unlimited", "road_class": "motorway",
                 "end_node": {"admin_index": 0}}]}

    loc = Location("x", 0, 0)
    segs = [Segment(0, 10, 360, 0, 0), Segment(10, 20, 360, 0, 0), Segment(20, 30, 360, 0, 0)]
    route = Route("fastest", loc, loc, 30.0, 1080, [], [], segs, False, encoded_shape="abc")
    await Valhalla(FakeHttp()).countries_by_km(route)  # type: ignore[arg-type]
    assert segs[0].roads == ((5, 40.0, 50.0, False), (5, 101.0, 140.0, True))
    assert segs[2].roads[0][2] == float("inf")
    # the motorway is driven at the driver's limit (legal one if lower), minus a little for traffic
    assert road_speeds(segs[1], 130) == [(10, 130 * 0.95)]
    assert road_speeds(segs[2], 160) == [(10, 160 * 0.95)]
    assert road_speeds(segs[0], 130)[0] == (5, 40.0)
    assert segment_hours(segs[1], 110) > segment_hours(segs[1], 140)


async def test_overpass_merges_mirrors_and_ignores_slow_or_broken(monkeypatch):
    import asyncio

    from joulney.http import FetchError
    from joulney.providers import chargers

    monkeypatch.setattr(chargers, "MIRROR_DEADLINE_S", 0.2)
    monkeypatch.setattr(chargers, "ALL_FAILED_RETRY_DELAY_S", 0)
    el = lambda i: {"type": "node", "id": i, "lat": 52.0, "lon": 16.0, "tags": {}}  # noqa: E731

    class FakeHttp:
        async def _cache_get(self, key, ttl):
            return None

        async def _cache_put(self, key, body):
            pass

        async def post_json(self, url, data=None, ttl=0, retries=0, json_body=None, timeout_s=None):
            host = url.split("/")[2]
            if host == "a":
                return {"elements": [el(1), el(2)]}
            if host == "b":
                return {"elements": [el(2), el(3)]}  # overlaps with a, has one more
            if host == "c":
                return {"remark": "runtime error: timeout", "elements": []}
            if host == "d":
                raise FetchError("HTTP 502")
            await asyncio.sleep(5)  # e: hangs past the deadline
            return {"elements": [el(9)]}

    ov = chargers.Overpass(FakeHttp(), [f"https://{h}/api" for h in "abcde"])  # type: ignore[arg-type]
    data = await ov.query("x", ttl=0)
    assert sorted(e["id"] for e in data["elements"]) == [1, 2, 3] and data["mirrors"] == 2

    ov_dead = chargers.Overpass(FakeHttp(), ["https://d/api", "https://e/api"])  # type: ignore[arg-type]
    with pytest.raises(FetchError):
        await ov_dead.query("x", ttl=0)


async def test_overpass_reuses_merged_result():
    from joulney.providers import chargers

    class CachingHttp:
        def __init__(self):
            self.store, self.calls = {}, 0

        async def _cache_get(self, key, ttl):
            return self.store.get(key)

        async def _cache_put(self, key, body):
            self.store[key] = body

        async def post_json(self, url, data=None, ttl=0, retries=0, json_body=None, timeout_s=None):
            self.calls += 1
            return {"elements": [{"type": "node", "id": 1}]}

    http = CachingHttp()
    ov = chargers.Overpass(http, ["https://a/api", "https://b/api"])  # type: ignore[arg-type]
    first = await ov.query("x", ttl=3600)
    second = await ov.query("x", ttl=3600)
    assert first == second and http.calls == 2  # second query answered from the merged cache


def test_untagged_station_of_dc_network_is_kept_as_unknown_power_dc():
    from joulney.providers.chargers import parse_element

    el = {"type": "node", "id": 1, "lat": 51.6, "lon": 17.8,
          "tags": {"amenity": "charging_station", "operator": "GreenWay"}}
    _id, _name, _op, _lat, _lon, power, dc, _cap, _price = parse_element(el)
    assert dc and power is None
    city_post = {"type": "node", "id": 2, "lat": 51.6, "lon": 17.8,
                 "tags": {"amenity": "charging_station", "operator": "Gmina", "socket:type2": "2"}}
    assert parse_element(city_post)[6] is False


async def test_tesla_owner_tariff_from_community_data():
    from joulney.providers.community import CommunityData

    cd = CommunityData(None, "")
    brands, tariff = await cd.owner_tariff("Tesla", "PL", "DC", 250)
    general, _idle, _conf = await cd.charger_tariff("Tesla", "PL", "DC", 250)
    assert brands == ("tesla",) and tariff.price < general.price
    assert await cd.owner_tariff("GreenWay", "PL", "DC", 50) is None


def _eipa_raw():
    import json
    from pathlib import Path

    from joulney.providers import eipa

    d = Path(__file__).parent / "fixtures" / "eipa"
    return {name: json.loads((d / f"{name}.json").read_text("utf-8")) for name in eipa.FILES}


def test_eipa_snapshot_keeps_dc_stations_with_power_and_plain_kwh_price():
    from joulney.providers import eipa

    snap = eipa.build_snapshot(_eipa_raw())
    assert snap["schema"] == 1 and snap["generated"].startswith("2026-12-09")
    rows = [dict(zip(snap["fields"], r, strict=True)) for r in snap["stations"]]
    assert len(rows) == 1  # the AC-only town post and the gas station are left out
    st = rows[0]
    assert st["kw"] == 150 and st["points"] == 2 and st["operator"] == "Szybka Sieć"
    assert st["lat"] == 51.28 and st["city"] == "Kępno"  # station without coordinates uses its pool's
    assert st["price_kwh"] == 2.34  # median of 2.29 and 2.39; the night promo and per-minute price are skipped


def test_eipa_along_route_and_merge_with_osm():
    from joulney.providers import eipa
    from joulney.providers.chargers import OsmCharger

    stations = eipa.EipaStations.from_snapshot(eipa.build_snapshot(_eipa_raw()))
    samples = [(51.0 + i * 0.01, 17.99) for i in range(60)]
    sample_km = [i * 1.11 for i in range(60)]
    found = stations.along(samples, sample_km)
    assert len(found) == 1
    c = found[0]
    assert c.power_kw == 150 and not c.power_assumed and c.price_hint == (2.34, "PLN")
    assert 30 < c.route_km < 33 and c.detour_km < 0.1
    osm_same = OsmCharger("node/1", "Charging station", "SzybkaSieć", 51.2805, 17.9905, 50, True, 31, 0.1, None,
                          None, True)
    osm_other = OsmCharger("node/2", "Lidl", "Lidl", 51.1, 17.99, 50, True, 11, 0.0, None, None, True)
    merged = eipa.merge([osm_same, osm_other], found)
    assert [m.osm_id for m in merged] == ["node/2", c.osm_id]
    # a Supercharger in the same car park as a registered station of another network stays
    sc = OsmCharger("node/3", "Kępno Supercharger", "Tesla", 51.2806, 17.9904, 250, True, 31, 0.1, None, None, False)
    assert "node/3" in [m.osm_id for m in eipa.merge([sc], found)]
