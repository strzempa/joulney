"""Community-maintained datasets (tolls, vignettes, charging price hints).

Fetched from the project repository at runtime so that price updates reach every install without a release;
the copy bundled with the package is used when offline or when the remote file is unavailable.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from importlib import resources
from typing import Any

from ..http import BaseHttp, FetchError
from ..models import EnergyTariff, IdleFeeRule, TimeWindow

_LOGGER = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://raw.githubusercontent.com/strzempa/joulney/main/src/joulney/data/"


def _bundled(name: str) -> dict[str, Any]:
    return json.loads(resources.files("joulney.data").joinpath(name).read_text("utf-8"))


bundled = _bundled  # the copy shipped with the package (no network)


@dataclass
class TollItem:
    country: str
    label: str
    amount: float
    currency: str
    km: float = 0.0
    kind: str = "section"  # section | vignette | unknown
    source: str = ""
    confidence: str = ""
    passes: int = 1  # a section driven both ways is paid twice


@dataclass
class TollEstimate:
    items: list[TollItem] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class CommunityData:
    def __init__(self, http: BaseHttp | None, base_url: str = DEFAULT_BASE_URL) -> None:
        self.http = http
        self.base_url = base_url
        self._cache: dict[str, dict[str, Any]] = {}
        self.origin: dict[str, str] = {}

    async def load(self, name: str) -> dict[str, Any]:
        if name in self._cache:
            return self._cache[name]
        data: dict[str, Any] | None = None
        if self.http is not None and self.base_url:
            try:
                remote = await self.http.get_json(self.base_url + name, ttl=12 * 3600)
                if isinstance(remote, dict) and remote.get("schema") == 1:
                    data = remote
                    self.origin[name] = self.base_url + name
            except (FetchError, ValueError) as err:
                _LOGGER.debug("community data %s unavailable remotely: %s", name, err)
        if data is None:
            data = _bundled(name)
            self.origin[name] = "bundled"
        self._cache[name] = data
        return data

    # ------------------------------------------------------------------ charging prices
    async def charger_tariff(
        self, operator: str | None, country: str | None, kind: str, power_kw: float
    ) -> tuple[EnergyTariff, list[IdleFeeRule], str]:
        """Return (tariff, idle fee rules, confidence) for a public charger."""
        data = await self.load("charging_tariffs.json")
        cls = "AC" if kind == "AC" else ("HPC" if power_kw >= 150 else "DC")
        cc = (country or "*").upper()
        op = (operator or "").lower()
        for entry in data.get("operators", []):
            if op and any(m in op for m in entry["match"]):
                countries = entry["countries"]
                row = countries.get(cc) or countries.get("*")
                if not row:
                    continue
                spec = row.get(cls) or row.get("DC" if cls == "HPC" else cls)
                if not spec:
                    continue
                tariff = _tariff(spec, row["currency"], entry.get("label", operator or ""))
                idle = [
                    _idle(r)
                    for r in entry.get("idle_fees", [])
                    if r.get("applies_to", kind) in (kind, "ALL")
                    and r.get("currency", row["currency"]) == row["currency"]
                ]
                return tariff, idle, entry.get("confidence", "community")
        defaults = data["defaults"]
        row = defaults.get(cc) or defaults["*"]
        spec = row.get(cls) or row["DC"]
        return _tariff(spec, row["currency"], f"default {cls} {cc}"), [], "estimate"

    async def owner_tariff(
        self, operator: str | None, country: str | None, kind: str, power_kw: float
    ) -> tuple[tuple[str, ...], EnergyTariff] | None:
        """Cheaper pricing a network gives its own brand's cars (e.g. Tesla owners at Superchargers)."""
        data = await self.load("charging_tariffs.json")
        op = (operator or "").lower()
        cls = "AC" if kind == "AC" else ("HPC" if power_kw >= 150 else "DC")
        cc = (country or "*").upper()
        for entry in data.get("operators", []):
            owners = entry.get("owners")
            if not owners or not op or not any(m in op for m in entry["match"]):
                continue
            row = owners["countries"].get(cc) or owners["countries"].get("*")
            spec = row and (row.get(cls) or row.get("DC" if cls == "HPC" else cls))
            if spec:
                label = f"{entry.get('label', operator)} – {owners.get('label', 'owner price')}"
                return tuple(b.lower() for b in owners["brands"]), _tariff(spec, row["currency"], label)
        return None

    # ------------------------------------------------------------------ tolls
    async def tolls(
        self,
        legs: list[list[tuple[float, float, float, tuple[str, ...], str | None]]],
        countries_on_highways: set[str],
    ) -> TollEstimate:
        """legs: per driven leg (outbound, return), (lat, lon, km, names, country) for every tolled chunk.

        Sections are paid per leg; vignettes once for the whole trip."""
        data = (await self.load("tolls.json"))["countries"]
        est = TollEstimate()
        per_section: dict[tuple[int, str], float] = {}
        unknown_km: dict[str, float] = {}
        for leg, lat, lon, km, names, cc in ((i, *c) for i, chunks in enumerate(legs) for c in chunks):
            cdata = data.get(cc or "")
            if cdata and cdata.get("free_for_cars"):
                continue
            matched = False
            for sec in (cdata or {}).get("sections", []):
                a, b, c, d = sec["bbox"]
                if a <= lat <= c and b <= lon <= d:
                    refs = {r.replace(" ", "").upper() for r in sec["refs"]}
                    name_refs = {n.replace(" ", "").upper() for n in names}
                    if not names or refs & name_refs or any(r in n for n in name_refs for r in refs):
                        per_section[leg, sec["id"]] = per_section.get((leg, sec["id"]), 0.0) + km
                        matched = True
                        break
            if not matched and cdata and "vignette" not in cdata:
                unknown_km[cc or "?"] = unknown_km.get(cc or "?", 0.0) + km
        for cc, cdata in data.items():
            for sec in cdata.get("sections", []):
                driven = [km for (_, sid), km in per_section.items() if sid == sec["id"] and km > 0]
                if not driven:
                    continue
                amount = sum(sec["price"] * min(1.0, km / sec["length_km"]) for km in driven)
                est.items.append(
                    TollItem(cc, sec["name"], round(amount, 2), cdata["currency"], sum(driven),
                             "section", sec.get("source", ""), sec.get("confidence", ""), passes=len(driven))
                )
        for cc in sorted(countries_on_highways):
            vig = data.get(cc, {}).get("vignette")
            if vig:
                est.items.append(
                    TollItem(cc, vig["label"], float(vig["price"]), data[cc]["currency"], 0.0, "vignette",
                             vig.get("source", ""), vig.get("confidence", ""))
                )
        for cc, km in unknown_km.items():
            if km >= 2:
                est.warnings.append(f"toll_unknown:{cc}:{km:.0f}")
        return est


def _tariff(spec: dict[str, Any], currency: str, label: str) -> EnergyTariff:
    windows = [
        (TimeWindow.parse(w["hours"], w.get("days")), float(w["price"])) for w in spec.get("windows", [])
    ]
    return EnergyTariff(float(spec["price"]), currency, windows, label)


def _idle(r: dict[str, Any]) -> IdleFeeRule:
    return IdleFeeRule(
        trigger=r["trigger"],
        grace_minutes=float(r.get("grace_minutes", 0)),
        price_per_minute=float(r["price_per_minute"]),
        free_windows=[TimeWindow.parse(w) for w in r.get("free_windows", [])],
        cap=r.get("cap"),
    )
