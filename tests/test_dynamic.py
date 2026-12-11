"""Day-ahead home tariffs: bidding zones, the market snapshot, the cheapest slots before departure."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from joulney.config import tariff_from
from joulney.engine.home import home_charge, home_price
from joulney.http import BaseHttp, FetchError
from joulney.models import DynamicTariff, EVProfile, Location, Trip
from joulney.planner import Planner
from joulney.providers.electricity import from_snapshot, parse_energy_charts, to_snapshot, zone_for
from joulney.providers.fx import Rates

TZ = ZoneInfo("Europe/Berlin")


def _tariff(days: int = 2, cheap_hours: range = range(2, 6)) -> DynamicTariff:
    start = datetime(2026, 12, 11, tzinfo=TZ)
    series = {}
    for q in range(days * 96):
        t = start + timedelta(minutes=15 * q)
        series[t] = 0.20 if t.hour in cheap_hours else 0.40
    return DynamicTariff(series, "EUR")


def test_zones():
    assert zone_for("DE") == "DE-LU" and zone_for("LU") == "DE-LU" and zone_for("PL") == "PL"
    assert zone_for("DK", 55.4, 10.4) == "DK1" and zone_for("DK", 55.7, 12.6) == "DK2"
    assert zone_for("SE", 55.6, 13.0) == "SE4" and zone_for("SE", 59.3, 18.1) == "SE3"
    assert zone_for("SE", 67.9, 20.2) == "SE1"
    assert zone_for("NO", 59.9, 10.7) == "NO1" and zone_for("NO", 60.4, 5.3) == "NO5"
    assert zone_for("NO", 58.1, 8.0) == "NO2" and zone_for("NO", 63.4, 10.4) == "NO3"
    assert zone_for("IT", 45.5, 9.2) == "IT-North" and zone_for("IT", 41.9, 12.5) == "IT-Centre-South"
    assert zone_for("IT", 38.1, 13.4) == "IT-Sicily" and zone_for("IT", 39.2, 9.1) == "IT-Sardinia"
    assert zone_for("GB") is None


def test_snapshot_round_trip():
    t0 = int(datetime(2026, 12, 11, tzinfo=UTC).timestamp())
    quarter = parse_energy_charts({"unix_seconds": [t0 + 900 * i for i in range(8)],
                                   "price": [100, 100, 100, 100, 50, 50, 70, 70]})
    assert len(quarter) == 8
    snap = to_snapshot(quarter)
    assert snap["step"] == 3600 and snap["eur_mwh"] == [100.0, 60.0]
    back = from_snapshot(snap)
    assert len(back) == 8 and back[datetime(2026, 12, 11, 1, 45, tzinfo=UTC)] == 60.0


def test_cheapest_slots_before_departure():
    t = _tariff()
    # 40 kWh at 11 kW = 15 quarter hours: the four cheap hours of the night (16 slots) cover it
    hc = home_charge(t, datetime(2026, 12, 12, 8, 0, tzinfo=TZ), 60, 87, 1.0, 11)
    assert hc.live and abs(hc.price - 0.20) < 1e-9
    assert len(hc.runs) == 1 and hc.runs[0][0].hour == 2 and hc.runs[0][1].hour <= 6
    # a slow on-board charger needs more hours: some at the dearer price
    slow = home_charge(t, datetime(2026, 12, 12, 8, 0, tzinfo=TZ), 60, 87, 1.0, 3.7)
    assert 0.20 < slow.price < 0.40
    # a departure past the published prices uses the typical day of the last week
    later = home_charge(t, datetime(2026, 12, 20, 8, 0, tzinfo=TZ), 60, 87, 1.0, 11)
    assert not later.live and abs(later.price - 0.20) < 1e-9 and later.runs[0][0].day == 20


def test_fixed_tariff_unchanged():
    ev = EVProfile("x", 60, 0.5, [(0, 100)], home_tariff=tariff_from({"price_per_kwh": 1.2, "windows": [
        {"hours": "22:00-06:00", "price": 0.6}]}, "PLN"))
    assert home_price(ev, datetime(2026, 12, 12, 8, tzinfo=TZ)) == (0.6, None)


def test_series_from_a_price_sensor():
    t = tariff_from({"source": "series", "currency": "EUR", "prices": [
        ["2026-12-12T00:00:00+01:00", 0.30], ["2026-12-12T01:00:00+01:00", 0.10],
        ["2026-12-12T02:00:00+01:00", 0.25]]}, "PLN")
    assert isinstance(t, DynamicTariff) and t.currency == "EUR" and len(t.series) == 12
    assert t.price_at(datetime(2026, 12, 12, 1, 45, tzinfo=TZ)) == 0.10


class _Http(BaseHttp):
    def __init__(self, answers):
        super().__init__()
        self.answers, self.calls = answers, []

    async def get_json(self, url, params=None, ttl=3600):
        self.calls.append((url, params))
        if url not in self.answers:
            raise FetchError("404")
        return self.answers[url]


def _trip(tariff: DynamicTariff, cc: str = "DE") -> Trip:
    ev = EVProfile("EV", 60, 0.5, [(0, 100)], home_tariff=tariff, start_soc_pct=90)
    return Trip(Location(lat=51.3, lon=12.4, name="Leipzig", country_code=cc), Location(lat=48.1, lon=11.6),
                datetime(2026, 12, 12, 8, tzinfo=TZ), [ev], timezone="Europe/Berlin")


def test_planner_fills_market_prices_with_fees_and_vat():
    t0 = int(datetime(2026, 12, 11, tzinfo=UTC).timestamp())
    http = _Http({"snap.json": {"date": "2026-12-11", "zones": {"DE-LU": {
        "start": t0, "step": 3600, "eur_mwh": [100.0] * 48}}}})
    tariff = tariff_from({"source": "market", "adder": 0.15}, "EUR")
    trip, warnings = _trip(tariff), []
    planner = Planner(http, market_snapshot_url="snap.json")
    asyncio.run(planner._fill_dynamic_tariffs(trip, TZ, Rates({"PLN": 1.0, "EUR": 4.25}), warnings))
    assert not warnings and tariff.zone == "DE-LU"
    assert abs(tariff.price_at(datetime(2026, 12, 11, 12, tzinfo=TZ)) - (0.10 + 0.15) * 1.19) < 1e-9
    assert "DE-LU" in planner.electricity_src[0]

    # a zone the snapshot lacks (and the browser cannot fetch): a typical price and a warning
    other = tariff_from({"source": "market"}, "EUR")
    warnings = []
    planner = Planner(_Http({"snap.json": {"zones": {}}}), market_snapshot_url="snap.json")
    asyncio.run(planner._fill_dynamic_tariffs(_trip(other, "FI"), TZ, Rates({"PLN": 1.0, "EUR": 4.25}), warnings))
    assert warnings == ["market_prices_missing:FI"] and not other.series and other.fallback > 0.2


def test_leaving_soon_uses_only_the_hours_ahead():
    t = _tariff()
    hc = home_charge(t, datetime(2026, 12, 12, 8, 0, tzinfo=TZ), 60, 87, 1.0, 11,
                     not_before=datetime(2026, 12, 12, 4, 0, tzinfo=TZ))
    assert hc.runs[0][0] >= datetime(2026, 12, 12, 4, 0, tzinfo=TZ) and hc.price > 0.20
