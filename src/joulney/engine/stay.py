"""Destination stay: overnight drain (incl. Sentry Mode), frozen capacity and AC-vs-DC charging decision
with idle-fee optimisation (when to plug in / unplug)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ..models import Charger, EVProfile, Stay
from .charging import simulate_charge
from .context import Ctx
from .physics import cold_capacity_loss_pct

STANDBY_COLD_FACTOR_PER_C = 0.02
PLUG_WALK_MIN = 10


@dataclass
class DrainEstimate:
    hours: float
    min_temp_c: float
    standby_pct: float
    sentry_pct: float
    cold_capacity_pct: float  # reversible, displayed SoC drop

    @property
    def total_no_sentry(self) -> float:
        return self.standby_pct

    @property
    def total_with_sentry(self) -> float:
        return self.standby_pct + self.sentry_pct


@dataclass
class StayOption:
    key: str
    charger: Charger | None
    plug_in: datetime | None = None
    charge_done: datetime | None = None
    unplug: datetime | None = None
    soc_arrival_pct: float = 0.0
    soc_target_pct: float = 0.0
    soc_departure_pct: float = 0.0
    kwh_grid: float = 0.0
    energy_cost: float = 0.0
    idle_fee: float = 0.0
    session_fee: float = 0.0
    idle_intervals: list[tuple[datetime, datetime]] = field(default_factory=list)
    naive: bool = False
    total_with_followup: float = 0.0  # destination cost + follow-up (return leg / home refill)
    followup_minutes: float = 0.0
    feasible: bool = True

    @property
    def cost(self) -> float:
        return self.energy_cost + self.idle_fee + self.session_fee


@dataclass
class StayResult:
    arrive: datetime
    depart: datetime
    parking: str
    drain: DrainEstimate
    sentry: bool
    soc_arrival_pct: float
    options: list[StayOption]
    best: StayOption
    naive_by_charger: dict[str, StayOption] = field(default_factory=dict)


def estimate_drain(ctx: Ctx, ev: EVProfile, stay: Stay, lat: float, lon: float,
                   start: datetime, end: datetime) -> DrainEstimate:
    hours = max(0.0, (end - start).total_seconds() / 3600)
    if stay.parking == "garage":
        temps = [stay.garage_temp_c]
    else:
        temps, t = [], start
        while t <= end:
            temps.append(ctx.weather.at(lat, lon, t).temp_c)
            t += timedelta(hours=1)
        temps = temps or [ctx.weather.at(lat, lon, start).temp_c]
    avg = sum(temps) / len(temps)
    standby_kw = ev.standby_w / 1000 * (1 + STANDBY_COLD_FACTOR_PER_C * max(0.0, -avg))
    return DrainEstimate(
        hours=hours,
        min_temp_c=min(temps),
        standby_pct=ev.pct(standby_kw * hours),
        sentry_pct=ev.pct(ev.sentry_w / 1000 * hours),
        cold_capacity_pct=cold_capacity_loss_pct(min(temps)),
    )


def _drain_pct_between(ev: EVProfile, stay: Stay, drain: DrainEstimate, a: datetime, b: datetime) -> float:
    if drain.hours <= 0 or b <= a:
        return 0.0
    per_h = (drain.total_with_sentry if stay.sentry else drain.total_no_sentry) / drain.hours
    return per_h * (b - a).total_seconds() / 3600


def _next_awake(stay: Stay, t: datetime, limit: datetime) -> datetime | None:
    x = t
    while x <= limit:
        if stay.is_awake(x):
            return x
        x += timedelta(minutes=15)
    return None


def _ceil15(t: datetime) -> datetime:
    extra = (15 - t.minute % 15) % 15
    return (t + timedelta(minutes=extra)).replace(second=0, microsecond=0)


def plan_stay(
    ctx: Ctx,
    ev: EVProfile,
    stay: Stay,
    lat: float,
    lon: float,
    arrive: datetime,
    depart: datetime,
    soc_arrival_pct: float,
    followup: Callable[[float], tuple[float, float, bool]],
) -> StayResult:
    """followup(soc_departure_pct) -> (cost in trip currency, minutes, feasible) of whatever comes next
    (return leg + home refill, or home refill only)."""
    drain = estimate_drain(ctx, ev, stay, lat, lon, arrive, depart)
    options: list[StayOption] = []
    cache: dict[int, tuple[float, float, bool]] = {}

    def follow(soc: float) -> tuple[float, float, bool]:
        k = round(soc)
        if k not in cache:
            cache[k] = followup(float(k))
        return cache[k]

    # Option 0: do not charge at the destination.
    soc_dep = soc_arrival_pct - _drain_pct_between(ev, stay, drain, arrive, depart)
    fc, fm, ok = follow(soc_dep)
    options.append(StayOption("none", None, soc_arrival_pct=soc_arrival_pct, soc_target_pct=soc_arrival_pct,
                              soc_departure_pct=soc_dep, total_with_followup=fc, followup_minutes=fm,
                              feasible=ok and soc_dep >= ev.min_soc_pct / 2 - 1e-9))

    naive_by: dict[str, StayOption] = {}
    first_plug = arrive + timedelta(minutes=PLUG_WALK_MIN)
    for ch in stay.chargers:
        plug_candidates = {first_plug}
        for rule in ch.idle_fees:
            for w in rule.free_windows:
                plug_candidates |= _window_starts(w, arrive, depart)
        if hasattr(ch.tariff, "windows"):
            for w, _p in ch.tariff.windows:  # type: ignore[union-attr]
                plug_candidates |= _window_starts(w, arrive, depart)
        plug_candidates = {
            p for p in plug_candidates if first_plug <= p < depart and (p == first_plug or stay.is_awake(p))
        }

        for target in (80.0, 90.0, 100.0):
            for plug in sorted(plug_candidates):
                soc_plug = soc_arrival_pct - _drain_pct_between(ev, stay, drain, arrive, plug)
                if soc_plug >= target - 0.5:
                    continue
                amb = ctx.weather.at(lat, lon, plug).temp_c if stay.parking == "outdoor" else stay.garage_temp_c
                sess = simulate_charge(ev, ch, plug, soc_plug, target, battery_temp_c=amb, ambient_c=amb)
                done = sess.done
                unplugs = {depart - timedelta(minutes=5)}
                if done < depart:
                    aw = _next_awake(stay, _ceil15(done), depart)
                    if aw:
                        unplugs.add(aw)
                    for rule in ch.idle_fees:
                        for a, _b in rule.billed_intervals(plug, done, depart):
                            if a >= done and stay.is_awake(a):
                                unplugs.add(a)
                for unplug in sorted(unplugs):
                    if unplug <= plug:
                        continue
                    if unplug < done:
                        continue  # partial charging handled by lower targets
                    idle = ctx.money(ch.idle_fee(plug, done, unplug), ch.currency)
                    intervals = [iv for r in ch.idle_fees for iv in r.billed_intervals(plug, done, unplug)]
                    soc_d = target - _drain_pct_between(ev, stay, drain, unplug, depart)
                    fc, fm, ok = follow(soc_d)
                    opt = StayOption(
                        key=f"ac:{ch.name}",
                        charger=ch,
                        plug_in=plug,
                        charge_done=done,
                        unplug=unplug,
                        soc_arrival_pct=soc_arrival_pct,
                        soc_target_pct=target,
                        soc_departure_pct=soc_d,
                        kwh_grid=sess.kwh_grid,
                        energy_cost=ctx.money(sess.energy_cost, ch.currency),
                        idle_fee=idle,
                        session_fee=ctx.money(ch.session_fee, ch.currency),
                        idle_intervals=intervals,
                        naive=(plug == first_plug and unplug == depart - timedelta(minutes=5)),
                        followup_minutes=fm,
                        feasible=ok,
                    )
                    opt.total_with_followup = opt.cost + fc
                    options.append(opt)
                    if opt.naive and target == 100.0:
                        naive_by[ch.name] = opt
        if ch.name not in naive_by:
            naive = [o for o in options if o.charger is ch and o.naive]
            if naive:
                naive_by[ch.name] = max(naive, key=lambda o: o.soc_target_pct)

    feasible = [o for o in options if o.feasible] or options
    best = min(feasible, key=lambda o: (round(o.total_with_followup, 1), o.followup_minutes,
                                        0 if o.unplug is None else -o.unplug.timestamp()))
    return StayResult(arrive, depart, stay.parking, drain, stay.sentry, soc_arrival_pct, options, best, naive_by)


def _window_starts(w, start: datetime, end: datetime) -> set[datetime]:
    out: set[datetime] = set()
    day = start.replace(hour=0, minute=0, second=0, microsecond=0)
    while day <= end:
        cand = day.replace(hour=w.start.hour, minute=w.start.minute)
        if start <= cand <= end and cand.weekday() in w.days:
            out.add(cand)
        day += timedelta(days=1)
    return out
