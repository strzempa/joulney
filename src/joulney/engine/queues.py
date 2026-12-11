"""Queues at chargers at peak times – an estimate, there is no open live occupancy data.

When: the calendar of the country the charger is in – long weekends with bridge days from its public holidays,
the weekends school holidays start and end in many of its regions, summer weekends, other school breaks,
Christmas, Friday afternoons – and of the driver's home country one level lower (people from home drive the
same way). Holidays come from OpenHolidays (data/holidays.json, share of regions per day); a year the data does
not cover falls back to fixed rules (Polish holidays, July and August). How bad: the site's size (charging
points from OSM / EIPA) and whether it sits at the motorway. The plan is not changed: the stop gets a
warning and, where one exists, a quieter site nearby (more points or away from the motorway).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import cache
from typing import Any, Literal

PeakReason = Literal["before_long", "start_long", "end_long", "long", "xmas", "summer_start", "summer_end",
                     "summer_weekend", "summer", "school_start", "school_end", "school", "friday"]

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
    country: str | None = None  # whose holidays, shown when not simply the driver's own at home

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


@cache
def common_holidays(y: int) -> frozenset[date]:
    """Holidays nearly all of Europe keeps – for a country or year the data does not cover."""
    e = easter(y)
    return frozenset([date(y, 1, 1), date(y, 5, 1), date(y, 12, 25), date(y, 12, 26), e + timedelta(days=1)])


SCHOOL_MIN = 0.25  # share of regions on school holidays that makes roads busier
SCHOOL_SHIFT = 0.25  # a weekend where this share starts (or ends) holidays is a peak
SUMMER_FULL = 0.5


class Calendar:
    """One country's holidays: share of its regions with a public holiday / on school holidays, per day."""

    def __init__(self, cc: str | None, entry: dict[str, Any] | None = None) -> None:
        self.cc = (cc or "").upper() or None
        e = entry or {}
        self.public = {date.fromisoformat(d): float(s) for d, s in e.get("public", [])}
        self.school: dict[date, float] = {}
        for a, b, s in e.get("school", []):
            d, end = date.fromisoformat(a), date.fromisoformat(b)
            while d <= end:
                self.school[d] = max(self.school.get(d, 0.0), float(s))
                d += timedelta(days=1)
        self.public_years = frozenset(e.get("public_years", []))
        self.school_years = frozenset(e.get("school_years", []))
        self._long: dict[int, tuple[tuple[date, date], ...]] = {}

    def holiday(self, d: date) -> bool:
        if d.year in self.public_years:
            return self.public.get(d, 0.0) >= 0.5
        return d in (pl_holidays(d.year) if self.cc == "PL" else common_holidays(d.year))

    def off(self, d: date) -> bool:
        return d.weekday() >= 5 or self.holiday(d)

    def school_share(self, d: date) -> float:
        if d.year in self.school_years:
            return self.school.get(d, 0.0)
        summer = date(d.year, 6, 25) <= d <= date(d.year, 8, 31) if self.cc == "PL" else d.month in (7, 8)
        if summer:
            return 1.0
        if self.cc == "PL" and ((d.month == 1 and d.day >= 15) or d.month == 2):  # four groups of voivodeships
            return SCHOOL_MIN
        return 0.0

    def long_weekends(self, y: int) -> tuple[tuple[date, date], ...]:
        """Blocks of at least three days off (weekends, holidays and single bridge days between them)."""
        if y in self._long:
            return self._long[y]
        days = [date(y - 1, 12, 20) + timedelta(days=i) for i in range(380)]
        off = [self.off(d) for d in days]
        for i in range(1, len(days) - 1):  # a single working day next to a holiday, between days off, is taken
            if not off[i] and off[i - 1] and off[i + 1] and any(self.holiday(days[i] + timedelta(days=k))
                                                                for k in (-1, 1)):
                off[i] = True
        out, start = [], None
        for d, o in zip(days, off, strict=True):
            if o and start is None:
                start = d
            elif not o and start is not None:
                end = d - timedelta(days=1)
                if (end - start).days >= 2 and any(self.holiday(start + timedelta(days=k))
                                                   for k in range((end - start).days + 1)):
                    out.append((start, end))
                start = None
        self._long[y] = tuple(out)
        return self._long[y]

    def peak(self, t: datetime) -> tuple[int, PeakReason] | None:
        """(level, reason) when the motorway chargers are usually busy (1) or at their peak (2), else None."""
        d, h = t.date(), t.hour + t.minute / 60
        for a, b in self.long_weekends(d.year) + self.long_weekends(d.year + 1):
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
        if wd >= 4:  # the weekend school holidays start or end in many regions
            thu = d - timedelta(days=wd - 3)
            mon = thu + timedelta(days=4)
            before, after = self.school_share(thu), self.school_share(mon)
            back = min(after, self.school_share(mon + timedelta(days=1)))  # some end on a Monday
            summer = 6 <= (mon if after > before else thu).month <= 9
            if after - before >= SCHOOL_SHIFT and ((wd == 4 and 12 <= h < 21) or (wd == 5 and 7 <= h < 17)):
                return 2, "summer_start" if summer else "school_start"
            if before - back >= SCHOOL_SHIFT:
                if wd == 6 and 11 <= h < 21:
                    return 2, "summer_end" if summer else "school_end"
                if wd == 5 and 11 <= h < 20:
                    return 1, "summer_end" if summer else "school_end"
        share = self.school_share(d)
        if 6 <= d.month <= 9 and share >= SCHOOL_MIN:
            full = share >= SUMMER_FULL
            if (wd == 4 and 12 <= h < 21) or (wd == 5 and 7 <= h < 17):
                return (2 if full else 1), "summer_weekend"
            if full and wd == 6 and 12 <= h < 21:
                return 1, "summer_weekend"
            if full and 10 <= h < 18:
                return 1, "summer"
        elif share >= SCHOOL_MIN and ((wd == 5 and 7 <= h < 14) or (wd == 4 and 14 <= h < 20)):
            return 1, "school"
        if wd == 4 and 14 <= h < 19:
            return 1, "friday"
        return None


class Holidays:
    """Calendars of the countries in data/holidays.json; any other country gets the fallback rules."""

    def __init__(self, data: dict[str, Any] | None = None) -> None:
        self.data = (data or {}).get("countries", {})
        self.source = (data or {}).get("source", "")
        self._cal: dict[str | None, Calendar] = {}

    def calendar(self, cc: str | None) -> Calendar:
        key = (cc or "").upper() or None
        if key not in self._cal:
            self._cal[key] = Calendar(key, self.data.get(key or ""))
        return self._cal[key]


@cache
def bundled_holidays() -> Holidays:
    from ..providers.community import bundled

    try:
        return Holidays(bundled("holidays.json"))
    except (OSError, ValueError):
        return Holidays()


def peak(t: datetime, cc: str | None = "PL", home: str | None = None,
         holidays: Holidays | None = None) -> tuple[int, PeakReason, str | None] | None:
    """(level, reason, country whose calendar it is) at a charger in `cc` for a driver from `home`.

    The home country's peaks count one level lower abroad: its holidaymakers are only part of the traffic."""
    hol = holidays or bundled_holidays()
    cc = (cc or home or "").upper() or None
    home = (home or "").upper() or None
    best: tuple[int, PeakReason, str | None] | None = None
    here = hol.calendar(cc).peak(t)
    if here is not None:
        best = (here[0], here[1], cc)
    if home and home != cc:
        p = hol.calendar(home).peak(t)
        if p is not None and p[0] - 1 >= 1 and p[1] != "friday" and (best is None or p[0] - 1 > best[0]):
            best = (p[0] - 1, p[1], home)
    return best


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
