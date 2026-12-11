"""Dynamic electricity prices for Poland: PSE "RCE" market price (15-minute resolution, published D-1).

Retail dynamic tariffs are typically RCE + distribution/margin adders + VAT, which the user configures.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from ..http import BaseHttp, FetchError
from ..models import DynamicTariff

PSE_RCE = "https://api.raporty.pse.pl/api/rce-pln"
PL_TZ = ZoneInfo("Europe/Warsaw")


class PSE:
    def __init__(self, http: BaseHttp) -> None:
        self.http = http

    async def rce_pln_mwh(self, day: date) -> dict[datetime, float]:
        data = await self.http.get_json(
            PSE_RCE, {"$filter": f"business_date eq '{day.isoformat()}'"}, ttl=6 * 3600
        )
        out: dict[datetime, float] = {}
        for row in data.get("value", []):
            # dtime is the END of the 15-minute period in local time.
            end = datetime.fromisoformat(row["dtime"]).replace(tzinfo=PL_TZ)
            out[end - timedelta(minutes=15)] = float(row["rce_pln"])
        return out

    async def dynamic_tariff(
        self,
        days: list[date],
        adder_pln_kwh: float = 0.45,
        vat: float = 0.23,
        tz: ZoneInfo = PL_TZ,
    ) -> DynamicTariff:
        series: dict[datetime, float] = {}
        for d in days:
            try:
                for k, v in (await self.rce_pln_mwh(d)).items():
                    series[k.astimezone(tz)] = (max(v, 0.0) / 1000 + adder_pln_kwh) * (1 + vat)
            except FetchError:
                continue
        if not series:  # nothing published yet for those days: use the last few days as a profile
            today = datetime.now(PL_TZ).date()
            for back in range(0, 3):
                try:
                    for k, v in (await self.rce_pln_mwh(today - timedelta(days=back))).items():
                        series[k.astimezone(tz)] = (max(v, 0.0) / 1000 + adder_pln_kwh) * (1 + vat)
                except FetchError:
                    continue
        avg = sum(series.values()) / len(series) if series else 1.0
        return DynamicTariff(series, "PLN", fallback=avg, label="PSE RCE + adders")


# ---------------------------------------------------------------- day-ahead prices of other bidding zones
ENERGY_CHARTS = "https://api.energy-charts.info/price"
DEFAULT_MARKET_SNAPSHOT_URL = "https://strzempa.github.io/joulney/data/market.json"
# Zones Energy-Charts publishes under CC BY 4.0 (SMARD): only these may go into the public snapshot. Other
# zones are "for private and internal use only" – the CLI and Home Assistant fetch them for their own user.
OPEN_ZONES = ("AT", "BE", "CH", "CZ", "DE-LU", "DK1", "DK2", "FR", "IT-North", "NL", "NO2", "PL", "SE4", "SI")
SNAPSHOT_DAYS = 14
# Household VAT on electricity (approximate, 2026); the user can set their own.
VAT = {"AT": 0.20, "BE": 0.06, "BG": 0.20, "CH": 0.081, "CZ": 0.21, "DE": 0.19, "DK": 0.25, "EE": 0.24,
       "ES": 0.21, "FI": 0.255, "FR": 0.20, "GR": 0.06, "HR": 0.13, "HU": 0.27, "IT": 0.10, "LT": 0.21,
       "LU": 0.08, "LV": 0.21, "NL": 0.21, "NO": 0.25, "PL": 0.23, "PT": 0.23, "RO": 0.21, "RS": 0.20,
       "SE": 0.25, "SI": 0.22, "SK": 0.23}
DEFAULT_ADDER_EUR = 0.15  # grid fees, levies and the supplier's margin per kWh, before VAT, when not given
SAME = ("AT", "BE", "BG", "CH", "CZ", "EE", "ES", "FI", "FR", "GR", "HR", "HU", "LT", "LV", "ME", "NL", "PL",
        "PT", "RO", "RS", "SI", "SK")


def zone_for(cc: str | None, lat: float | None = None, lon: float | None = None) -> str | None:
    """The day-ahead bidding zone of a place (split countries by rough borders)."""
    cc = (cc or "").upper()
    if cc in ("DE", "LU"):
        return "DE-LU"
    if cc in SAME:
        return cc
    if lat is None or lon is None:
        return {"DK": "DK1", "SE": "SE3", "NO": "NO1", "IT": "IT-North"}.get(cc)
    if cc == "DK":
        return "DK1" if lon < 11.0 else "DK2"
    if cc == "SE":
        return "SE1" if lat >= 65.5 else "SE2" if lat >= 61.5 else "SE3" if lat >= 57.3 else "SE4"
    if cc == "NO":
        if lat >= 65.0:
            return "NO4"
        if lat >= 62.3:
            return "NO3"
        if lon < 7.5 and lat >= 59.6:
            return "NO5"
        return "NO2" if lat < 59.6 and lon < 9.0 else "NO1"
    if cc == "IT":
        if lon < 10.0 and lat < 41.5:
            return "IT-Sardinia"
        if lat < 38.3:
            return "IT-Sicily"
        return "IT-North" if lat >= 44.0 else "IT-Centre-North" if lat >= 42.5 else \
            "IT-Centre-South" if lat >= 41.0 else "IT-South"
    return None


def parse_energy_charts(data: dict) -> dict[datetime, float]:
    """{interval start (UTC): EUR/MWh}; hourly prices are spread over their four quarter hours."""
    t, p = data.get("unix_seconds") or [], data.get("price") or []
    out: dict[datetime, float] = {}
    if len(t) < 2:
        return out
    step = min(b - a for a, b in zip(t, t[1:], strict=False) if b > a) if len(t) > 1 else 900
    for ts, v in zip(t, p, strict=False):
        if v is None:
            continue
        for q in range(0, max(step, 900), 900):
            out[datetime.fromtimestamp(ts + q, UTC)] = float(v)
    return out


class EnergyCharts:
    """Day-ahead prices per bidding zone from Energy-Charts (Fraunhofer ISE; ENTSO-E / SMARD data), no key.
    Rate limited – one request per zone and plan, cached."""

    def __init__(self, http: BaseHttp, snapshot_url: str | None = None) -> None:
        self.http = http
        self.snapshot_url = snapshot_url

    async def eur_mwh(self, zone: str, start: date, end: date) -> tuple[dict[datetime, float], str]:
        """Prices and their source; from the snapshot when there is one (the browser cannot ask directly)."""
        if self.snapshot_url:
            snap = await self.http.get_json(self.snapshot_url, ttl=3 * 3600)
            z = (snap.get("zones") or {}).get(zone)
            if z:
                return from_snapshot(z), f"Energy-Charts / ENTSO-E day-ahead {zone} ({snap.get('date', '')})"
        data = await self.http.get_json(ENERGY_CHARTS, {"bzn": zone, "start": start.isoformat(),
                                                        "end": end.isoformat()}, ttl=3 * 3600)
        out = parse_energy_charts(data)
        if not out:
            raise FetchError(f"no day-ahead prices for {zone}")
        return out, f"Energy-Charts / ENTSO-E day-ahead {zone}"


def to_snapshot(series: dict[datetime, float]) -> dict:
    """Hourly averages: {"start": unix, "step": 3600, "eur_mwh": [...]} (None where missing)."""
    hours: dict[int, list[float]] = {}
    for k, v in series.items():
        hours.setdefault(int(k.timestamp()) // 3600 * 3600, []).append(v)
    if not hours:
        return {"start": 0, "step": 3600, "eur_mwh": []}
    a, b = min(hours), max(hours)
    vals = [round(sum(hours[h]) / len(hours[h]), 2) if h in hours else None for h in range(a, b + 1, 3600)]
    return {"start": a, "step": 3600, "eur_mwh": vals}


def from_snapshot(z: dict) -> dict[datetime, float]:
    return parse_energy_charts({"unix_seconds": [z["start"] + i * z["step"] for i in range(len(z["eur_mwh"]))],
                                "price": z["eur_mwh"]})
