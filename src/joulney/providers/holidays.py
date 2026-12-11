"""Public and school holidays of European countries from the OpenHolidays API (openholidaysapi.org, ODbL 1.0).

`snapshot()` turns them into the compact `data/holidays.json` the queue estimate reads: for each country the
share of its regions (Länder, cantons, voivodeships…) that has a public holiday on a day, and runs of days
with the share of regions on school holidays. Overseas territories and school zones that only group regions
are left out of the shares.
"""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Any

from ..http import BaseHttp, FetchError

API = "https://openholidaysapi.org/"
SOURCE = "OpenHolidays API (openholidaysapi.org), ODbL 1.0"
COUNTRIES = ("AD", "AL", "AT", "BE", "BG", "CH", "CZ", "DE", "EE", "ES", "FR", "HR", "HU", "IE", "IT", "LI",
             "LT", "LU", "LV", "MC", "MD", "MT", "NL", "PL", "PT", "RO", "RS", "SE", "SI", "SK", "SM")
SKIP_CATEGORY = ("overseas", "zone")
MIN_PUBLIC = 5  # a year with fewer nationwide holidays in the data counts as missing
SUMMER_SHARE = 0.5  # a year whose summer school holidays reach this share of regions counts as known


def _top(code: str) -> str:
    return "-".join(code.split("-")[:2])


def _dates(a: date, b: date) -> list[date]:
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


def _shares(entries: list[dict[str, Any]], regions: set[str]) -> dict[date, float]:
    """Share of the country's regions covered on each day (nationwide = all)."""
    on: dict[date, set[str]] = {}
    for e in entries:
        if e.get("nationwide") or not regions:
            who = regions or {"*"}
        else:
            who = {_top(s["code"]) for s in e.get("subdivisions") or []} & regions
        if not who:
            continue
        for d in _dates(date.fromisoformat(e["startDate"]), date.fromisoformat(e["endDate"])):
            on.setdefault(d, set()).update(who)
    n = len(regions) or 1
    return {d: round(min(1.0, len(w) / n) * 20) / 20 for d, w in on.items()}


def _runs(share: dict[date, float]) -> list[list[Any]]:
    out: list[list[Any]] = []
    for d in sorted(share):
        s = share[d]
        if s <= 0:
            continue
        if out and out[-1][2] == s and date.fromisoformat(out[-1][1]) + timedelta(days=1) == d:
            out[-1][1] = d.isoformat()
        else:
            out.append([d.isoformat(), d.isoformat(), s])
    return out


def country_entry(subdivisions: list[dict[str, Any]], public: list[dict[str, Any]],
                  school: list[dict[str, Any]], years: range) -> dict[str, Any]:
    regions = {s["code"] for s in subdivisions
               if not any(k in " ".join(c.get("text", "") for c in s.get("category") or []).lower()
                          for k in SKIP_CATEGORY)}
    pub = _shares(public, regions)
    sch = _shares(school, regions)
    nationwide = {y: sum(1 for d, s in pub.items() if d.year == y and s >= 0.5) for y in years}
    summer = {y: max((s for d, s in sch.items() if d.year == y and 6 <= d.month <= 9), default=0.0)
              for y in years}
    return {
        "regions": len(regions),
        "public_years": [y for y in years if nationwide[y] >= MIN_PUBLIC],
        "school_years": [y for y in years if summer[y] >= SUMMER_SHARE],
        "public": [[d.isoformat(), s] for d, s in sorted(pub.items()) if s > 0],
        "school": _runs(sch),
    }


async def snapshot(http: BaseHttp, first_year: int, years: int = 3,
                   countries: tuple[str, ...] = COUNTRIES) -> dict[str, Any]:
    span = range(first_year, first_year + years)
    a, b = date(first_year - 1, 12, 1), date(first_year + years - 1, 12, 31)
    out: dict[str, Any] = {}
    for cc in countries:
        q = {"countryIsoCode": cc, "languageIsoCode": "EN"}
        try:
            subs = await http.get_json(API + "Subdivisions", q, ttl=0)
            pub, sch = [], []
            for y0 in range(a.year, b.year + 1):  # the API returns at most about three years per call
                rng = {**q, "validFrom": max(a, date(y0, 1, 1)).isoformat(), "validTo": date(y0, 12, 31).isoformat()}
                pub += await http.get_json(API + "PublicHolidays", rng, ttl=0)
                sch += await http.get_json(API + "SchoolHolidays", rng, ttl=0)
                await asyncio.sleep(0.2)
        except FetchError:
            continue
        out[cc] = country_entry(subs or [], pub, sch, span)
    return {"schema": 1, "source": SOURCE, "updated": date.today().isoformat(), "countries": out}
