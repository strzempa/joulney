"""Routing via Valhalla (FOSSGIS public instance by default): distance, time, tolls, elevation."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import TYPE_CHECKING

from ..geo import bearing_deg, cumulative_km, decode_polyline, haversine_km, point_at_km
from ..http import BaseHttp, FetchError
from ..models import Location, RouteVariant

if TYPE_CHECKING:
    from .stations import FuelStation

VALHALLA = "https://valhalla1.openstreetmap.de"
CHUNK_KM = 10.0
ELEVATION_INTERVAL_M = 50


@dataclass
class Segment:
    km0: float
    km1: float
    duration_s: float
    lat: float
    lon: float
    elev_gain_m: float = 0.0
    elev_loss_m: float = 0.0
    toll: bool = False
    highway: bool = False
    names: tuple[str, ...] = ()
    country: str | None = None
    # Road pieces from the map: (km, routing speed km/h, legal limit km/h – inf when unlimited, None when unknown,
    # motorway/expressway). Empty = only the routing time is known.
    roads: tuple[tuple[float, float, float | None, bool], ...] = ()
    bearing: float | None = None  # direction of travel along the segment (degrees, 0 = north)

    @property
    def length_km(self) -> float:
        return self.km1 - self.km0

    @property
    def speed_kmh(self) -> float:
        return self.length_km / (self.duration_s / 3600) if self.duration_s > 0 else 50.0


@dataclass
class Route:
    variant: RouteVariant
    origin: Location
    destination: Location
    distance_km: float
    duration_s: float
    shape: list[tuple[float, float]]
    shape_km: list[float]
    segments: list[Segment]
    has_toll: bool
    countries: list[str] = field(default_factory=list)
    source: str = "valhalla"
    encoded_shape: str | None = None  # single-leg polyline6, used for trace_attributes
    fuel_stations: list[FuelStation] = field(default_factory=list)  # with published prices, near this route

    def point_at(self, km: float) -> tuple[float, float]:
        return point_at_km(self.shape, self.shape_km, km * self.shape_km[-1] / max(self.distance_km, 1e-6))

    def split(self, km: float) -> tuple[Route, Route]:
        """The route cut at ``km`` (at a segment boundary): up to there, and from there on (km from 0 again)."""
        cut = next((s.km1 for s in self.segments if s.km1 >= km), self.distance_km)
        a = [s for s in self.segments if s.km1 <= cut + 1e-9]
        b = [replace(s, km0=s.km0 - cut, km1=s.km1 - cut) for s in self.segments if s.km1 > cut + 1e-9]
        geo = cut * self.shape_km[-1] / max(self.distance_km, 1e-6)
        i = next((j for j, k in enumerate(self.shape_km) if k >= geo), len(self.shape) - 1)
        mid = Location(lat=self.shape[i][0], lon=self.shape[i][1], name=f"km {cut:.0f}")
        sa, sb = self.shape[: i + 1], self.shape[i:]

        def part(segs: list[Segment], o: Location, d: Location, shape: list[tuple[float, float]]) -> Route:
            dist = sum(s.length_km for s in segs)
            return Route(self.variant, o, d, dist, sum(s.duration_s for s in segs), shape, cumulative_km(shape),
                         segs, any(s.toll for s in segs),
                         list(dict.fromkeys(s.country for s in segs if s.country)), self.source)

        return part(a, self.origin, mid, sa), part(b, mid, self.destination, sb)

    def reversed(self) -> Route:
        """Approximate the way back by reversing (used only if a dedicated return route is unavailable)."""
        total = self.distance_km
        segs = [
            Segment(
                km0=total - s.km1,
                km1=total - s.km0,
                duration_s=s.duration_s,
                lat=s.lat,
                lon=s.lon,
                elev_gain_m=s.elev_loss_m,
                elev_loss_m=s.elev_gain_m,
                toll=s.toll,
                highway=s.highway,
                names=s.names,
                country=s.country,
                roads=tuple(reversed(s.roads)),
                bearing=None if s.bearing is None else (s.bearing + 180) % 360,
            )
            for s in reversed(self.segments)
        ]
        shape = list(reversed(self.shape))
        return Route(
            self.variant, self.destination, self.origin, total, self.duration_s, shape,
            cumulative_km(shape), segs, self.has_toll, list(reversed(self.countries)), self.source,
        )


def _smooth(values: list[float], k: int = 3) -> list[float]:
    if len(values) < 2 * k + 1:
        return values
    out = []
    for i in range(len(values)):
        a, b = max(0, i - k), min(len(values), i + k + 1)
        out.append(sum(values[a:b]) / (b - a))
    return out


class Valhalla:
    def __init__(self, http: BaseHttp, base_url: str = VALHALLA) -> None:
        self.http = http
        self.base = base_url.rstrip("/")

    async def route(
        self,
        origin: Location,
        destination: Location,
        variant: RouteVariant,
        depart: datetime | None = None,
        top_speed_kmh: float = 130,
    ) -> Route:
        req = {
            "locations": [
                {"lat": origin.lat, "lon": origin.lon},
                {"lat": destination.lat, "lon": destination.lon},
            ],
            "costing": "auto",
            "costing_options": {
                "auto": {
                    "use_tolls": 0.0 if variant == "no_tolls" else 1.0,
                    "top_speed": int(top_speed_kmh),
                }
            },
            "units": "kilometers",
            "elevation_interval": ELEVATION_INTERVAL_M,
            "directions_options": {"units": "kilometers"},
        }
        if depart is not None:
            req["date_time"] = {"type": 1, "value": depart.strftime("%Y-%m-%dT%H:%M")}
        try:
            data = await self._get_route(req)
        except FetchError as err:
            # Time-dependent routing sometimes finds no path (error 442, e.g. a time-restricted street at the
            # start point) where plain routing works – retry without the departure time.
            if "date_time" not in req or "442" not in str(err):
                raise
            req.pop("date_time")
            data = await self._get_route(req)
        return self._parse(data, variant, origin, destination)

    async def _get_route(self, req: dict) -> dict:
        return await self.http.get_json(
            f"{self.base}/route", {"json": json.dumps(req, separators=(",", ":"))}, ttl=7 * 86400
        )

    def _parse(self, data: dict, variant: RouteVariant, origin: Location, destination: Location) -> Route:
        trip = data["trip"]
        shape: list[tuple[float, float]] = []
        segments: list[Segment] = []
        km_offset = 0.0
        for leg in trip["legs"]:
            pts = decode_polyline(leg["shape"], 6)
            cum = cumulative_km(pts)
            geo_total = cum[-1] or 1.0
            leg_len = leg["summary"]["length"]
            elev = _smooth([float(e) for e in leg.get("elevation", [])])
            elev_step_km = ELEVATION_INTERVAL_M / 1000

            def elev_delta(k0: float, k1: float, elev: list[float] = elev, step: float = elev_step_km):
                if len(elev) < 2:
                    return 0.0, 0.0
                i0 = max(0, min(len(elev) - 1, int(k0 / step)))
                i1 = max(0, min(len(elev) - 1, int(math.ceil(k1 / step))))
                gain = loss = 0.0
                for a, b in zip(elev[i0:i1], elev[i0 + 1 : i1 + 1], strict=False):
                    d = b - a
                    if d > 0:
                        gain += d
                    else:
                        loss -= d
                return gain, loss

            km = 0.0
            for m in leg["maneuvers"]:
                length, dur = float(m.get("length", 0.0)), float(m.get("time", 0.0))
                if length <= 0:
                    continue
                n = max(1, math.ceil(length / CHUNK_KM))
                for j in range(n):
                    k0 = km + length * j / n
                    k1 = km + length * (j + 1) / n
                    to_geo = geo_total / max(leg_len, 1e-6)
                    lat, lon = point_at_km(pts, cum, (k0 + k1) / 2 * to_geo)
                    a, b = point_at_km(pts, cum, k0 * to_geo), point_at_km(pts, cum, k1 * to_geo)
                    heading = bearing_deg(*a, *b) if haversine_km(*a, *b) > 0.05 else None
                    gain, loss = elev_delta(k0, k1)
                    segments.append(
                        Segment(
                            km0=km_offset + k0,
                            km1=km_offset + k1,
                            duration_s=dur / n,
                            lat=lat,
                            lon=lon,
                            elev_gain_m=gain,
                            elev_loss_m=loss,
                            toll=bool(m.get("toll")),
                            highway=bool(m.get("highway")),
                            names=tuple(m.get("street_names", []) or []),
                            bearing=heading,
                        )
                    )
                km += length
            shape.extend(pts)
            km_offset += leg_len
        summary = trip["summary"]
        legs = trip["legs"]
        return Route(
            variant=variant,
            origin=origin,
            destination=destination,
            distance_km=float(summary["length"]),
            duration_s=float(summary["time"]),
            shape=shape,
            shape_km=cumulative_km(shape),
            segments=segments,
            has_toll=bool(summary.get("has_toll")),
            encoded_shape=legs[0]["shape"] if len(legs) == 1 else None,
        )

    async def countries_by_km(self, route: Route) -> list[tuple[float, str]]:
        """[(route_km_where_country_starts, ISO code)] – and, from the same call, every segment's road pieces
        with their speed limits (``Segment.roads``)."""
        return await self._trace(route)

    async def _trace(self, route: Route) -> list[tuple[float, str]]:
        """[(route_km_where_country_starts, ISO code)] from one ``trace_attributes`` call."""
        if not route.encoded_shape:
            return []
        req = {
            "encoded_polyline": route.encoded_shape,
            "costing": "auto",
            "shape_match": "edge_walk",
            "units": "kilometers",
            "filters": {"attributes": ["admin.country_code", "edge.length", "node.admin_index", "edge.speed",
                                       "edge.speed_limit", "edge.road_class"],
                        "action": "include"},
        }
        data = await self.http.post_json(f"{self.base}/trace_attributes", json_body=req, ttl=30 * 86400)
        admins = [a.get("country_code") for a in data.get("admins", [])]
        out: list[tuple[float, str]] = []
        km = 0.0
        scale = route.distance_km / max(sum(e.get("length", 0.0) for e in data.get("edges", [])), 1e-6)
        pieces: list[tuple[float, float, float, float | None, bool]] = []  # km0, km1, speed, limit, fast
        for e in data.get("edges", []):
            idx = e.get("end_node", {}).get("admin_index")
            cc = (admins[idx] or "").upper() if idx is not None and idx < len(admins) else ""
            if cc and (not out or out[-1][1] != cc):
                out.append((km, cc))
            length = e.get("length", 0.0) * scale
            if "speed" in e:
                pieces.append((km, km + length, float(e["speed"] or 0), _limit(e.get("speed_limit")),
                               e.get("road_class") in ("motorway", "trunk")))
            km += length
        if pieces:
            _attach_roads(route, pieces)
        return out


def _limit(v: object) -> float | None:
    if v == "unlimited":
        return math.inf
    try:
        x = float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return x if x > 0 else None


def _attach_roads(route: Route, pieces: list[tuple[float, float, float, float | None, bool]]) -> None:
    """Split the traced road pieces over the route's segments by distance."""
    j = 0
    for seg in route.segments:
        roads = []
        while j < len(pieces) and pieces[j][1] <= seg.km0:
            j += 1
        k = j
        while k < len(pieces) and pieces[k][0] < seg.km1:
            a, b, speed, limit, fast = pieces[k]
            overlap = min(b, seg.km1) - max(a, seg.km0)
            if overlap > 1e-6 and speed > 0:
                roads.append((overlap, speed, limit, fast))
            k += 1
        seg.roads = tuple(roads)
