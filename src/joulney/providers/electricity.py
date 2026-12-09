"""Dynamic electricity prices for Poland: PSE "RCE" market price (15-minute resolution, published D-1).

Retail dynamic tariffs are typically RCE + distribution/margin adders + VAT, which the user configures.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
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
