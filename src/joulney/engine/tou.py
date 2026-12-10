"""Time-of-day prices at public chargers (e.g. a night tariff): what a stop already saves in the cheaper hours,
or whether waiting a little for them pays off. Advice only – the plan keeps its times."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from ..models import EnergyTariff, TimeWindow

MAX_WAIT_MIN = 60  # look this far ahead for cheaper hours
STEP_MIN = 5
MIN_DIFF = 0.005  # per kWh, in the tariff's currency
MIN_SAVING_EUR = 0.5  # smaller differences are not mentioned
DAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


@dataclass
class TariffNote:
    kind: Literal["cheap_now", "wait"]
    price: float  # trip currency per kWh: the usual price (cheap_now) or the price at plug-in (wait)
    cheaper: float  # trip currency per kWh in the cheaper hours
    window: str  # e.g. "22:00-00:00"
    days: str  # "" = every day, else e.g. "mon-fri"
    saving: float  # trip currency, for this stop
    at: datetime | None = None  # wait: when the cheaper price starts
    wait_min: float = 0.0
    worth: bool = False  # wait: the saving beats the value of the time waited


def window_at(tariff: EnergyTariff, t: datetime) -> tuple[TimeWindow, float] | None:
    for w, p in tariff.windows:
        if w.contains(t):
            return w, p
    return None


def days_label(w: TimeWindow) -> str:
    d = sorted(w.days)
    if len(d) == 7:
        return ""
    if d == list(range(d[0], d[-1] + 1)):
        return f"{DAY_NAMES[d[0]]}-{DAY_NAMES[d[-1]]}" if len(d) > 1 else DAY_NAMES[d[0]]
    return ",".join(DAY_NAMES[x] for x in d)


def span(tariff: EnergyTariff, t: datetime) -> str:
    """The run of minutes around ``t`` at ``t``'s price, as "22:00-07:00" (windows may be split at midnight)."""
    p = tariff.price_at(t)
    a = b = t.replace(second=0, microsecond=0)
    for _ in range(24 * 60):
        if abs(tariff.price_at(a - timedelta(minutes=1)) - p) > MIN_DIFF:
            break
        a -= timedelta(minutes=1)
    for _ in range(24 * 60):
        b += timedelta(minutes=1)
        if abs(tariff.price_at(b) - p) > MIN_DIFF:
            break
    return f"{a:%H:%M}-{b:%H:%M}"


def next_cheaper(tariff: EnergyTariff, plug: datetime) -> datetime | None:
    """The first minute within MAX_WAIT_MIN after ``plug`` at which the price drops."""
    now = tariff.price_at(plug)
    for k in range(STEP_MIN, MAX_WAIT_MIN + STEP_MIN, STEP_MIN):
        if tariff.price_at(plug + timedelta(minutes=k)) < now - MIN_DIFF:
            for m in range(k - STEP_MIN + 1, k + 1):
                t = plug + timedelta(minutes=m)
                if tariff.price_at(t) < now - MIN_DIFF:
                    return t
    return None


def stop_note(
    tariff: object,
    plug: datetime,
    kwh_grid: float,
    energy_cost: float,
    money: Callable[[float, str], float],
    value_per_min: float,
) -> TariffNote | None:
    """``cheap_now``: the stop falls (at least partly) in cheaper hours – what that saves against the usual price.
    ``wait``: cheaper hours start within MAX_WAIT_MIN – what plugging in then would save, and if that is worth it."""
    if not isinstance(tariff, EnergyTariff) or not tariff.windows or kwh_grid <= 0:
        return None
    cur = tariff.currency
    floor = money(MIN_SAVING_EUR, "EUR")
    usual = kwh_grid * tariff.price
    if energy_cost < usual - 1e-6:  # charged in cheaper hours (all or part of the session)
        hit = window_at(tariff, plug)
        if hit is None:  # they started during the session
            at = next_cheaper(tariff, plug)
            hit = window_at(tariff, at) if at else None
        saving = money(usual - energy_cost, cur)
        if hit is None or saving < floor:
            return None
        w, p = hit
        t = plug if window_at(tariff, plug) else next_cheaper(tariff, plug) or plug
        return TariffNote("cheap_now", money(tariff.price, cur), money(p, cur), span(tariff, t), days_label(w), saving)
    at = next_cheaper(tariff, plug)
    hit = window_at(tariff, at) if at else None
    if at is None or hit is None:
        return None
    w, p = hit
    saving = money(energy_cost - kwh_grid * p, cur)
    if saving < floor:
        return None
    wait = (at - plug).total_seconds() / 60
    return TariffNote("wait", money(tariff.price_at(plug), cur), money(p, cur), span(tariff, at), days_label(w), saving,
                      at, wait, saving >= wait * value_per_min)
