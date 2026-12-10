"""Which fuel station to stop at, where every station's price is published (providers/stations.py).

A station is worth its price plus the time to reach it: one by the road costs nothing extra, one in a town off
the motorway costs the exit, the drive there and back. The detour is estimated from the straight-line distance
(no extra routing requests), and a motorway station is only reachable from that motorway.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..models import FuelType
    from ..providers.routing import Route
    from ..providers.stations import FuelStation
    from .context import Ctx

DETOUR_KMH = 40.0  # average speed off the main road
ROAD_FACTOR = 1.4  # road distance / straight line
EXIT_MIN = 3.0  # leaving a motorway and joining it again
MAX_OFF_HIGHWAY_KM = 3.0  # from a motorway, stations up to this far from it are tried
MAX_OFF_KM = 1.5  # from other roads
ON_ROAD_KM = 0.15
WINDOW_KM = 15.0  # alternatives: stations this far before or after the chosen one
TYPICAL_FILL = 0.6  # share of the tank a stop typically buys (to rank stations before the amount is known)


@dataclass
class StationChoice:
    station: FuelStation
    price: float  # trip currency per litre
    extra_min: float  # off the route and back

    def cost(self, litres: float, vot_per_min: float) -> float:
        return self.price * litres + self.extra_min * vot_per_min


def detour_min(st: FuelStation, highway: bool) -> float | None:
    """Minutes to reach the station and get back on the road; None if it cannot be reached from this road."""
    off_road = 2 * st.off_km * ROAD_FACTOR / DETOUR_KMH * 60
    if st.on_motorway:
        if highway:
            return 0.0 if st.off_km <= 0.5 else None
        return 0.0 if st.off_km <= 0.1 else None  # on a motorway this road does not use
    if highway:
        if st.off_km > MAX_OFF_HIGHWAY_KM:
            return None
        if st.on_motorway is None and st.off_km <= 0.12:  # not published: a station right by it is a service area
            return 0.0
        return EXIT_MIN + off_road
    if st.off_km > MAX_OFF_KM:
        return None
    return 0.0 if st.off_km <= ON_ROAD_KM else off_road


def _highway_at(route: Route, km: float) -> bool:
    starts = [s.km0 for s in route.segments]
    i = max(0, bisect.bisect_right(starts, km) - 1)
    return route.segments[i].highway if route.segments else False


def choices(ctx: Ctx, route: Route, km0: float, km1: float, fuel: FuelType, at: datetime | None) -> list[StationChoice]:
    """Stations with a price for this fuel between route km km0 and km1, open at ``at``."""
    out = []
    for st in route.fuel_stations:
        if not (km0 <= st.route_km < km1) or fuel not in st.prices:
            continue
        if at is not None and not st.open_at(at):
            continue
        m = detour_min(st, _highway_at(route, st.route_km))
        if m is None:
            continue
        out.append(StationChoice(st, ctx.money(st.prices[fuel], "EUR"), m))
    return out


def best(opts: list[StationChoice], litres: float, vot_per_min: float) -> list[StationChoice]:
    return sorted(opts, key=lambda c: (c.cost(litres, vot_per_min), c.extra_min))
