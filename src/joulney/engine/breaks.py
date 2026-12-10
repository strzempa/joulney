"""Breaks you would take anyway.

Nobody drives five hours straight: with a break every couple of hours of driving the time comparison is fair –
a charging or refuelling stop is such a break, so an EV that charges for 25 minutes after two hours loses
nothing there, while a petrol car that drives the same two hours stops for a break too. Breaks are added to
the planned legs (later times shift); the charging plan itself does not change.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .legs import LegResult, Stop

MIN_REMAINING_MIN = 20.0  # with less driving left to the destination, nobody stops


@dataclass
class Break:
    route_km: float
    at: datetime
    minutes: float
    after_min: float  # driving since the last rest


def apply_breaks(leg: LegResult, every_h: float, minutes: float) -> LegResult:
    """The leg with breaks. A stop counts as one once you have driven at least half the interval (a shorter
    stop is stretched to ``minutes``); with no stop in time a break of ``minutes`` is added on the way."""
    if every_h <= 0 or minutes <= 0:
        return leg
    every = every_h * 60
    breaks: list[Break] = []
    stops: list[Stop] = []
    added = 0.0  # minutes of breaks so far – everything after shifts by this
    rest = 0.0  # drive minutes at the last rest
    prev_km, prev_drive, stopped = 0.0, 0.0, 0.0

    def fill(until_drive: float, until_km: float, final: bool) -> None:
        nonlocal rest, added
        while until_drive - rest > every:
            at_drive = rest + every
            if final and until_drive - at_drive < MIN_REMAINING_MIN:
                break
            frac = (at_drive - prev_drive) / (until_drive - prev_drive) if until_drive > prev_drive else 0.0
            breaks.append(Break(prev_km + frac * (until_km - prev_km),
                                leg.depart + timedelta(minutes=at_drive + stopped + added), minutes, every))
            added += minutes
            rest = at_drive

    for s in leg.stops:
        drive = (s.arrive - leg.depart).total_seconds() / 60 - stopped
        fill(drive, s.route_km, final=False)
        shift = timedelta(minutes=added)
        shifted = replace(s, arrive=s.arrive + shift, depart=s.depart + shift)
        due = drive - rest >= every / 2
        if due or s.minutes >= minutes:
            stretch = max(0.0, minutes - s.minutes) if due else 0.0
            if stretch:
                shifted = replace(shifted, depart=shifted.depart + timedelta(minutes=stretch), rest_min=stretch)
                added += stretch
            rest = drive
        stops.append(shifted)
        stopped += s.minutes
        prev_km, prev_drive = s.route_km, drive
    fill(leg.drive_min, max(prev_km, leg.distance_km), final=True)
    if not added:
        return leg
    return replace(leg, stops=stops, breaks=breaks, break_min=added, arrive=leg.arrive + timedelta(minutes=added))
