"""Offline tests of the engine: tariffs, idle fees, charging, legs and the destination decision."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from joulney.config import vehicle_from
from joulney.engine.charging import simulate_charge
from joulney.engine.context import Ctx
from joulney.engine.legs import simulate_ev_leg, simulate_ice_leg
from joulney.engine.stay import plan_stay
from joulney.models import Charger, EnergyTariff, IdleFeeRule, Location, Stay, TimeWindow, Trip
from joulney.providers.fx import Rates
from joulney.providers.routing import Route, Segment
from joulney.providers.weather import WeatherGrid, WeatherSample

TZ = ZoneInfo("Europe/Warsaw")


def at(day: int, h: int, m: int = 0) -> datetime:
    return datetime(2026, 12, day, h, m, tzinfo=TZ)  # 2026-12-12 is a Saturday


def flat_weather(temp: float) -> WeatherGrid:
    t0 = datetime(2026, 12, 10, tzinfo=ZoneInfo("UTC"))
    hours = [t0 + timedelta(hours=i) for i in range(24 * 7)]
    return WeatherGrid([(52.0, 17.0)], [hours], [[WeatherSample(temp, 0.0, 10.0) for _ in hours]])


def straight_route(km: float, speed: float = 120.0, chunk: float = 10.0) -> Route:
    segs, x = [], 0.0
    while x < km - 1e-9:
        L = min(chunk, km - x)
        segs.append(Segment(km0=x, km1=x + L, duration_s=L / speed * 3600, lat=52.0, lon=17.0 + x / 70,
                            highway=True, country="PL"))
        x += L
    shape = [(52.0, 17.0), (52.0, 17.0 + km / 70)]
    o, d = Location(lat=52.0, lon=17.0, name="A"), Location(lat=52.0, lon=17.0 + km / 70, name="B")
    return Route("fastest", o, d, km, km / speed * 3600, shape, [0.0, km], segs, False, ["PL"])


def ctx_for(vehicles, temp=0.0) -> Ctx:
    trip = Trip(Location(lat=52, lon=17), Location(lat=52, lon=18), at(12, 8), vehicles)
    return Ctx(trip, flat_weather(temp), Rates({"PLN": 1.0, "EUR": 4.25}))


EV = vehicle_from({"preset": "tesla-model-y-lr", "home_tariff": 1.0}, "PLN")
ICE = vehicle_from({"preset": "generic-petrol", "home_fuel_price": 6.0}, "PLN")


def test_time_window_overnight_and_days():
    w = TimeWindow.parse("22:00-06:00", "mon-fri")
    assert w.contains(at(11, 23))  # Fri 23:00
    assert w.contains(at(12, 5))  # Sat 05:00 – window started Friday
    assert not w.contains(at(12, 23))  # Sat 23:00
    assert not w.contains(at(14, 12))


def test_tariff_windows():
    t = EnergyTariff(1.2, windows=[(TimeWindow.parse("22:00-06:00"), 0.6)])
    assert t.price_at(at(12, 23)) == 0.6
    assert t.price_at(at(12, 12)) == 1.2
    assert t.cheapest_price() == 0.6


def test_idle_fee_session_start_with_free_night_matches_vision_example():
    """17:00 → 09:00, billing 60 min after session start, free 22–07 ⇒ billed 18–22 and 07–09 (6 h)."""
    rule = IdleFeeRule("session_start", 60, 0.10, [TimeWindow.parse("22:00-07:00")])
    plug, done, unplug = at(12, 17), at(12, 18, 30), at(13, 9)
    intervals = rule.billed_intervals(plug, done, unplug)
    assert [(a.hour, b.hour) for a, b in intervals] == [(18, 22), (7, 9)]
    assert rule.fee(plug, done, unplug) == pytest.approx(360 * 0.10)


def test_idle_fee_charge_complete_and_cap():
    rule = IdleFeeRule("charge_complete", 15, 1.0, cap=20)
    assert rule.fee(at(12, 10), at(12, 11), at(12, 11, 30)) == pytest.approx(15)
    assert rule.fee(at(12, 10), at(12, 11), at(12, 13)) == pytest.approx(20)


def test_dc_charging_slower_when_cold_and_above_80():
    ch = Charger("HPC", "DC", 250, EnergyTariff(2.0))
    warm = simulate_charge(EV, ch, at(12, 10), 10, 80, battery_temp_c=25, ambient_c=10)
    cold = simulate_charge(EV, ch, at(12, 10), 10, 80, battery_temp_c=0, ambient_c=0)
    top = simulate_charge(EV, ch, at(12, 10), 80, 100, battery_temp_c=25, ambient_c=10)
    assert cold.minutes > warm.minutes * 1.3
    assert top.minutes / 20 > warm.minutes / 70 * 2  # minutes per % much worse above 80 %
    assert warm.energy_cost == pytest.approx(warm.kwh_grid * 2.0)


def test_ev_leg_no_stop_when_range_suffices():
    ctx = ctx_for([EV], temp=15)
    leg = simulate_ev_leg(ctx, EV, straight_route(150), at(12, 8), 100, [], 15)
    assert leg.stops == [] and leg.feasible
    assert 55 < leg.end_level_pct < 75  # ~20 kWh/100 km at 120 km/h, 15°C


def test_ev_leg_charges_only_what_is_needed_on_last_stop():
    ctx = ctx_for([EV], temp=0)
    chargers = [Charger(f"DC{k}", "DC", 150, EnergyTariff(2.5), lat=52, lon=17, route_km=k) for k in (150, 250, 350)]
    leg = simulate_ev_leg(ctx, EV, straight_route(450), at(12, 8), 100, chargers, arrival_target_pct=15)
    assert leg.feasible and len(leg.stops) == 1
    stop = leg.stops[0]
    assert stop.last_before_destination
    assert stop.level_out_pct < 80  # not wasting time on the slow top end
    assert leg.end_level_pct == pytest.approx(15, abs=3)


def test_ev_cold_uses_more_energy():
    warm = simulate_ev_leg(ctx_for([EV], 20), EV, straight_route(200), at(12, 8), 100, [], 10)
    cold = simulate_ev_leg(ctx_for([EV], -10), EV, straight_route(200), at(12, 8), 100, [], 10)
    assert cold.energy_used > warm.energy_used * 1.15


def test_ice_refuels_when_needed():
    ctx = ctx_for([ICE], temp=5)
    leg = simulate_ice_leg(ctx, ICE, straight_route(900), at(12, 8), 100)
    assert len(leg.stops) == 1 and leg.stops[0].kind == "refuel"
    assert leg.min_level_pct >= ICE.reserve_pct - 3


def test_stay_avoids_idle_fee_trap():
    """Arrive 17:00, leave 09:00. Plugging in at arrival costs blocking fees; plugging at 22:00 does not."""
    ev = vehicle_from({"preset": "tesla-model-y-lr", "home_tariff": 1.0}, "PLN")
    trap = IdleFeeRule("session_start", 60, 0.10, [TimeWindow.parse("22:00-07:00")])
    post = Charger("City post", "AC", 11, EnergyTariff(0.59, "EUR"), idle_fees=[trap])
    stay = Stay(chargers=[post], awake_from=datetime.min.time().replace(hour=7),
                awake_until=datetime.min.time().replace(hour=23))
    ctx = ctx_for([ev], temp=-5)

    def followup(soc: float):
        need = 50.0
        return (0.0 if soc >= need else (need - soc) * 0.75 * 2.5), 0.0, True  # DC top-up if short

    res = plan_stay(ctx, ev, stay, 52, 17, at(12, 17), at(13, 9), 30, followup)
    naive = res.naive_by_charger["City post"]
    assert naive.idle_fee > 100  # ~6 h × 0.10 EUR/min ≈ 153 PLN
    assert res.best.idle_fee < 1
    if res.best.charger is not None:
        assert res.best.plug_in.hour >= 22 or res.best.unplug <= at(12, 18)
    assert res.drain.cold_capacity_pct > 0


def test_stay_sentry_drain():
    ev = vehicle_from({"preset": "tesla-model-y-lr"}, "PLN")
    from joulney.engine.stay import estimate_drain

    d = estimate_drain(ctx_for([ev], -5), ev, Stay(sentry=True), 52, 17, at(12, 18), at(13, 8))
    assert d.total_with_sentry > d.total_no_sentry * 5
    assert d.sentry_pct == pytest.approx(100 * 0.25 * 14 / 75, rel=0.01)


def test_ev_leg_no_micro_hop_between_neighbouring_chargers():
    """Review case: 64% → 80% at km 129, then 79% → 100% at a 50 kW charger 3 km later. One stop is enough."""
    ctx = ctx_for([EV], temp=-1)
    chargers = [
        Charger("Fast", "DC", 150, EnergyTariff(2.59), lat=52, lon=17, route_km=129),
        Charger("Slow next door", "DC", 50, EnergyTariff(2.59), lat=52, lon=17, route_km=132),
        Charger("Fast later", "DC", 150, EnergyTariff(2.59), lat=52, lon=17, route_km=300),
    ]
    leg = simulate_ev_leg(ctx, EV, straight_route(430), at(12, 8), 100, chargers, arrival_target_pct=15)
    assert leg.feasible
    assert [s.name for s in leg.stops if s.name == "Slow next door"] == []
    kms = [s.route_km for s in leg.stops]
    assert all(b - a > 20 for a, b in zip(kms, kms[1:], strict=False))


def test_ev_leg_prefers_fast_charger_over_slow_one():
    ctx = ctx_for([EV], temp=0)
    chargers = [Charger("Lidl", "DC", 50, EnergyTariff(2.40), lat=52, lon=17, route_km=220),
                Charger("HPC", "DC", 250, EnergyTariff(2.69), lat=52, lon=17, route_km=240)]
    leg = simulate_ev_leg(ctx, EV, straight_route(450), at(12, 8), 100, chargers, arrival_target_pct=15)
    assert [s.name for s in leg.stops] == ["HPC"]


def test_owner_price_applies_only_to_matching_brand():
    owner = EnergyTariff(1.79)
    sc = Charger("Supercharger", "DC", 250, EnergyTariff(2.60), owner_brands=("tesla",), owner_tariff=owner)
    assert EV.brand == "tesla"
    assert sc.for_brand(EV.brand).tariff is owner
    assert sc.for_brand("hyundai").tariff.price == 2.60


def test_supercharger_only_and_fallback():
    tesla = vehicle_from({"preset": "tesla-model-y-lr", "home_tariff": 1.0, "charging_networks": ["tesla"]}, "PLN")
    ctx = ctx_for([tesla], temp=0)
    sc = Charger("Supercharger", "DC", 250, EnergyTariff(1.79), operator="Tesla", lat=52, lon=17, route_km=260)
    other = Charger("HPC", "DC", 350, EnergyTariff(2.69), operator="Ionity", lat=52, lon=17, route_km=230)
    leg = simulate_ev_leg(ctx, tesla, straight_route(450), at(12, 8), 100, [other, sc], arrival_target_pct=15)
    assert [s.name for s in leg.stops] == ["Supercharger"] and "networks_fallback" not in leg.warnings

    # no Supercharger within range: use the others and say so
    far_sc = Charger("Supercharger", "DC", 250, EnergyTariff(1.79), operator="Tesla", lat=52, lon=17, route_km=440)
    leg = simulate_ev_leg(ctx, tesla, straight_route(700), at(12, 8), 100, [other, far_sc], arrival_target_pct=15)
    assert leg.feasible and "networks_fallback" in leg.warnings
    assert "HPC" in [s.name for s in leg.stops]


def test_ice_average_consumption_and_fuel():
    from joulney.config import ConfigError

    car = vehicle_from({"preset": "generic-diesel", "avg_consumption_l_100km": 8.0, "tank_l": 70}, "PLN")
    assert car.fuel == "diesel" and car.tank_l == 70
    assert car.consumption[110] == pytest.approx(8.0)
    assert car.consumption[150] > car.consumption[130] > 8.0  # faster still burns more
    pb98 = vehicle_from({"preset": "generic-petrol", "fuel": "pb98"}, "PLN")
    assert pb98.fuel == "pb98"
    with pytest.raises(ConfigError):
        vehicle_from({"preset": "generic-petrol", "fuel": "kerosene"}, "PLN")
