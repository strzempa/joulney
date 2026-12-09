"""Exchange rates from the National Bank of Poland (table A, mid rates; covers ~30 currencies)."""

from __future__ import annotations

from dataclasses import dataclass

from ..http import BaseHttp

NBP_TABLE_A = "https://api.nbp.pl/api/exchangerates/tables/A/"


@dataclass
class Rates:
    pln_per_unit: dict[str, float]
    as_of: str = ""
    source: str = "NBP table A"

    def convert(self, amount: float, src: str, dst: str) -> float:
        src, dst = src.upper(), dst.upper()
        if src == dst:
            return amount
        try:
            return amount * self.pln_per_unit[src] / self.pln_per_unit[dst]
        except KeyError as err:
            raise ValueError(f"No exchange rate for {err.args[0]}") from err


class NBP:
    def __init__(self, http: BaseHttp) -> None:
        self.http = http

    async def rates(self) -> Rates:
        data = await self.http.get_json(NBP_TABLE_A, {"format": "json"}, ttl=6 * 3600)
        table = data[0]
        rates = {r["code"]: float(r["mid"]) for r in table["rates"]}
        rates["PLN"] = 1.0
        return Rates(rates, table.get("effectiveDate", ""))
