import asyncio

import pytest

from joulney.config import ConfigError, trip_from_dict
from joulney.engine.context import ROOF_LOAD_MAX_KMH, Ctx
from joulney.engine.physics import SpeedCap, load_wheel_kwh, segment_hours
from joulney.http import Http
from joulney.planner import Planner, _towing_tolls
from joulney.providers.community import TollEstimate, TollItem
from joulney.providers.fx import Rates
from joulney.report import render_text, to_dict

from .offline import fake_plan, flat_weather, straight_route


def _trip(load=None, max_speed=130):
    t = {"origin": {"lat": 52.0, "lon": 17.0}, "destination": {"lat": 52.0, "lon": 23.0},
         "depart": "2026-12-12T08:00", "max_speed_kmh": max_speed}
    if load is not None:
        t["load"] = load
    return trip_from_dict({"lang": "pl", "currency": "PLN", "trip": t,
                           "vehicles": [{"preset": "tesla-model-y-lr"}, {"preset": "generic-diesel"}]})


def test_config_and_every_car_carries_the_load():
    trip = _trip({"kind": "caravan", "mass_kg": 1400})
    assert trip.load.towing and trip.load.kg == 1400 and trip.load.cda == 1.1
    assert all(v.extra_kg == 1400 and v.extra_cda_m2 == 1.1 for v in trip.vehicles)
    assert _trip("roof_box").load.kg == 20 and not _trip("roof_box").load.towing
    assert _trip("none").load is None and _trip().vehicles[0].extra_kg == 0
    with pytest.raises(ConfigError):
        _trip("piano")


def test_drag_and_rolling():
    # a caravan at 80 km/h: ~9 kWh/100 km of drag plus ~4 of rolling, at the wheels
    assert 12 < load_wheel_kwh(1.1, 1300, [(100, 80)], 0) < 15
    assert load_wheel_kwh(0.12, 20, [(100, 130)], 20) > load_wheel_kwh(0.12, 20, [(100, 130)], 0)


def test_speed_caps():
    seg = straight_route(10).segments[0]  # a Polish motorway
    trailer = Ctx(_trip("trailer"), flat_weather(10, _trip().depart), Rates({"PLN": 1.0}))
    assert isinstance(trailer.cap, SpeedCap) and segment_hours(seg, trailer.cap) == pytest.approx(10 / 80)
    assert trailer.charge_overhead_min > Ctx(_trip(), trailer.weather, trailer.rates).charge_overhead_min
    assert Ctx(_trip("roof_bikes", 150), trailer.weather, trailer.rates).cap == ROOF_LOAD_MAX_KMH


def test_plan_report_and_json():
    trip, bare = _trip({"kind": "caravan"}), _trip()
    res = asyncio.run(fake_plan(Planner(Http()), trip))
    base = asyncio.run(fake_plan(Planner(Http()), bare))
    for p, q in zip(res.plans, base.plans, strict=True):
        assert p.legs[0].load_energy > 0.4 * (p.legs[0].energy_used - p.legs[0].load_energy)
        assert p.legs[0].drive_min > q.legs[0].drive_min  # 80 km/h instead of 120
    text = render_text(res)
    assert "Przyczepa kempingowa (1300 kg)" in text and "Polska 80/70 km/h" in text and "pole O.1" in text
    d = to_dict(res)
    assert d["load"]["towing"] and d["load_lines"] and d["plans"][0]["legs"][0]["load_energy"] > 0


def test_trailer_tolls():
    est = TollEstimate([TollItem("CH", "Vignette", 40.0, "CHF", kind="vignette"),
                        TollItem("HU", "e-matrica", 5150.0, "HUF", kind="vignette"),
                        TollItem("FR", "A6", 30.0, "EUR")], ["toll_unknown:HR:120"])
    _towing_tolls(_trip("trailer"), est)
    assert [i.label for i in est.items if i.country == "CH"] == ["Vignette", "Vignette (przyczepa)"]
    assert "tow_vignette:HU" in est.warnings and "tow_toll_class:FR,HR" in est.warnings
