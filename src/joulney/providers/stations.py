"""Fuel prices at individual stations, where a country publishes every station's price openly.

- Austria: E-Control Spritpreisrechner (https://api.e-control.at/sprit/1.0). The law makes every station report
  its prices; the API gives the 10 stations nearest a point, with prices for the cheaper half.
- France: prix-carburants (data.economie.gouv.fr, Licence Ouverte), every station, updated as they change.

Both are keyless and allow requests from a browser. The prices are today's: the plan uses them as the best
estimate for the day of the trip (and says so). Elsewhere the national average stays in use.
"""

from __future__ import annotations

import asyncio
import logging
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from ..geo import haversine_km, nearest_on_route
from ..http import BaseHttp, FetchError

if TYPE_CHECKING:
    from ..models import FuelType

_LOGGER = logging.getLogger(__name__)

ECONTROL = "https://api.e-control.at/sprit/1.0/search/gas-stations/by-address"
PRIX_CARBURANTS = ("https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/"
                   "prix-des-carburants-en-france-flux-instantane-v2/exports/json")
COUNTRIES = ("AT", "FR")
AT_STEP_KM = 8.0  # a query point every this far along the Austrian part (each answers its 10 nearest stations)
FR_CHORD_KM = 10.0  # the French part as rectangles this long…
FR_HALF_WIDTH_KM = 3.0  # …and this wide either side of the road
FR_RECTS_PER_QUERY = 12  # keeps the request URL short
MAX_AGE_DAYS = 14  # a French price not updated for longer is left out
TTL_S = 3 * 3600

_AT_FUEL = {"pb95": "SUP", "diesel": "DIE"}
_AT_DAYS = {"MO": 0, "DI": 1, "MI": 2, "DO": 3, "FR": 4, "SA": 5, "SO": 6}
_FR_FUEL: dict[str, tuple[str, ...]] = {"pb95": ("sp95", "e10"), "pb98": ("sp98",), "diesel": ("gazole",),
                                        "lpg": ("gplc",)}
_FR_DAYS = {"Lundi": 0, "Mardi": 1, "Mercredi": 2, "Jeudi": 3, "Vendredi": 4, "Samedi": 5, "Dimanche": 6}


@dataclass
class FuelStation:
    id: str
    name: str
    address: str
    city: str
    country: str
    lat: float
    lon: float
    prices: dict[str, float]  # fuel -> EUR per litre
    e10: bool = False  # the Pb95 price is for E10
    on_motorway: bool | None = None  # None = not published
    hours: list[tuple[int, int, int]] | None = None  # (weekday, from minute, to minute); None = always / unknown
    source: str = ""
    route_km: float = 0.0  # set by ``along``
    off_km: float = 0.0  # straight-line distance from the road

    @property
    def label(self) -> str:
        name = self.name.lower()
        where = ", ".join(x for x in (self.address, self.city) if x and x.lower() not in name)
        if self.name and where:
            return f"{self.name}, {where}"
        return self.name or where or self.id

    def open_at(self, t: datetime) -> bool:
        if not self.hours:
            return True
        m = t.hour * 60 + t.minute
        wd = t.weekday()
        for d, a, b in self.hours:
            if d == wd and a <= m < b:
                return True
            if d == (wd - 1) % 7 and b > 1440 and m < b - 1440:  # open past midnight
                return True
        return False

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "address": self.address, "city": self.city,
                "country": self.country, "lat": self.lat, "lon": self.lon, "prices": self.prices, "e10": self.e10,
                "on_motorway": self.on_motorway, "source": self.source}


@dataclass
class StationPrices:
    stations: list[FuelStation] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)  # countries whose service did not answer


def _hhmm(s: str) -> int:
    h, _, m = s.replace(".", ":").partition(":")
    return int(h) * 60 + int(m or 0)


def parse_econtrol(rows: list[dict], fuel: FuelType) -> list[FuelStation]:
    out = []
    code = _AT_FUEL.get(fuel)
    for r in rows:
        price = next((p.get("amount") for p in r.get("prices") or [] if p.get("fuelType") == code), None)
        loc = r.get("location") or {}
        if price is None or loc.get("latitude") is None:
            continue
        hours: list[tuple[int, int, int]] = []
        for h in r.get("openingHours") or []:
            d = _AT_DAYS.get(h.get("day", ""))
            if d is None or not h.get("from") or not h.get("to"):
                continue
            a, b = _hhmm(h["from"]), _hhmm(h["to"])
            if b <= a:
                b += 1440
            if b > a:
                hours.append((d, a, b))
        name = str(r.get("name") or "").strip()
        out.append(FuelStation(
            id=f"at:{r.get('id')}", name=name, address=str(loc.get("address") or "").strip(),
            city=str(loc.get("city") or "").strip(), country="AT", lat=float(loc["latitude"]),
            lon=float(loc["longitude"]), prices={fuel: float(price)}, on_motorway=None,
            hours=hours or None, source="E-Control"))
    return out


def _fr_hours(r: dict) -> list[tuple[int, int, int]] | None:
    if str(r.get("horaires_automate_24_24") or "").lower() == "oui":
        return None  # card pumps day and night
    text = str(r.get("horaires_jour") or "")
    hours = []
    for day, a, b in re.findall(r"([A-Z][a-z]+)(\d{1,2}[.:]\d{2})-(\d{1,2}[.:]\d{2})", text):
        d = _FR_DAYS.get(day)
        if d is None:
            continue
        x, y = _hhmm(a), _hhmm(b)
        if y <= x:
            y += 1440
        hours.append((d, x, y))
    return hours or None


def parse_prix_carburants(rows: list[dict], now: datetime) -> list[FuelStation]:
    out = []
    oldest = now - timedelta(days=MAX_AGE_DAYS)
    for r in rows:
        geom = r.get("geom") or {}
        if geom.get("lat") is None:
            continue
        prices: dict[str, float] = {}
        e10 = False
        for fuel, keys in _FR_FUEL.items():
            best: tuple[float, str] | None = None
            for k in keys:
                p, maj = r.get(f"{k}_prix"), r.get(f"{k}_maj")
                if p is None or not maj:
                    continue
                try:
                    when = datetime.fromisoformat(str(maj))
                except ValueError:
                    continue
                if when.tzinfo is not None and oldest.tzinfo is None:
                    when = when.replace(tzinfo=None)
                if when < oldest:
                    continue
                if best is None or float(p) < best[0]:
                    best = (float(p), k)
            if best is not None:
                prices[fuel] = best[0]
                if fuel == "pb95" and best[1] == "e10":
                    e10 = True
        if not prices:
            continue
        out.append(FuelStation(
            id=f"fr:{r.get('id')}", name="", address=str(r.get("adresse") or "").strip().title(),
            city=str(r.get("ville") or "").strip().title(), country="FR", lat=float(geom["lat"]),
            lon=float(geom["lon"]), prices=prices, e10=e10, on_motorway=r.get("pop") == "A",
            hours=_fr_hours(r), source="prix-carburants"))
    return out


def _rect(a: tuple[float, float], b: tuple[float, float], half_km: float) -> str:
    """A WKT rectangle around the chord a→b, half_km either side and past both ends."""
    lat0 = math.radians((a[0] + b[0]) / 2)
    kx, ky = 111.32 * math.cos(lat0), 110.57
    ax, ay, bx, by = a[1] * kx, a[0] * ky, b[1] * kx, b[0] * ky
    dx, dy = bx - ax, by - ay
    n = math.hypot(dx, dy) or 1.0
    ux, uy = dx / n * half_km, dy / n * half_km
    px, py = -uy, ux
    pts = [(ax - ux + px, ay - uy + py), (bx + ux + px, by + uy + py), (bx + ux - px, by + uy - py),
           (ax - ux - px, ay - uy - py)]
    pts.append(pts[0])
    return "POLYGON((" + ", ".join(f"{x / kx:.5f} {y / ky:.5f}" for x, y in pts) + "))"


class FuelStationPrices:
    def __init__(self, http: BaseHttp) -> None:
        self.http = http

    async def _econtrol(self, lat: float, lon: float, fuel: FuelType) -> list[FuelStation]:
        rows = await self.http.get_json(ECONTROL, {"latitude": f"{lat:.3f}", "longitude": f"{lon:.3f}",
                                                   "fuelType": _AT_FUEL[fuel], "includeClosed": "true"}, ttl=TTL_S)
        return parse_econtrol(rows if isinstance(rows, list) else [], fuel)

    async def _prix_carburants(self, rects: list[str], now: datetime) -> list[FuelStation]:
        where = " or ".join(f"intersects(geom, geom'{w}')" for w in rects)
        cols = ["id", "pop", "adresse", "ville", "geom", "horaires_jour", "horaires_automate_24_24"]
        for k in ("gazole", "sp95", "e10", "sp98", "gplc"):
            cols += [f"{k}_prix", f"{k}_maj"]
        rows = await self.http.get_json(PRIX_CARBURANTS, {"where": where, "select": ",".join(cols)}, ttl=TTL_S)
        return parse_prix_carburants(rows if isinstance(rows, list) else [], now)

    async def along(self, stretches: dict[str, list[list[tuple[float, float]]]], fuels: set[FuelType],
                    now: datetime) -> StationPrices:
        """Stations near the given stretches of road: country -> runs of points along the road (≈1 km apart)."""
        res = StationPrices()
        sem = asyncio.Semaphore(6)

        async def guarded(coro):
            async with sem:
                return await coro

        if "AT" in stretches and any(f in _AT_FUEL for f in fuels):
            pts: list[tuple[float, float]] = []
            for run in stretches["AT"]:
                pts += _every(run, AT_STEP_KM)
            pts = list(dict.fromkeys((round(a, 3), round(b, 3)) for a, b in pts))
            jobs = [guarded(self._econtrol(a, b, f)) for a, b in pts for f in fuels if f in _AT_FUEL]
            got = await asyncio.gather(*jobs, return_exceptions=True)
            ok = [x for x in got if not isinstance(x, BaseException)]
            if not ok and got:
                res.failed.append("AT")
                _LOGGER.warning("E-Control failed: %s", got[0])
            else:
                res.stations += _merge(x for chunk in ok for x in chunk)
                res.sources.append("E-Control (AT)")
        if "FR" in stretches:
            rects = []
            for run in stretches["FR"]:
                pts = _every(run, FR_CHORD_KM)
                rects += [_rect(a, b, FR_HALF_WIDTH_KM) for a, b in zip(pts, pts[1:], strict=False)]
            chunks = [rects[i:i + FR_RECTS_PER_QUERY] for i in range(0, len(rects), FR_RECTS_PER_QUERY)]
            got = await asyncio.gather(*(guarded(self._prix_carburants(c, now)) for c in chunks),
                                       return_exceptions=True)
            ok = [x for x in got if not isinstance(x, BaseException)]
            if not ok and got:
                res.failed.append("FR")
                _LOGGER.warning("prix-carburants failed: %s", got[0])
            else:
                res.stations += _merge(x for chunk in ok for x in chunk)
                res.sources.append("prix-carburants (FR)")
        return res


def _every(run: list[tuple[float, float]], step_km: float) -> list[tuple[float, float]]:
    """Points of a run about step_km apart, both ends included."""
    if not run:
        return []
    out = [run[0]]
    acc = 0.0
    for a, b in zip(run, run[1:], strict=False):
        acc += haversine_km(a[0], a[1], b[0], b[1])
        if acc >= step_km:
            out.append(b)
            acc = 0.0
    if out[-1] != run[-1]:
        out.append(run[-1])
    return out


def _merge(stations) -> list[FuelStation]:
    """One entry per station, with every fuel's price found for it."""
    by: dict[str, FuelStation] = {}
    for s in stations:
        if s.id in by:
            by[s.id].prices.update(s.prices)
        else:
            by[s.id] = s
    return list(by.values())


def along(stations: list[FuelStation], samples: list[tuple[float, float]], sample_km: list[float],
          max_off_km: float) -> list[FuelStation]:
    """Copies of the stations within max_off_km of this route, with their place on it, in route order."""
    if not samples or not stations:
        return []
    pad = max_off_km / 111 * 1.5
    lats, lons = [p[0] for p in samples], [p[1] for p in samples]
    pad_lon = pad / max(0.2, math.cos(math.radians(sum(lats) / len(lats))))
    lat0, lat1, lon0, lon1 = min(lats) - pad, max(lats) + pad, min(lons) - pad_lon, max(lons) + pad_lon
    out = []
    for s in stations:
        if not (lat0 <= s.lat <= lat1 and lon0 <= s.lon <= lon1):
            continue
        km, off = nearest_on_route(samples, sample_km, s.lat, s.lon)
        if off <= max_off_km:
            c = FuelStation(**{**s.__dict__, "prices": dict(s.prices)})
            c.route_km, c.off_km = km, off
            out.append(c)
    return sorted(out, key=lambda s: s.route_km)


__all__ = ["COUNTRIES", "FetchError", "FuelStation", "FuelStationPrices", "StationPrices", "along"]
