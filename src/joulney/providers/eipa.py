"""EIPA – the Polish public register of alternative-fuel infrastructure (Urząd Dozoru Technicznego).

Every public charger in Poland must be registered in EIPA with its power, and operators publish the price for
customers without a contract. That makes it the best source for Polish chargers: OpenStreetMap often lacks the
power or even the socket type, and there is no other open price feed.

Downloading needs a free account (https://eipa.udt.gov.pl/reader/register) and is rate-limited per hour, so the
browser cannot ask EIPA directly. ``joulney eipa-snapshot`` downloads the six register files once (daily, in the
GitHub Pages workflow) and writes a compact list of DC stations; the planner reads that snapshot.

Register file format: https://eipa.udt.gov.pl/reader/docs
"""

from __future__ import annotations

import json
import logging
import math
import re
import statistics
import urllib.request
from dataclasses import dataclass
from typing import Any

from ..geo import haversine_km, nearest_on_route
from .chargers import OsmCharger

_LOGGER = logging.getLogger(__name__)

DEFAULT_SNAPSHOT_URL = "https://strzempa.github.io/joulney/data/eipa.json"  # refreshed daily by GitHub Pages
FILES = ("dictionary", "operator", "pool", "station", "point", "dynamic")
SNAPSHOT_SCHEMA = 1
FIELDS = ["lat", "lon", "kw", "points", "operator", "name", "city", "price_kwh"]
DC_CONNECTOR_HINTS = ("CHADEMO", "COMBO", "CCS", "TESLA", "GBT_DC", "DC")
_PRICE_MIN, _PRICE_MAX = 0.3, 6.0  # PLN/kWh – anything outside is a data-entry error
# In the live register ``literal`` is free text: often an id or a time window, sometimes a promotion or a start fee.
_NOT_REGULAR = re.compile(r"promo|rabat|zniżk|znizk|darmo|gratis|abonament|subskryp|startow|minimaln|aplikacj",
                          re.I)
_LEGAL_FORM = re.compile(r"[\s,]+(sp(?:ółka|olka)\s+(?:z\s*o\.?\s*o\.?|akcyjna|komandytowa|jawna|cywilna)|"
                         r"sp\.?\s*z\s*o\.?\s*o\.?|sp\.?\s*k\.?|s\.?\s*a\.?|sp\.?\s*j\.?|s\.?\s*c\.?)"
                         r"(?=[\s,.]|$).*$", re.I)


_ADDRESS = re.compile(r"\b\d{2}-\d{3}\b")  # Polish postal code


def _clean_operator(name: str | None) -> str | None:
    """'GreenWay Polska Sp. z o.o.' -> 'GreenWay Polska'."""
    if not name:
        return None
    return _LEGAL_FORM.sub("", " ".join(str(name).split())).strip(" ,.") or str(name).strip()


def _dc_interface_ids(dictionary: dict[str, Any]) -> set[int]:
    ids = set()
    for c in dictionary.get("connector_interface", []):
        text = f"{c.get('name', '')} {c.get('description', '')}".upper()
        if any(h in text for h in DC_CONNECTOR_HINTS):
            ids.add(int(c["id"]))
    return ids


def _dc_mode_ids(dictionary: dict[str, Any]) -> set[int]:
    return {int(m["id"]) for m in dictionary.get("charging_mode", []) if "DC" in str(m.get("name", "")).upper()}


def _dc_power(point: dict[str, Any], dc_interfaces: set[int], dc_modes: set[int]) -> float | None:
    powers = [float(c["power"]) for c in point.get("connectors", [])
              if c.get("power") and set(c.get("interfaces", [])) & dc_interfaces]
    powers += [float(s["power"]) for s in point.get("charging_solutions", [])
               if s.get("power") and s.get("mode") in dc_modes]
    return max(powers) if powers else None


def _kwh_price(entry: dict[str, Any] | None) -> float | None:
    """The regular per-kWh price of a point for a customer without a contract.

    Promotions and start fees (recognised by their ``literal``) are skipped; of several regular prices (e.g. day
    and night) the higher one is taken – an estimate should not promise the cheapest hour."""
    if not entry:
        return None
    rows = [p for p in entry.get("prices", []) if str(p.get("unit", "")).lower() == "kwh"]
    plain = [p for p in rows if not _NOT_REGULAR.search(str(p.get("literal") or ""))] or rows
    values = []
    for p in plain:
        try:
            v = float(str(p["price"]).replace(",", "."))
        except (KeyError, ValueError):
            continue
        if _PRICE_MIN <= v <= _PRICE_MAX:
            values.append(v)
    return max(values) if values else None


def build_snapshot(raw: dict[str, Any]) -> dict[str, Any]:
    """Join the six register files into one row per electric station with DC points."""
    data = {k: (v.get("data", v) if isinstance(v, dict) else v) for k, v in raw.items()}
    dictionary = data["dictionary"] if isinstance(data["dictionary"], dict) else {}
    dc_interfaces, dc_modes = _dc_interface_ids(dictionary), _dc_mode_ids(dictionary)
    operators = {o["id"]: o for o in data["operator"]}
    pools = {p["id"]: p for p in data["pool"]}
    stations = {s["id"]: s for s in data["station"] if s.get("type", "E") == "E" and not s.get("suspended")}
    dynamic = {d["point_id"]: d for d in data["dynamic"]}

    per_station: dict[int, dict[str, Any]] = {}
    for point in data["point"]:
        st = stations.get(point.get("station_id"))
        kw = _dc_power(point, dc_interfaces, dc_modes)
        if st is None or kw is None:
            continue
        acc = per_station.setdefault(st["id"], {"kw": 0.0, "points": 0, "prices": []})
        acc["kw"] = max(acc["kw"], kw)
        acc["points"] += 1
        price = _kwh_price(dynamic.get(point["id"]))
        if price is not None:
            acc["prices"].append(price)

    rows = []
    for sid, acc in per_station.items():
        st = stations[sid]
        pool = pools.get(st.get("pool_id"), {})
        lat, lon = st.get("latitude") or pool.get("latitude"), st.get("longitude") or pool.get("longitude")
        if lat is None or lon is None:
            continue
        op = operators.get(pool.get("operator_id"), {})
        operator = _clean_operator(pool.get("operator_name") or op.get("name") or op.get("short_name"))
        city = (st.get("location") or {}).get("city") or pool.get("city") or ""
        price = round(statistics.median(acc["prices"]), 2) if acc["prices"] else None
        name = " ".join(str(pool.get("name") or "").split())
        if not name or _ADDRESS.search(name):  # some sites are named by their street address
            name = operator or "DC"
        rows.append([round(float(lat), 5), round(float(lon), 5), round(acc["kw"]), acc["points"], operator,
                     name, city, price])
    rows.sort(key=lambda r: (r[0], r[1]))
    generated = raw["point"].get("generated") if isinstance(raw.get("point"), dict) else None
    return {"schema": SNAPSHOT_SCHEMA, "source": "EIPA (UDT)", "generated": generated, "fields": FIELDS,
            "stations": rows}


def download_raw(url_template: str, headers: dict[str, str] | None = None, timeout_s: float = 120) -> dict:
    """Fetch the six register files. ``url_template`` contains ``{name}`` (dictionary, operator, pool, …) –
    the exact download address comes with the EIPA account e-mail."""
    out = {}
    for name in FILES:
        req = urllib.request.Request(url_template.format(name=name),
                                     headers={"User-Agent": "joulney (+https://github.com/strzempa/joulney)",
                                              **(headers or {})})
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:  # noqa: S310 – URL from the user's config
            out[name] = json.loads(resp.read())
    return out


@dataclass
class EipaStations:
    rows: list[list[Any]]
    generated: str | None = None

    @classmethod
    def from_snapshot(cls, snap: dict[str, Any]) -> EipaStations:
        if snap.get("schema") != SNAPSHOT_SCHEMA:
            raise ValueError(f"unsupported EIPA snapshot schema {snap.get('schema')!r}")
        return cls(list(snap.get("stations", [])), snap.get("generated"))

    def along(
        self,
        samples: list[tuple[float, float]],
        sample_km: list[float],
        radius_m: int = 2000,
        min_kw: float = 50,
    ) -> list[OsmCharger]:
        if not samples or not self.rows:
            return []
        pad = radius_m / 111_000 * 1.5
        lats, lons = [p[0] for p in samples], [p[1] for p in samples]
        pad_lon = pad / max(0.2, math.cos(math.radians(sum(lats) / len(lats))))
        lat0, lat1, lon0, lon1 = min(lats) - pad, max(lats) + pad, min(lons) - pad_lon, max(lons) + pad_lon
        out = []
        for i, (lat, lon, kw, points, operator, name, city, price) in enumerate(self.rows):
            if not (lat0 <= lat <= lat1 and lon0 <= lon <= lon1) or kw < min_kw:
                continue
            km, off = nearest_on_route(samples, sample_km, lat, lon)
            if off > radius_m / 1000 * 1.2:
                continue
            label = f"{name} ({city})" if city and city.lower() not in str(name).lower() else str(name)
            out.append(OsmCharger(f"eipa:{i}", label, operator, lat, lon, float(kw), True, km, off, points,
                                  (float(price), "PLN") if price else None, False))
        return sorted(out, key=lambda c: c.route_km)


def merge(osm: list[OsmCharger], eipa: list[OsmCharger], same_site_km: float = 0.2) -> list[OsmCharger]:
    """EIPA wins where both describe the same site (registered power and price); OSM fills the rest.

    Two networks often share a car park (a Supercharger next to a GreenWay at a mall), so a nearby EIPA entry
    replaces an OSM one only when the operators match or one of them is unknown."""
    merged = list(eipa)
    for o in osm:
        if not any(haversine_km(o.lat, o.lon, e.lat, e.lon) <= same_site_km and _same_operator(o, e) for e in eipa):
            merged.append(o)
    return sorted(merged, key=lambda c: c.route_km)


def _operator_words(c: OsmCharger) -> list[str]:
    return re.findall(r"[a-ząćęłńóśźż0-9]+", (c.operator or "").lower())


def _same_operator(a: OsmCharger, b: OsmCharger) -> bool:
    """'Tesla' ~ 'Tesla Poland', 'SzybkaSieć' ~ 'Szybka Sieć'; unknown matches anything."""
    wa, wb = _operator_words(a), _operator_words(b)
    if not wa or not wb:
        return True
    return "".join(wa).startswith(wb[0]) or "".join(wb).startswith(wa[0])
