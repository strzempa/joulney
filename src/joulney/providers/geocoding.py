"""Geocoding via OpenStreetMap Nominatim (https://operations.osmfoundation.org/policies/nominatim/)."""

from __future__ import annotations

from ..http import BaseHttp, FetchError
from ..models import Location

NOMINATIM = "https://nominatim.openstreetmap.org"


class Nominatim:
    def __init__(self, http: BaseHttp, base_url: str = NOMINATIM) -> None:
        self.http = http
        self.base = base_url.rstrip("/")

    async def geocode(self, loc: Location) -> Location:
        if loc.resolved:
            if not loc.country_code:
                loc.country_code = await self.country_at(loc.lat, loc.lon)  # type: ignore[arg-type]
            return loc
        if not loc.query:
            raise ValueError("Location needs either lat/lon or a query")
        res = await self.http.get_json(
            f"{self.base}/search",
            {"q": loc.query, "format": "jsonv2", "limit": 5, "addressdetails": 1},
            ttl=30 * 86400,
        )
        if not res:
            raise FetchError(f"Nominatim: no result for {loc.query!r}")
        hit = _best(res)
        return Location(
            query=loc.query,
            lat=float(hit["lat"]),
            lon=float(hit["lon"]),
            name=loc.name or hit.get("name") or hit.get("display_name", loc.query),
            country_code=(hit.get("address", {}).get("country_code") or "").upper() or None,
        )

    async def country_at(self, lat: float, lon: float) -> str | None:
        """ISO country code at a point. Cached on a ~10 km grid."""
        lat_r, lon_r = round(lat, 1), round(lon, 1)
        try:
            res = await self.http.get_json(
                f"{self.base}/reverse",
                {"lat": lat_r, "lon": lon_r, "format": "jsonv2", "zoom": 3},
                ttl=180 * 86400,
            )
        except FetchError:
            return None
        cc = (res.get("address", {}) or {}).get("country_code")
        return cc.upper() if cc else None


PLACES = ("city", "town", "village", "suburb", "hamlet", "municipality")


def _best(hits: list[dict]) -> dict:
    """The first hit, unless it is a bare administrative boundary (a county or commune of the same name, whose
    point can lie in a port or a field) and the city, town or village itself is among the hits."""
    first = hits[0]
    if first.get("addresstype") != "administrative":
        return first
    name = first.get("name")
    for h in hits[1:]:
        if h.get("name") == name and h.get("addresstype") in PLACES:
            return h
    return first
