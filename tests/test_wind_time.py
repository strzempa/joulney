"""A departure time with less headwind."""

from datetime import datetime as dt
from datetime import timedelta
from zoneinfo import ZoneInfo

from joulney.config import trip_from_dict
from joulney.engine.context import Ctx
from joulney.engine.wind_time import best_departure
from joulney.providers.fx import Rates
from joulney.providers.weather import WeatherGrid, WeatherSample

from .offline import straight_route

TZ = ZoneInfo("Europe/Warsaw")


def _windy_morning(start: dt) -> WeatherGrid:
    """45 km/h from the east (head-on for a route heading east) until 11:00, then nearly calm."""
    t0 = start.astimezone(ZoneInfo("UTC")).replace(minute=0) - timedelta(hours=6)
    hours = [t0 + timedelta(hours=i) for i in range(48)]
    vals = [WeatherSample(5.0, 0.0, 45.0 if h.astimezone(TZ).hour < 11 else 5.0, 90.0) for h in hours]
    return WeatherGrid([(52.0, 17.0)], [hours], [vals])


def _ctx(depart: dt) -> tuple[Ctx, object]:
    trip = trip_from_dict({"trip": {"origin": "A", "destination": "B", "depart": depart.strftime("%Y-%m-%dT%H:%M")},
                           "vehicles": [{"preset": "tesla-model-y-lr"}]})
    return Ctx(trip, _windy_morning(depart), Rates({"PLN": 1.0})), trip.vehicles[0]


def test_a_later_start_misses_the_morning_headwind():
    depart = dt(2026, 12, 14, 7, 0, tzinfo=TZ)
    ctx, ev = _ctx(depart)
    wt = best_departure(ctx, "fastest", 0, straight_route(300), depart, [(ev, 60.0, 2.5)],
                        now=dt(2026, 12, 13, 20, 0, tzinfo=TZ))
    assert wt is not None and wt.better == depart + timedelta(hours=4)
    assert wt.head_kmh > 40 and wt.better_head_kmh < 10
    item = wt.items[0]
    assert item.unit == "kWh" and item.saved > 3 and abs(item.value - item.saved * 2.5) < 1e-6


def test_no_hint_before_now_or_in_the_night():
    depart = dt(2026, 12, 14, 7, 0, tzinfo=TZ)
    ctx, ev = _ctx(depart)
    # the calm hours are already past or too close: nothing to suggest
    assert best_departure(ctx, "fastest", 0, straight_route(300), depart, [(ev, 60.0, 2.5)],
                          now=dt(2026, 12, 14, 10, 50, tzinfo=TZ)) is None
    late = dt(2026, 12, 14, 19, 0, tzinfo=TZ)  # calm already; later would be past 22:00
    ctx, ev = _ctx(late)
    assert best_departure(ctx, "fastest", 0, straight_route(300), late, [(ev, 60.0, 2.5)]) is None
