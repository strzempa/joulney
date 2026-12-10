"""Fuel prices at individual stations, where a country publishes every station's price openly.

- Austria: E-Control Spritpreisrechner (https://api.e-control.at/sprit/1.0). The law makes every station report
  its prices; the API gives the 10 stations nearest a point, with prices for the cheaper half.
- France: prix-carburants (data.economie.gouv.fr, Licence Ouverte), every station, updated as they change.
- Italy: MIMIT "Osservaprezzi carburanti" – daily CSV files of every station and its prices (IODL 2.0). The
  ministry's site cannot be read from a browser, so GitHub Pages keeps a daily copy split into 1° tiles
  (``joulney station-snapshot``).
- Germany: Tankerkönig (MTS-K data of the Federal Cartel Office, CC BY 4.0). Needs a free personal API key, which
  stays with the user (environment variable or the browser) – without it Germany uses the national average.

AT and FR are keyless and allow requests from a browser. The prices are today's: the plan uses them as the best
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
MIMIT = "https://www.mimit.gov.it/images/exportCSV/"
TANKERKOENIG = "https://creativecommons.tankerkoenig.de/json/list.php"
DEFAULT_SNAPSHOT_URL = "https://strzempa.github.io/joulney/data/stations/"  # refreshed daily by GitHub Pages
COUNTRIES = ("AT", "FR", "IT", "DE")
DE_STEP_KM = 8.0  # a Tankerkönig query every this far…
DE_RADIUS_KM = 5  # …for the stations within this radius (covers ±3 km of the road between the points)
OUTLIER_LOW, OUTLIER_HIGH = 0.85, 1.4  # of the national median: outside = a typing error, left out
IT_TILE_EDGE = 0.05  # a point this close (degrees) to a tile's edge also loads the neighbouring tile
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
_IT_FUEL = {"Benzina": "pb95", "Gasolio": "diesel", "GPL": "lpg"}
_DE_MOTORWAY = re.compile(r"autobahn|\bbab\b|rasthof|raststätte|tank ?& ?rast|autohof", re.I)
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
    no_key: list[str] = field(default_factory=list)  # countries left out for want of the user's API key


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


def parse_mimit(prices_csv: str, registry_csv: str, now: datetime) -> list[FuelStation]:
    """Italy's two daily files: stations (id|operator|brand|type|name|address|town|province|lat|lon) and prices
    (id|fuel|price|self-service|reported). The cheaper self-service price is used where there is one (at night
    and on Sundays often the only one); prices not reported for MAX_AGE_DAYS are left out."""
    oldest = now.replace(tzinfo=None) - timedelta(days=MAX_AGE_DAYS)
    prices: dict[str, dict[str, float]] = {}
    for line in prices_csv.splitlines()[2:]:
        parts = line.split("|")
        if len(parts) < 5 or parts[1] not in _IT_FUEL:
            continue
        try:
            when = datetime.strptime(parts[4].strip(), "%d/%m/%Y %H:%M:%S")
            price = float(parts[2])
        except ValueError:
            continue
        if when < oldest or not 0.3 < price < 5:
            continue
        fuel = _IT_FUEL[parts[1]]
        mine = prices.setdefault(parts[0], {})
        mine[fuel] = min(price, mine.get(fuel, math.inf))
    # typing errors in the reports (a price a fifth below every station around) would win every plan
    for fuel in set(_IT_FUEL.values()):
        values = sorted(p[fuel] for p in prices.values() if fuel in p)
        if len(values) < 50:
            continue
        mid = values[len(values) // 2]
        for p in prices.values():
            if fuel in p and not OUTLIER_LOW * mid <= p[fuel] <= OUTLIER_HIGH * mid:
                del p[fuel]
    prices = {k: v for k, v in prices.items() if v}
    out = []
    for line in registry_csv.splitlines()[2:]:
        parts = line.split("|")  # names may contain "|": the fixed fields are read from both ends
        if len(parts) < 10 or parts[0] not in prices:
            continue
        try:
            lat, lon = float(parts[-2]), float(parts[-1])
        except ValueError:
            continue
        if not (35 < lat < 48 and 6 < lon < 19):
            continue
        brand = parts[2].strip()
        out.append(FuelStation(
            id=f"it:{parts[0]}", name="" if brand.lower() == "pompe bianche" else brand,
            address=re.sub(r"\s+\d{5}\b.*$", "", " ".join(parts[-5].split())).strip(" ,-").title(),
            city=parts[-4].strip().title(),
            country="IT",
            lat=lat, lon=lon, prices=prices[parts[0]], on_motorway=parts[3].strip() == "Autostradale",
            source="MIMIT"))
    return out


def snapshot_rows(stations: list[FuelStation]) -> dict[str, list[list]]:  # type: ignore[type-arg]
    """Stations as compact rows in 1° tiles ("lat_lon" of the south-west corner)."""
    tiles: dict[str, list[list]] = {}  # type: ignore[type-arg]
    for st in stations:
        key = f"{math.floor(st.lat)}_{math.floor(st.lon)}"
        tiles.setdefault(key, []).append([st.id, st.name, st.address, st.city, round(st.lat, 5), round(st.lon, 5),
                                          st.on_motorway, st.prices])
    return tiles


def from_rows(rows: list[list], country: str, source: str) -> list[FuelStation]:  # type: ignore[type-arg]
    return [FuelStation(id=r[0], name=r[1], address=r[2], city=r[3], country=country, lat=r[4], lon=r[5],
                        prices={k: float(v) for k, v in r[7].items()}, on_motorway=r[6], source=source)
            for r in rows]


def _tiles(runs: list[list[tuple[float, float]]]) -> set[str]:
    out = set()
    for run in runs:
        for lat, lon in run:
            for dlat in (-IT_TILE_EDGE, 0.0, IT_TILE_EDGE):
                for dlon in (-IT_TILE_EDGE, 0.0, IT_TILE_EDGE):
                    out.add(f"{math.floor(lat + dlat)}_{math.floor(lon + dlon)}")
    return out


def parse_tankerkoenig(data: dict) -> list[FuelStation]:  # type: ignore[type-arg]
    out = []
    for r in data.get("stations") or []:
        if r.get("lat") is None:
            continue
        prices: dict[str, float] = {}
        e10 = False
        pb = [(float(x), k) for x, k in ((r.get("e5"), "e5"), (r.get("e10"), "e10"))
              if isinstance(x, int | float) and x > 0]
        if pb:
            price, kind = min(pb)
            prices["pb95"], e10 = price, kind == "e10"
        if isinstance(r.get("diesel"), int | float) and r["diesel"] > 0:
            prices["diesel"] = float(r["diesel"])
        if not prices:
            continue
        name = str(r.get("brand") or r.get("name") or "").strip()
        street = " ".join(str(x).strip() for x in (r.get("street"), r.get("houseNumber")) if x)
        text = f"{r.get('name') or ''} {r.get('brand') or ''} {r.get('street') or ''}"
        out.append(FuelStation(
            id=f"de:{r.get('id')}", name=name, address=street.title() if street.isupper() else street,
            city=str(r.get("place") or "").strip().title(), country="DE", lat=float(r["lat"]),
            lon=float(r["lng"]), prices=prices, e10=e10, on_motorway=True if _DE_MOTORWAY.search(text) else None,
            source="Tankerkönig"))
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
    def __init__(self, http: BaseHttp, snapshot_url: str | None = None, tankerkoenig_key: str | None = None) -> None:
        self.http = http
        self.snapshot_url = snapshot_url  # the daily copies (Italy); None = Italy uses the national average
        self.tankerkoenig_key = tankerkoenig_key

    async def _tankerkoenig(self, lat: float, lon: float) -> list[FuelStation]:
        data = await self.http.get_json(TANKERKOENIG, {
            "lat": f"{lat:.4f}", "lng": f"{lon:.4f}", "rad": str(DE_RADIUS_KM), "sort": "dist", "type": "all",
            "apikey": self.tankerkoenig_key}, ttl=TTL_S)
        if not isinstance(data, dict) or not data.get("ok"):
            raise FetchError(f"Tankerkönig: {data.get('message') if isinstance(data, dict) else 'bad answer'}")
        return parse_tankerkoenig(data)

    async def _italy(self, runs: list[list[tuple[float, float]]]) -> tuple[list[FuelStation], str]:
        base = self.snapshot_url or ""
        index = await self.http.get_json(base + "it/index.json", ttl=12 * 3600)
        have = set(index.get("tiles") or [])
        want = sorted(_tiles(runs) & have)
        got = await asyncio.gather(*(self.http.get_json(base + f"it/{k}.json", ttl=12 * 3600) for k in want))
        stations = [st for tile in got for st in from_rows(tile.get("stations") or [], "IT", "MIMIT")]
        return stations, str(index.get("date") or "")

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
        if "IT" in stretches and self.snapshot_url:
            try:
                it, date = await self._italy(stretches["IT"])
                res.stations += it
                res.sources.append(f"MIMIT (IT{', ' + date if date else ''})")
            except (FetchError, ValueError, KeyError, TypeError, AttributeError) as err:
                res.failed.append("IT")
                _LOGGER.warning("Italian station snapshot failed: %s", err)
        if "DE" in stretches and not self.tankerkoenig_key:
            res.no_key.append("DE")
        elif "DE" in stretches and any(f in ("pb95", "diesel") for f in fuels):
            pts = []
            for run in stretches["DE"]:
                pts += _every(run, DE_STEP_KM)
            pts = list(dict.fromkeys((round(a, 3), round(b, 3)) for a, b in pts))
            got = await asyncio.gather(*(guarded(self._tankerkoenig(a, b)) for a, b in pts), return_exceptions=True)
            ok = [x for x in got if not isinstance(x, BaseException)]
            if not ok and got:
                res.failed.append("DE")
                _LOGGER.warning("Tankerkönig failed: %s", got[0])
            else:
                res.stations += _merge(x for chunk in ok for x in chunk)
                res.sources.append("Tankerkönig (DE, CC BY 4.0)")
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
