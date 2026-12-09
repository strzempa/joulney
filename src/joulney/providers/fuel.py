"""Fuel prices from the European Commission Weekly Oil Bulletin (national average pump prices, taxes incl.).

https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en – the "latest prices with taxes" XLSX
is parsed with the standard library (an XLSX file is a zip of XML documents).
"""

from __future__ import annotations

import io
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from datetime import date, timedelta

from ..http import BaseHttp
from ..models import FuelType

LATEST_WITH_TAXES = (
    "https://energy.ec.europa.eu/document/download/264c2d0f-f161-4ea3-a777-78faae59bea0_en"
)

COUNTRIES = {
    "Austria": "AT", "Belgium": "BE", "Bulgaria": "BG", "Croatia": "HR", "Cyprus": "CY", "Czechia": "CZ",
    "Denmark": "DK", "Estonia": "EE", "Finland": "FI", "France": "FR", "Germany": "DE", "Greece": "GR",
    "Hungary": "HU", "Ireland": "IE", "Italy": "IT", "Latvia": "LV", "Lithuania": "LT", "Luxembourg": "LU",
    "Malta": "MT", "Netherlands": "NL", "Poland": "PL", "Portugal": "PT", "Romania": "RO", "Slovakia": "SK",
    "Slovenia": "SI", "Spain": "ES", "Sweden": "SE",
}
# Column letter -> fuel. Euro-super 95, automotive gas oil, LPG (prices in EUR per 1000 l).
COLUMNS: dict[str, FuelType] = {"B": "pb95", "C": "diesel", "G": "lpg"}
PB98_OVER_PB95 = 1.07  # The bulletin has no 98-octane series; typical premium over 95.
_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


@dataclass
class FuelPrices:
    as_of: date | None
    eur_per_litre: dict[str, dict[str, float]]  # country -> fuel -> EUR/l
    eu_average: dict[str, float] = field(default_factory=dict)
    source: str = "EC Weekly Oil Bulletin"

    def to_dict(self) -> dict:
        return {"schema": 1, "as_of": self.as_of.isoformat() if self.as_of else None, "source": self.source,
                "unit": "EUR/l", "prices": self.eur_per_litre, "eu_average": self.eu_average}

    @classmethod
    def from_dict(cls, d: dict) -> FuelPrices:
        return cls(date.fromisoformat(d["as_of"]) if d.get("as_of") else None, d["prices"],
                   d.get("eu_average", {}), d.get("source", "EC Weekly Oil Bulletin"))

    def price_eur(self, country: str | None, fuel: FuelType) -> tuple[float, bool]:
        """(EUR/l, exact) – falls back to the EU average for countries outside the bulletin."""
        base_fuel: FuelType = "pb95" if fuel == "pb98" else fuel
        mult = PB98_OVER_PB95 if fuel == "pb98" else 1.0
        row = self.eur_per_litre.get((country or "").upper())
        if row and base_fuel in row:
            return row[base_fuel] * mult, fuel != "pb98"
        return self.eu_average.get(base_fuel, 1.8) * mult, False


def parse_bulletin_xlsx(blob: bytes) -> FuelPrices:
    z = zipfile.ZipFile(io.BytesIO(blob))
    strings = [
        "".join(t.text or "" for t in si.iter(f"{{{_NS['m']}}}t"))
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", _NS)
    ]
    sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    as_of: date | None = None
    prices: dict[str, dict[str, float]] = {}
    eu_avg: dict[str, float] = {}
    for row in sheet.iter(f"{{{_NS['m']}}}row"):
        cells: dict[str, str] = {}
        for c in row.findall("m:c", _NS):
            v = c.find("m:v", _NS)
            if v is None or v.text is None:
                continue
            val = strings[int(v.text)] if c.get("t") == "s" else v.text
            col = "".join(ch for ch in c.get("r", "") if ch.isalpha())
            cells[col] = val
        label = cells.get("A", "").strip()
        if as_of is None and label.replace(".", "").isdigit() and float(label) > 30000:
            as_of = date(1899, 12, 30) + timedelta(days=int(float(label)))
            continue
        target: dict[str, float] | None = None
        if label in COUNTRIES:
            target = prices.setdefault(COUNTRIES[label], {})
        elif "EUR27" in label:
            target = eu_avg
        if target is None:
            continue
        for col, fuel in COLUMNS.items():
            try:
                target[fuel] = float(cells[col]) / 1000.0
            except (KeyError, ValueError):
                pass
    return FuelPrices(as_of, prices, eu_avg)


class OilBulletin:
    def __init__(self, http: BaseHttp, url: str = LATEST_WITH_TAXES) -> None:
        self.http = http
        self.url = url

    async def prices(self) -> FuelPrices:
        blob = await self.http.get_bytes(self.url, ttl=12 * 3600)
        return parse_bulletin_xlsx(blob)
