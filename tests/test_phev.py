import asyncio
from datetime import datetime

import pytest

from joulney.config import ConfigError, trip_from_dict, vehicle_from
from joulney.engine.phev import PSeg, allocate, spend
from joulney.models import PHEVProfile
from joulney.report import render_text, to_dict

from .offline import fake_plan

T0 = datetime(2026, 12, 12, 8, 0)


def _seg(i: int, kmh: float, litres: float, kwh: float, elig: float = 1.0) -> PSeg:
    return PSeg(0, i, i * 10.0, 10.0, litres, kwh * elig, elig, T0, f"r{i}", "PL", kmh)


def test_phev_from_preset_and_charging_options():
    v = vehicle_from({"preset": "vw-golf-ehybrid", "charging": ["home", "route_dc"]}, "PLN")
    assert isinstance(v, PHEVProfile) and v.kind == "phev" and v.dc_max_kw == 40 and v.battery_kwh == 19.7
    assert v.ev_view().battery_kwh == 19.7 and v.charging == ["home", "route_dc"]
    with pytest.raises(ConfigError):
        vehicle_from({"preset": "generic-phev", "charging": ["hotel"]}, "PLN")


def test_battery_goes_where_it_saves_the_most():
    # 3 fast stretches, then town at the end: the town (more fuel saved per kWh) gets the battery first
    segs = [_seg(i, 120, 0.7, 2.4) for i in range(3)] + [_seg(3 + i, 40, 0.6, 1.4) for i in range(3)]
    on, fr, left = allocate(segs, 5.0)
    assert fr[3:] == [1.0, 1.0, 1.0]
    assert fr[:3] == [pytest.approx(0.8 / 2.4), 0.0, 0.0] and left == pytest.approx(0)  # what is left: from km 0
    # driving on electricity from the start would spend it on the motorway
    nf, _ = spend(segs, [True] * len(segs), 5.0)
    assert nf[0] == 1.0 and nf[3] == 0
    # above the electric top speed the engine runs anyway – nothing to spend there
    fast = [_seg(i, 150, 0.9, 3.0, elig=0.0) for i in range(3)]
    on, fr, left = allocate(fast, 5.0)
    assert sum(fr) == 0 and left == 5.0


def _trip(charging: list[str], hotel_price: float | None) -> dict:
    d = {"lang": "pl", "trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00",
                                 "return_depart": "2026-12-13T10:00"},
         "vehicles": [{"preset": "vw-golf-ehybrid", "charging": charging, "home_tariff": 1.0}]}
    if hotel_price is not None:
        d["stay"] = {"chargers": [{"name": "Hotel wallbox", "kind": "AC", "power_kw": 11,
                                   "price_per_kwh": hotel_price, "currency": "PLN"}]}
    return d


def test_plugin_hybrid_plan():
    res = asyncio.run(fake_plan(None, trip_from_dict(_trip(["home", "dest_ac", "route_dc"], 0.6))))
    p = res.plans[0]
    ph = p.phev
    assert ph is not None
    out, back = p.legs
    # full from home, empty on arrival; charged overnight at the hotel, empty again at home
    assert out.phev.soc_start_pct == 100 and out.phev.soc_end_pct < 1 and out.phev.ev_km > 50
    assert p.stays[0] is not None and p.stays[0].best.charger is not None
    assert back.phev.soc_start_pct > 95 and ph.kwh_stays > 15 and ph.kwh_home > 15
    # DC on the way at 2.50 zł/kWh does not beat fuel at ~7.4 zł/l with a 20 kWh battery
    assert ph.kwh_route == 0 and "route_dc" in ph.not_worth
    by = {"+".join(how): q for how, q in ph.options}
    assert by["home+dest_ac+route_dc"] is p
    assert by[""].total_cost > by["home"].total_cost > p.total_cost  # each kind of charging pays here
    assert by[""].phev.ev_km == 0 and by[""].phev.litres > ph.litres
    text = render_text(res)
    assert "Hybryda plug-in" in text and "Ładuj na „Hotel wallbox”" in text and "bez ładowania" in text
    d = to_dict(res)["plans"][0]
    assert d["phev"]["ev_km"] > 100 and d["legs"][0]["phev"]["modes"][0]["mode"] == "ev"


def test_expensive_destination_charging_is_left_out():
    res = asyncio.run(fake_plan(None, trip_from_dict(_trip(["home", "dest_ac"], 4.0))))
    ph = res.plans[0].phev
    assert ph is not None and ph.kwh_stays == 0 and "dest" in ph.not_worth
    assert "Ładowanie u celu się tu nie opłaca" in render_text(res)
