"""Charging stations along a route from OpenStreetMap via the Overpass API."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
from dataclasses import dataclass

from ..geo import haversine_km, nearest_on_route
from ..http import BaseHttp, FetchError, cache_key

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

MIRROR_TIMEOUT_S = 90  # one request to one mirror
MIRROR_DEADLINE_S = 120  # one mirror including its retry; slower mirrors are ignored
ALL_FAILED_RETRIES = 1
ALL_FAILED_RETRY_DELAY_S = 8.0
_LOGGER = logging.getLogger(__name__)
DC_SOCKETS = ("type2_combo", "ccs", "chademo", "tesla_supercharger", "tesla_supercharger_ccs")
# Networks that run (mostly) DC sites. A station of theirs mapped without socket tags is kept as a possible
# DC charger of unknown power instead of being dropped as AC – OSM coverage of sockets is patchy.
DC_NETWORKS = ("ionity", "tesla", "greenway", "powerdot", "orlen", "elocity", "noxo", "pevna", "fastned",
               "allego", "ewe go", "enbw", "e.on", "shell recharge", "circle k", "plugee", "bp pulse", "aral pulse",
               "electra", "atlante", "mer ", "zunder", "gaz-system", "moya", "revnet")
_KW = re.compile(r"([\d.,]+)\s*(kw|w)?", re.I)
_PRICE = re.compile(r"([\d]+[.,]?\d*)\s*([A-Z]{3}|zł|€)\s*/\s*kWh", re.I)


@dataclass
class OsmCharger:
    osm_id: str
    name: str
    operator: str | None
    lat: float
    lon: float
    power_kw: float
    dc: bool
    route_km: float
    detour_km: float
    capacity: int | None
    price_hint: tuple[float, str] | None
    power_assumed: bool


def _parse_kw(v: str) -> float | None:
    best = None
    for part in re.split(r"[;,/]", v):
        m = _KW.search(part.strip())
        if not m:
            continue
        try:
            x = float(m.group(1).replace(",", "."))
        except ValueError:
            continue
        if (m.group(2) or "").lower() == "w" or x > 1000:
            x /= 1000
        best = x if best is None else max(best, x)
    return best


def _parse_price(tags: dict[str, str]) -> tuple[float, str] | None:
    for key in ("charge", "charge:conditional", "fee:conditional"):
        m = _PRICE.search(tags.get(key, ""))
        if m:
            cur = {"zł": "PLN", "€": "EUR"}.get(m.group(2), m.group(2).upper())
            return float(m.group(1).replace(",", ".")), cur
    return None


def parse_element(el: dict) -> tuple[str, str, str | None, float, float, float | None, bool, int | None,
                                     tuple[float, str] | None]:
    tags = el.get("tags", {})
    lat = el.get("lat") or el.get("center", {}).get("lat")
    lon = el.get("lon") or el.get("center", {}).get("lon")
    powers = [p for k, v in tags.items() if k.endswith(":output") and (p := _parse_kw(v)) is not None]
    for k in ("charging_station:output", "maxpower"):
        if k in tags and (p := _parse_kw(tags[k])) is not None:
            powers.append(p)
    dc = any(f"socket:{s}" in tags for s in DC_SOCKETS)
    power = max(powers) if powers else None
    if power is not None and power >= 50:
        dc = True
    name = tags.get("name") or tags.get("brand") or tags.get("operator") or "Charging station"
    operator = tags.get("operator") or tags.get("brand") or tags.get("network")
    if not dc and power is None and not any(k.startswith("socket:") for k in tags):
        who = " ".join(str(tags.get(k, "")) for k in ("operator", "brand", "network", "name")).lower() + " "
        dc = any(n in who for n in DC_NETWORKS)
    try:
        cap = int(tags.get("capacity", ""))
    except ValueError:
        cap = None
    return f"{el['type']}/{el['id']}", name, operator, float(lat), float(lon), power, dc, cap, _parse_price(tags)


class Overpass:
    def __init__(self, http: BaseHttp, endpoints: list[str] | None = None) -> None:
        self.http = http
        self.endpoints = endpoints or OVERPASS_ENDPOINTS

    async def _query_one(self, url: str, ql: str, ttl: float) -> dict:
        data = await asyncio.wait_for(
            self.http.post_json(url, {"data": ql}, ttl=ttl, retries=1, timeout_s=MIRROR_TIMEOUT_S),
            MIRROR_DEADLINE_S,
        )
        remark = str(data.get("remark", ""))
        if "error" in remark.lower() or not isinstance(data.get("elements"), list):
            raise FetchError(f"{url}: {remark or 'no elements'}")
        return data

    async def query(self, ql: str, ttl: float) -> dict:
        """Ask every mirror at once and merge what they return: mirrors lag behind OSM by different amounts,
        and any of them may be overloaded. A mirror silent past the deadline is ignored."""
        merged_key = cache_key("OVERPASS-MERGED", "", None, {"q": ql, "mirrors": self.endpoints})
        if ttl > 0 and (hit := await self.http._cache_get(merged_key, ttl)) is not None:
            return json.loads(hit)
        results: list = []
        for attempt in range(1 + ALL_FAILED_RETRIES):
            if attempt:  # every mirror refused at once – usually a short overload, worth one more try
                await asyncio.sleep(ALL_FAILED_RETRY_DELAY_S)
            results = await asyncio.gather(*(self._query_one(u, ql, ttl) for u in self.endpoints),
                                           return_exceptions=True)
            if any(isinstance(r, dict) for r in results):
                break
        ok = [r for r in results if isinstance(r, dict)]
        for url, r in zip(self.endpoints, results, strict=True):
            if not isinstance(r, dict):
                _LOGGER.debug("Overpass mirror %s skipped: %r", url, r)
        if not ok:
            raise FetchError(f"Overpass unavailable: {results[-1]!r}")
        merged: dict[tuple[str, int], dict] = {}
        for data in ok:
            for el in data["elements"]:
                merged.setdefault((el.get("type"), el.get("id")), el)
        out = {"elements": list(merged.values()), "mirrors": len(ok)}
        if ttl > 0:  # repeat plans reuse the merged answer instead of waiting for slow mirrors again
            await self.http._cache_put(merged_key, json.dumps(out).encode())
        return out

    @staticmethod
    def corridor_boxes(samples: list[tuple[float, float]], radius_m: int = 2000) -> list[str]:
        """Small bounding boxes along a polyline (cheaper for Overpass than ``around:`` with a long line)."""
        pad_lat = radius_m / 111_000
        boxes = []
        group = 5
        for i in range(0, len(samples), group):
            chunk = samples[max(0, i - 1): i + group]
            lats, lons = [p[0] for p in chunk], [p[1] for p in chunk]
            pad_lon = pad_lat / max(0.2, math.cos(math.radians(sum(lats) / len(lats))))
            boxes.append(f"{min(lats) - pad_lat:.3f},{min(lons) - pad_lon:.3f},"
                         f"{max(lats) + pad_lat:.3f},{max(lons) + pad_lon:.3f}")
        return boxes

    async def stations_in(self, boxes: list[str]) -> dict:
        """One Overpass request for every box (duplicates removed, e.g. outbound and return corridors)."""
        body = "".join(f'nwr["amenity"="charging_station"]({b});' for b in dict.fromkeys(boxes))
        return await self.query(f"[out:json][timeout:90];({body});out tags center;", ttl=7 * 86400)

    def along(
        self,
        data: dict,
        samples: list[tuple[float, float]],
        sample_km: list[float],
        radius_m: int = 2000,
        min_kw: float = 50,
        dc_only: bool = True,
    ) -> list[OsmCharger]:
        found = self._to_chargers(data, samples, sample_km, min_kw, dc_only)
        return [c for c in found if c.detour_km <= radius_m / 1000 * 1.2]

    async def chargers_along(
        self,
        samples: list[tuple[float, float]],
        sample_km: list[float],
        radius_m: int = 2000,
        min_kw: float = 50,
        dc_only: bool = True,
    ) -> list[OsmCharger]:
        data = await self.stations_in(self.corridor_boxes(samples, radius_m))
        return self.along(data, samples, sample_km, radius_m, min_kw, dc_only)

    async def chargers_near(
        self, lat: float, lon: float, radius_m: int = 3000, min_kw: float = 0, dc_only: bool = False
    ) -> list[OsmCharger]:
        ql = (
            f'[out:json][timeout:60];nwr["amenity"="charging_station"](around:{radius_m},{lat:.5f},{lon:.5f});'
            "out tags center;"
        )
        data = await self.query(ql, ttl=7 * 86400)
        return self._to_chargers(data, [(lat, lon)], [0.0], min_kw, dc_only)

    def _to_chargers(self, data: dict, samples, sample_km, min_kw: float, dc_only: bool) -> list[OsmCharger]:
        out: list[OsmCharger] = []
        for el in data.get("elements", []):
            try:
                oid, name, op, lat, lon, power, dc, cap, price = parse_element(el)
            except (TypeError, ValueError, KeyError):
                continue
            assumed = power is None
            if power is None:
                power = 50.0 if dc else 11.0
            if dc_only and not dc:
                continue
            if power < min_kw:
                continue
            km, off = nearest_on_route(samples, sample_km, lat, lon)
            out.append(OsmCharger(oid, name, op, lat, lon, power, dc, km, off, cap, price, assumed))
        # de-duplicate stations mapped both as a site and as individual chargers
        out.sort(key=lambda c: (-c.power_kw, c.detour_km))
        unique: list[OsmCharger] = []
        for c in out:
            if all(haversine_km(c.lat, c.lon, u.lat, u.lon) > 0.25 for u in unique):
                unique.append(c)
        unique.sort(key=lambda c: c.route_km)
        return unique
