"""Hotels with a charger near a stretch of the route, from OpenStreetMap (Overpass).

A hotel counts as having a charger when a charging station is mapped on its grounds or within
CHARGER_NEAR_M of it (OSM rarely ties the two together with tags).
"""

from __future__ import annotations

from dataclasses import dataclass

from ..geo import haversine_km, nearest_on_route
from .chargers import OsmCharger, Overpass, parse_element

CHARGER_NEAR_M = 250
MAX_DETOUR_KM = 5.0
KINDS = ("hotel", "motel")


@dataclass
class Hotel:
    osm_id: str
    name: str
    lat: float
    lon: float
    route_km: float
    detour_km: float
    city: str | None = None
    stars: str | None = None
    charger: OsmCharger | None = None
    charger_m: float | None = None  # straight-line distance from the hotel to the charger


def _hotel(el: dict, samples, sample_km) -> Hotel | None:
    tags = el.get("tags", {})
    lat = el.get("lat") or el.get("center", {}).get("lat")
    lon = el.get("lon") or el.get("center", {}).get("lon")
    if lat is None or lon is None or not tags.get("name"):
        return None
    km, off = nearest_on_route(samples, sample_km, float(lat), float(lon))
    city = tags.get("addr:city") or tags.get("addr:place") or tags.get("is_in:city")
    return Hotel(f"{el['type']}/{el['id']}", tags["name"], float(lat), float(lon), km, off, city, tags.get("stars"))


def pair_hotels(data: dict, samples: list[tuple[float, float]], sample_km: list[float]) -> list[Hotel]:
    """Hotels near the route, each with the most powerful charger next to it (if any)."""
    hotels: list[Hotel] = []
    chargers: list[OsmCharger] = []
    for el in data.get("elements", []):
        tags = el.get("tags", {})
        if tags.get("tourism") in KINDS:
            h = _hotel(el, samples, sample_km)
            if h is not None and h.detour_km <= MAX_DETOUR_KM:
                hotels.append(h)
        elif tags.get("amenity") == "charging_station":
            try:
                oid, name, op, lat, lon, power, dc, cap, price = parse_element(el)
            except (TypeError, ValueError, KeyError):
                continue
            chargers.append(OsmCharger(oid, name, op, lat, lon, power or (50.0 if dc else 11.0), dc, 0.0, 0.0,
                                       cap, price, power is None))
    for h in hotels:
        near = [(haversine_km(h.lat, h.lon, c.lat, c.lon) * 1000, c) for c in chargers]
        near = [(d, c) for d, c in near if d <= CHARGER_NEAR_M]
        if near:
            d, c = max(near, key=lambda x: (x[1].power_kw, -x[0]))
            h.charger, h.charger_m = c, d
    return hotels


async def hotels_along(overpass: Overpass, samples: list[tuple[float, float]], sample_km: list[float],
                       radius_m: int = 3000) -> list[Hotel]:
    """Hotels (and motels) within ``radius_m`` of the given stretch, chargers paired."""
    boxes = list(dict.fromkeys(overpass.corridor_boxes(samples, radius_m)))
    body = "".join(f'nwr["tourism"~"^(hotel|motel)$"]({b});nwr["amenity"="charging_station"]({b});'
                   for b in boxes)
    data = await overpass.query(f"[out:json][timeout:90];({body});out tags center;", ttl=7 * 86400)
    return pair_hotels(data, samples, sample_km)
