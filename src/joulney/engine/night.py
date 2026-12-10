"""A night on the way: when to suggest one, where to cut the leg, and the itinerary with the night in it.

The night variant drives the same roads: the leg is cut where the hotel is (its short detour is ignored),
so no new routing is needed. The hotel's charger becomes the charger of that stay.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING, Literal

from ..models import Charger, Location, Trip, TripStop

if TYPE_CHECKING:
    from ..planner import RouteInfo, VehiclePlan
    from ..providers.hotels import Hotel

NIGHT_DEPART = time(8, 0)  # leave the hotel in the morning…
MIN_REST_H = 8.0  # …but not before this many hours after arriving
LATEST_DEPART_HOUR = 12  # a departure later than this moves to the next morning
MIN_LEG_KM = 300.0  # shorter legs never get a night
WINDOW_KM = 50.0  # hotels this far before or after the ideal point are considered
MIN_HOTEL_KW = 3.0
MAX_OTHERS = 3


@dataclass
class NightStop:
    leg: int  # leg of the original itinerary
    reason: Literal["long", "late", "both"]
    leg_min: float  # longest time of that leg among the vehicles (stops and breaks included)
    arrive: datetime  # latest arrival of that leg without the night
    route_km: float  # where the leg is cut
    depart: datetime  # leaving the hotel
    hotel: Hotel | None = None
    others: list[Hotel] = field(default_factory=list)  # other hotels with a charger around there


@dataclass
class NightPlan:
    base: VehiclePlan
    night: VehiclePlan

    @property
    def cost_delta(self) -> float:
        return self.night.total_cost - self.base.total_cost

    @property
    def stops_base(self) -> int:
        return sum(len(leg.stops) for leg in self.base.legs)

    @property
    def stops_night(self) -> int:
        return sum(len(leg.stops) for leg in self.night.legs)


@dataclass
class NightOption:
    variant: str
    stops: list[NightStop]
    plans: list[NightPlan] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def nights_needed(trip: Trip, info: RouteInfo, plans: list[VehiclePlan]) -> list[NightStop]:
    """Legs long enough, or ending late enough, for a night on the way (judged by the slowest vehicle)."""
    out: list[NightStop] = []
    if not plans:
        return out
    for i, route in enumerate(info.legs):
        if route.distance_km < MIN_LEG_KM:
            continue
        legs = [p.legs[i] for p in plans if i < len(p.legs)]
        leg_min = max((x.arrive - x.depart).total_seconds() / 60 for x in legs)
        arrive = max(x.arrive for x in legs)
        long = trip.night_after_h > 0 and leg_min > trip.night_after_h * 60
        cutoff = trip.night_if_arrive_after
        late = cutoff is not None and (arrive.date() > legs[0].depart.date() or arrive.timetz().replace(
            tzinfo=None) >= cutoff)
        if not (long or late):
            continue
        reason: Literal["long", "late", "both"] = "both" if long and late else "long" if long else "late"
        out.append(NightStop(i, reason, leg_min, arrive, route.distance_km / 2, arrive))
    return out


def hotel_departure(arrive: datetime) -> datetime:
    """The morning after: NIGHT_DEPART, at least MIN_REST_H after arriving."""
    t = arrive + timedelta(hours=MIN_REST_H)
    t = t.replace(minute=0, second=0, microsecond=0) + (timedelta(hours=1) if t.minute or t.second else timedelta())
    if t.time() < NIGHT_DEPART:
        t = t.replace(hour=NIGHT_DEPART.hour, minute=NIGHT_DEPART.minute)
    elif t.hour >= LATEST_DEPART_HOUR:
        t = (t + timedelta(days=1)).replace(hour=NIGHT_DEPART.hour, minute=NIGHT_DEPART.minute)
    return t


def rank_hotels(hotels: list[Hotel], km: float) -> list[Hotel]:
    """Hotels with a charger first, then the closest to the ideal point, then the smallest detour."""
    return sorted(hotels, key=lambda h: (
        not (h.charger and h.charger.power_kw >= MIN_HOTEL_KW), round(abs(h.route_km - km) / 10), h.detour_km))


def with_nights(trip: Trip, info: RouteInfo, nights: list[tuple[NightStop, list[Charger]]]) -> tuple[Trip, RouteInfo]:
    """The itinerary with every night inserted: one more stop and the leg cut in two at the hotel."""
    from ..planner import RouteInfo as _RouteInfo

    by_leg = {n.leg: (n, cs) for n, cs in nights}
    n_out = len(trip.stops) + 1
    stops: list[TripStop] = []
    back: list[TripStop] = []
    legs, chargers = [], []
    for i, route in enumerate(info.legs):
        if i in by_leg:
            n, cs = by_leg[i]
            a, b = route.split(n.route_km)
            cut = a.distance_km
            h = n.hotel
            loc = Location(lat=h.lat, lon=h.lon, name=h.name) if h else a.destination
            a.destination, b.origin = loc, loc
            (stops if i < n_out else back).append(TripStop(loc, n.depart, cs))
            legs += [a, b]
            chargers += [[c for c in info.chargers[i] if (c.route_km or 0) <= cut],
                         [replace(c, route_km=(c.route_km or 0) - cut) for c in info.chargers[i]
                          if (c.route_km or 0) > cut]]
        else:
            legs.append(route)
            chargers.append(info.chargers[i])
        if i < len(trip.stops):
            stops.append(trip.stops[i])
    vtrip = replace(trip, stops=stops, return_stops=back)
    return vtrip, _RouteInfo(info.variant, legs, info.tolls, info.toll_cost, chargers, info.chargers_assumed,
                             info.round_trip, info.dc_prices)
