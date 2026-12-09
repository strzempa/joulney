"""Charging-session simulation (charging curve, cold pack, AC losses, time-of-use price)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from ..models import Charger, EVProfile
from .physics import (
    AC_COLD_HEATER_KW,
    AC_EFFICIENCY,
    DC_EFFICIENCY,
    curve_kw,
    dc_temp_factor,
)


@dataclass
class ChargeSession:
    start: datetime
    done: datetime
    soc_from_pct: float
    soc_to_pct: float
    kwh_battery: float
    kwh_grid: float
    energy_cost: float  # in charger currency, excl. session & idle fees
    currency: str

    @property
    def minutes(self) -> float:
        return (self.done - self.start).total_seconds() / 60

    @property
    def avg_kw(self) -> float:
        h = self.minutes / 60
        return self.kwh_battery / h if h > 0 else 0.0


def simulate_charge(
    ev: EVProfile,
    charger: Charger,
    start: datetime,
    soc_from_pct: float,
    soc_to_pct: float,
    battery_temp_c: float,
    ambient_c: float,
    step_pct: float = 0.5,
) -> ChargeSession:
    t = start
    soc = soc_from_pct
    kwh_batt = kwh_grid = cost = 0.0
    temp = battery_temp_c
    while soc < soc_to_pct - 1e-9:
        d = min(step_pct, soc_to_pct - soc)
        kwh = ev.battery_kwh * d / 100
        if charger.kind == "DC":
            p = min(charger.power_kw, curve_kw(ev.charge_curve, soc)) * dc_temp_factor(temp)
            p = max(p, 1.0)
            hours = kwh / p
            grid = kwh / DC_EFFICIENCY
            temp = min(30.0, temp + 15.0 * hours)  # pack self-heats while fast charging
        else:
            p_in = min(charger.power_kw, ev.ac_max_kw)
            heater = AC_COLD_HEATER_KW if ambient_c < 0 and temp < 5 else 0.0
            p_batt = max(0.3, p_in * AC_EFFICIENCY - heater)
            hours = kwh / p_batt
            grid = p_in * hours
            temp = min(15.0, temp + 2.0 * hours)
        cost += grid * charger.tariff.price_at(t)
        kwh_batt += kwh
        kwh_grid += grid
        t += timedelta(hours=hours)
        soc += d
    return ChargeSession(start, t, soc_from_pct, soc_to_pct, kwh_batt, kwh_grid, cost, charger.currency)
