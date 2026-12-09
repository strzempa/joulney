"""Smoke tests against the real public APIs. Run with: pytest -m live"""

from __future__ import annotations

import pytest

from joulney.config import trip_from_dict
from joulney.http import Http
from joulney.planner import Planner
from joulney.report import to_dict

pytestmark = pytest.mark.live


async def test_live_round_trip(tmp_path):
    from datetime import date, timedelta

    d = date.today() + timedelta(days=3)
    trip = trip_from_dict({
        "trip": {"origin": "Poznań, Polska", "destination": "Świebodzin, Polska",
                 "depart": f"{d}T08:00", "return_depart": f"{d + timedelta(days=1)}T10:00"},
        "vehicles": [{"preset": "generic-ev-60", "home_tariff": 1.0}, {"preset": "generic-diesel"}],
    })
    async with Http(cache_dir=tmp_path) as http:
        res = await Planner(http).plan(trip)
    out = to_dict(res)
    assert out["routes"]["fastest"]["distance_km"] > 100
    assert all(p["cost"]["total"] > 0 for p in out["plans"])
    assert "fuel" in out["sources"]
