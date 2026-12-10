"""Queues at chargers at peak times – an estimate, there is no open live occupancy data.

When: a built-in calendar of Polish peaks (long weekends with bridge days, Christmas, summer holidays and
their weekends, winter holidays, Friday afternoons) and the time of day. How bad: the site's size (charging
points from OSM / EIPA) and whether it sits at the motorway. The plan is not changed: the stop gets a
warning and, where one exists, a quieter site nearby (more points or away from the motorway).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import cache
from typing import Literal

PeakReason = Literal["before_long", "start_long", "end_long", "long", "xmas", "summer_weekend", "summer",
                     "ferie", "friday"]

BASE_MIN = {1: 10.0, 2: 25.0}  # expected wait at a typical motorway site of unknown size
OFF_MOTORWAY = 0.5  # away from the motorway fewer people stop
MOTORWAY_DETOUR_KM = 1.5
SHOW_MIN = 10.0  # warn from this expected wait
QUIETER_BY_MIN = 10.0  # an alternative must save this much in expectation (queue, detour, charging)
PEAK_TIME_VALUE = 4.0  # at a peak a minute is worth this many times the usual value of time (stress)
QUIET_MAX_KM = 30.0


@dataclass
class Quieter:
    name: str
    route_km: float
    detour_km: float
    power_kw: float
    stalls: int | None
    unit_price: float  # trip currency per kWh
    queue_min: float
    saves_min: float  # expected minutes saved (queue, detour and charging together)
    cost_delta: float  # trip currency for the same energy there
    level_pct: float  # arriving there
    operator: str | None = None
    lat: float | None = None
    lon: float | None = None


@dataclass
class QueueRisk:
    level: int  # 1 busy, 2 peak
    reason: PeakReason
    minutes: float  # expected wait
    stalls: int | None
    motorway: bool
    quieter: Quieter | None = None

    @property
    def low(self) -> int:
        return max(5, int(round(self.minutes * 0.5 / 5) * 5))

    @property
    def high(self) -> int:
        return max(self.low + 5, int(round(self.minutes * 1.5 / 5) * 5))


def easter(y: int) -> date:
    """Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month = (h + m - 7 * n + 114) // 31
    return date(y, month, (h + m - 7 * n + 114) % 31 + 1)


@cache
def pl_holidays(y: int) -> frozenset[date]:
    e = easter(y)
    fixed = [(1, 1), (1, 6), (5, 1), (5, 3), (8, 15), (11, 1), (11, 11), (12, 25), (12, 26)]
    if y >= 2025:
        fixed.append((12, 24))
    return frozenset([date(y, m, d) for m, d in fixed] + [e, e + timedelta(days=1), e + timedelta(days=49),
                                                          e + timedelta(days=60)])


def _off(d: date) -> bool:
    return d.weekday() >= 5 or d in pl_holidays(d.year)


@cache
def long_weekends(y: int) -> tuple[tuple[date, date], ...]:
    """Blocks of at least three days off (weekends, holidays and single bridge days between them)."""
    days = [date(y - 1, 12, 20) + timedelta(days=i) for i in range(380)]
    off = [_off(d) for d in days]
    for i in range(1, len(days) - 1):  # a single working day between two days off is taken off
        if not off[i] and off[i - 1] and off[i + 1] and any(days[i] + timedelta(days=k) in pl_holidays(
                (days[i] + timedelta(days=k)).year) for k in (-1, 1)):
            off[i] = True
    out, start = [], None
    for d, o in zip(days, off, strict=True):
        if o and start is None:
            start = d
        elif not o and start is not None:
            end = d - timedelta(days=1)
            if (end - start).days >= 2 and any(x in pl_holidays(x.year) for x in
                                               (start + timedelta(days=k) for k in range((end - start).days + 1))):
                out.append((start, end))
            start = None
    return tuple(out)


def peak(t: datetime) -> tuple[int, PeakReason] | None:
    """(level, reason) when the motorway chargers are usually busy (1) or at their peak (2), else None."""
    d, h = t.date(), t.hour + t.minute / 60
    for a, b in long_weekends(d.year) + long_weekends(d.year + 1):
        if d == a - timedelta(days=1) and 13 <= h < 22:
            return 2, "before_long"
        if d == a and 7 <= h < 17:
            return 2, "start_long"
        if d == b and 11 <= h < 21:
            return 2, "end_long"
        if a < d < b and 10 <= h < 18:
            return 1, "long"
    if d.month == 12 and 20 <= d.day <= 23 and 9 <= h < 21:
        return 2, "xmas"
    wd = d.weekday()
    if (d.month == 6 and d.day >= 25) or d.month in (7, 8):
        if (wd == 4 and 12 <= h < 21) or (wd == 5 and 7 <= h < 17):
            return 2, "summer_weekend"
        if wd == 6 and 12 <= h < 21:
            return 1, "summer_weekend"
        if 10 <= h < 18:
            return 1, "summer"
    winter = (d.month == 1 and d.day >= 15) or d.month == 2
    if winter and ((wd == 5 and 7 <= h < 14) or (wd == 4 and 14 <= h < 20)):
        return 1, "ferie"
    if wd == 4 and 14 <= h < 19:
        return 1, "friday"
    return None


def stall_factor(stalls: int | None) -> float:
    if stalls is None:
        return 1.0
    if stalls <= 2:
        return 1.5
    if stalls <= 4:
        return 1.2
    if stalls <= 8:
        return 0.8
    return 0.5


def queue_minutes(level: int, stalls: int | None, motorway: bool) -> float:
    return BASE_MIN[level] * stall_factor(stalls) * (1.0 if motorway else OFF_MOTORWAY)
