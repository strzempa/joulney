"""Charging at home on a dynamic tariff: the cheapest quarter hours before departure that fill the battery.

With a fixed tariff the home price is the tariff's (cheapest window's) price. With a day-ahead tariff the car
charges in the cheapest slots of the day before departure, so the price is their average, not the single
cheapest quarter hour. Hours beyond what the market has published use the typical day of the last week.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from ..models import DynamicTariff

WINDOW_H = 24  # the car is plugged in at home at most this long before leaving
HOME_KW = 11.0  # a wallbox; the car's own on-board charger may be slower
SLOT = timedelta(minutes=15)
MIN_KWH = 5.0


@dataclass
class HomeCharge:
    price: float  # average price per kWh from the grid in the slots used, tariff currency
    kwh: float  # from the grid
    runs: list[tuple[datetime, datetime]]  # the slots used, merged into runs
    live: bool  # every slot used is published (else partly the typical day)
    currency: str


def home_charge(tariff: DynamicTariff, depart: datetime, battery_kwh: float, start_soc_pct: float,
                efficiency: float, ac_kw: float, not_before: datetime | None = None) -> HomeCharge:
    """The cheapest slots in the WINDOW_H before ``depart`` that charge the battery from about 20% to
    ``start_soc_pct`` (what an overnight charge usually adds)."""
    kwh = max(MIN_KWH, battery_kwh * max(start_soc_pct - 20.0, 10.0) / 100 / efficiency)
    kw = max(1.0, min(HOME_KW, ac_kw))
    end = depart.replace(minute=(depart.minute // 15) * 15, second=0, microsecond=0)
    slots = [end - SLOT * (i + 1) for i in range(WINDOW_H * 4)]
    if not_before is not None:  # leaving soon: only the hours still ahead
        slots = [t for t in slots if t + SLOT > not_before] or slots[:1]
    need = min(len(slots), math.ceil(kwh / (kw * SLOT.total_seconds() / 3600)))
    chosen = sorted(sorted(slots, key=tariff.price_at)[:need])
    per_slot = kwh / need
    price = sum(tariff.price_at(t) for t in chosen) * per_slot / kwh
    runs: list[tuple[datetime, datetime]] = []
    for t in chosen:
        # a single dearer quarter hour between two cheap runs: one window to set in the car (it pauses there)
        if runs and t - runs[-1][1] <= SLOT:
            runs[-1] = (runs[-1][0], t + SLOT)
        else:
            runs.append((t, t + SLOT))
    return HomeCharge(price, kwh, runs, all(tariff.known(t) for t in chosen), tariff.currency)


def home_price(v: object, depart: datetime, now: datetime | None = None) -> tuple[float, HomeCharge | None]:
    """The price per kWh a plug-in pays at home (tariff currency), with the slots when it is dynamic."""
    t = v.home_tariff  # type: ignore[attr-defined]
    if isinstance(t, DynamicTariff) and t.series:
        hc = home_charge(t, depart, v.battery_kwh, v.start_soc_pct,  # type: ignore[attr-defined]
                         v.home_charge_efficiency, v.ac_max_kw, now)  # type: ignore[attr-defined]
        return hc.price, hc
    return t.cheapest_price(), None
