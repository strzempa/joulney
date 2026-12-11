"""The plan out of Joulney: navigation links, a GPX file, a calendar and a schedule to send to passengers.

Every export works on one vehicle's plan (its own stops), optionally the variant with a night on the way.
Navigation:
- Google Maps: one link per leg with the stops as waypoints (at most GOOGLE_MAX_WAYPOINTS each; a longer leg
  gets more links, each continuing from the last stop of the previous one).
- Apple Maps and Waze take no waypoints in a link, so they get one link per hop (to the next stop).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import urlencode
from xml.sax.saxutils import escape

from .engine.night import cut_leg
from .geo import cumulative_km, point_at_km, resample
from .models import EVProfile, Location

if TYPE_CHECKING:
    from .engine.night import NightOption
    from .planner import PlanResult, VehiclePlan
    from .providers.routing import Route

GOOGLE_MAX_WAYPOINTS = 9
TRACK_STEP_KM = 0.5

Kind = Literal["start", "charge", "refuel", "break", "hotel", "end"]


@dataclass
class Waypoint:
    kind: Kind
    name: str
    lat: float
    lon: float
    arrive: datetime | None = None
    depart: datetime | None = None
    level_in: float | None = None
    level_out: float | None = None


@dataclass
class LegExport:
    index: int  # the plan's leg
    origin: Location
    destination: Location
    depart: datetime
    arrive: datetime
    points: list[Waypoint] = field(default_factory=list)  # start, stops and breaks in order, end
    shape: list[tuple[float, float]] = field(default_factory=list)
    back: bool = False  # the way home

    @property
    def nav(self) -> list[Waypoint]:
        """The points a navigation app should drive through (breaks are not places)."""
        return [p for p in self.points if p.kind != "break"]


TEXT = {
    "pl": {
        "start": "wyjazd: {p}", "end": "przyjazd: {p}", "charge": "ładowanie: {p}", "refuel": "tankowanie: {p}",
        "break": "przerwa ~{m} min (ok. km {km})", "hotel": "nocleg: {p}", "to": "do {x}%",
        "nav": "Nawigacja", "nav_part": "Nawigacja ({i}/{n})", "plan": "Plan w Joulney", "back": "Powrót",
        "leg": "Odcinek {i}", "drive": "Jazda {a} → {b}", "stop_ev": "Ładowanie: {p}", "stop_ice": "Tankowanie: {p}",
        "night": "Nocleg: {p}", "days": ["pon", "wt", "śr", "czw", "pt", "sob", "nd"],
    },
    "en": {
        "start": "leave: {p}", "end": "arrive: {p}", "charge": "charge: {p}", "refuel": "refuel: {p}",
        "break": "break ~{m} min (around km {km})", "hotel": "night: {p}", "to": "to {x}%",
        "nav": "Navigation", "nav_part": "Navigation ({i}/{n})", "plan": "Plan in Joulney", "back": "Way back",
        "leg": "Leg {i}", "drive": "Drive {a} → {b}", "stop_ev": "Charging: {p}", "stop_ice": "Refuelling: {p}",
        "night": "Night: {p}", "days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    },
}


def _short(loc: Location) -> str:
    return str(loc.query or loc.name or "?").split(",")[0].strip()


def _ll(lat: float, lon: float) -> str:
    return f"{lat:.6f},{lon:.6f}"


# ---------------------------------------------------------------- the legs of a plan
def plan_legs(res: PlanResult, plan: VehiclePlan, night: NightOption | None = None) -> list[LegExport]:
    """Every leg of the plan with its end points, stops, breaks and geometry. With ``night`` (an option for the
    plan's route), ``plan`` must be that option's night plan: the cut legs end and start at the hotel."""
    routes = res.routes[plan.variant].legs
    pieces: list[tuple[Route, Location | None, Location | None]] = []  # route, hotel at start, hotel at end
    cuts: dict[int, list] = {}  # type: ignore[type-arg]
    for n in night.stops if night else []:
        cuts.setdefault(n.leg, []).append(n)
    for i, r in enumerate(routes):
        if i not in cuts:
            pieces.append((r, None, None))
            continue
        pieces += [(a, h0, h1) for a, h0, h1, _ in cut_leg(r, cuts[i])]
    out: list[LegExport] = []
    for j, leg in enumerate(plan.legs):
        if j >= len(pieces):
            break
        r, h0, h1 = pieces[j]
        o, d = h0 or r.origin, h1 or r.destination
        e = LegExport(j, o, d, leg.depart, leg.arrive, shape=list(r.shape),
                      back=leg.direction == "return")
        e.points.append(Waypoint("start", _short(o), o.lat or 0.0, o.lon or 0.0, depart=leg.depart,
                                 level_out=leg.start_level_pct))
        cum = cumulative_km(r.shape) if r.shape else []
        scale = (cum[-1] / max(r.distance_km, 1e-6)) if cum else 1.0
        items: list[tuple[float, Waypoint]] = []
        for s in leg.stops:
            if s.lat is None or s.lon is None:
                continue
            items.append((s.route_km, Waypoint(s.kind, s.name, s.lat, s.lon, s.arrive, s.depart, s.level_in_pct,
                                               s.level_out_pct)))
        for b in leg.breaks:
            if not cum:
                continue
            lat, lon = point_at_km(r.shape, cum, b.route_km * scale)
            w = Waypoint("break", f"{b.route_km:.0f}", lat, lon, b.at, b.at + timedelta(minutes=b.minutes))
            items.append((b.route_km, w))
        e.points += [w for _, w in sorted(items, key=lambda x: (x[0], x[1].arrive or leg.depart))]
        e.points.append(Waypoint("hotel" if h1 else "end", _short(d), d.lat or 0.0, d.lon or 0.0,
                                 arrive=leg.arrive, level_in=leg.end_level_pct))
        out.append(e)
    return out


# ---------------------------------------------------------------- navigation links
def google_links(leg: LegExport) -> list[str]:
    nodes = leg.nav
    links = []
    i = 0
    while i < len(nodes) - 1:
        j = min(i + GOOGLE_MAX_WAYPOINTS + 1, len(nodes) - 1)
        q = {"api": "1", "origin": _ll(nodes[i].lat, nodes[i].lon), "destination": _ll(nodes[j].lat, nodes[j].lon),
             "travelmode": "driving"}
        mid = nodes[i + 1: j]
        if mid:
            q["waypoints"] = "|".join(_ll(p.lat, p.lon) for p in mid)
        links.append("https://www.google.com/maps/dir/?" + urlencode(q, safe=",|"))
        i = j
    return links


def hop_links(leg: LegExport, app: Literal["apple", "waze"]) -> list[tuple[str, str]]:
    """(name of the next point, link) for every hop: Apple Maps and Waze links carry no waypoints."""
    nodes = leg.nav
    out = []
    for a, b in zip(nodes, nodes[1:], strict=False):
        if app == "waze":
            url = "https://waze.com/ul?" + urlencode({"ll": _ll(b.lat, b.lon), "navigate": "yes"}, safe=",")
        else:
            url = "https://maps.apple.com/?" + urlencode({"saddr": _ll(a.lat, a.lon), "daddr": _ll(b.lat, b.lon),
                                                          "dirflg": "d"}, safe=",")
        out.append((b.name, url))
    return out


def nav_links(legs: list[LegExport]) -> list[dict[str, Any]]:
    return [{"leg": e.index, "from": _short(e.origin), "to": _short(e.destination), "google": google_links(e),
             "apple": [{"to": n, "url": u} for n, u in hop_links(e, "apple")],
             "waze": [{"to": n, "url": u} for n, u in hop_links(e, "waze")],
             "car": [car_target(w) for w in e.nav[1:]]} for e in legs]


# ---------------------------------------------------------------- sending to the car
CarWhat = Literal["next_stop", "destination", "all_stops"]


def car_target(w: Waypoint) -> dict[str, Any]:
    """A place to send to a car's navigation: name, coordinates, and a map link car apps accept when shared."""
    q = urlencode({"api": "1", "query": _ll(w.lat, w.lon)}, safe=",")
    return {"kind": w.kind, "name": w.name, "lat": round(w.lat, 6), "lon": round(w.lon, 6),
            "arrive": w.arrive.isoformat() if w.arrive else None, "maps": f"https://www.google.com/maps/search/?{q}"}


def car_points(res: PlanResult, plan: VehiclePlan, what: CarWhat = "next_stop", now: datetime | None = None,
               leg: int | None = None) -> tuple[LegExport, list[Waypoint]]:
    """The leg to drive (the given one, else the first not yet over) and what of it to send: the next stop – a
    charger first, so the car warms its battery on the way – the leg's end, or every stop still ahead."""
    legs = plan_legs(res, plan)
    if not legs:
        raise ValueError("the plan has no legs")
    e = legs[leg] if leg is not None else next((x for x in legs if now is None or x.arrive > now), legs[-1])
    ahead = [w for w in e.nav[1:] if now is None or w.arrive is None or w.arrive > now] or e.nav[-1:]
    if what == "destination":
        return e, e.nav[-1:]
    return e, ahead if what == "all_stops" else ahead[:1]


def pick_plan(res: PlanResult, vehicle: str | None = None) -> VehiclePlan:
    """The plan of the named vehicle (its cheapest route), else the cheapest feasible plan of a plug-in car."""
    plans = [p for p in res.plans if vehicle is None or p.vehicle.name.lower() == vehicle.lower()]
    if not plans:
        raise ValueError(f"no plan for {vehicle!r}")
    if vehicle is None:
        plugs = [p for p in plans if isinstance(p.vehicle, EVProfile) or hasattr(p.vehicle, "battery_kwh")]
        plans = plugs or plans
    ok = [p for p in plans if p.feasible] or plans
    return min(ok, key=lambda p: p.total_cost)


# ---------------------------------------------------------------- schedule text
def _label(w: Waypoint, t: dict[str, Any]) -> str:
    if w.kind == "break":
        m = round((w.depart - w.arrive).total_seconds() / 60) if w.arrive and w.depart else "?"
        return t["break"].format(m=m, km=w.name)
    return t[w.kind].format(p=w.name)


def _hm(dt: datetime | None) -> str:
    return dt.strftime("%H:%M") if dt else ""


def _day(dt: datetime, t: dict[str, Any]) -> str:
    return f"{t['days'][dt.weekday()]} {dt.day}.{dt.month:02d}"


def schedule_lines(e: LegExport, ev: bool, t: dict[str, Any]) -> list[str]:
    out = []
    for w in e.points:
        lvl = ""
        if w.kind == "start" and w.level_out is not None and ev:
            lvl = f" ({w.level_out:.0f}%)"
        elif w.kind in ("end", "hotel") and w.level_in is not None and ev:
            lvl = f" ({w.level_in:.0f}%)"
        elif w.kind == "charge" and w.level_out is not None:
            lvl = " (" + t["to"].format(x=f"{w.level_out:.0f}") + ")"
        if w.kind == "start":
            when = _hm(w.depart)
        elif w.kind in ("end", "hotel"):
            when = _hm(w.arrive)
        else:
            when = f"{_hm(w.arrive)}–{_hm(w.depart)}"
        out.append(f"{when} {_label(w, t)}{lvl}")
    return out


def share_text(res: PlanResult, plan: VehiclePlan, legs: list[LegExport], plan_url: str | None = None) -> str:
    """A short schedule to paste into a chat: per leg the day, times, stops and a Google Maps link."""
    from .report import Fmt

    t = TEXT.get(res.trip.lang, TEXT["en"])
    f = Fmt(res.trip.lang, res.trip.currency)
    ev = isinstance(plan.vehicle, EVProfile)
    head = f"{_short(legs[0].origin)} → {_short(res.trip.destination)}" if legs else ""
    lines = [f"{head} · {plan.vehicle.name} ({f.route(plan.variant)})".strip(" ·")]
    for e in legs:
        title = (t["back"] + " · " if e.back else "") + f"{_short(e.origin)} → {_short(e.destination)}"
        lines += ["", f"{title} · {_day(e.depart, t)}", *schedule_lines(e, ev, t)]
        links = google_links(e)
        for i, u in enumerate(links):
            lines.append(f"{t['nav'] if len(links) == 1 else t['nav_part'].format(i=i + 1, n=len(links))}: {u}")
    if plan_url:
        lines += ["", f"{t['plan']}: {plan_url}"]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- GPX
def gpx(res: PlanResult, plan: VehiclePlan, legs: list[LegExport]) -> str:
    """Stops and breaks as waypoints, every leg as a route (start, stops, end) and as a track (the road)."""
    t = TEXT.get(res.trip.lang, TEXT["en"])
    ev = isinstance(plan.vehicle, EVProfile)
    x = ['<?xml version="1.0" encoding="UTF-8"?>',
         '<gpx version="1.1" creator="Joulney" xmlns="http://www.topografix.com/GPX/1/1">',
         f"<metadata><name>{escape(_title(res, plan))}</name></metadata>"]
    for e in legs:
        for w, line in zip(e.points, schedule_lines(e, ev, t), strict=True):
            if w.kind in ("start", "end") and e.index > 0:
                continue  # every leg's start is the previous leg's end
            when = w.arrive or w.depart
            x.append(f'<wpt lat="{w.lat:.6f}" lon="{w.lon:.6f}">'
                     + (f"<time>{_utc(when)}</time>" if when else "")
                     + f"<name>{escape(_label(w, t))}</name><desc>{escape(line)}</desc><type>{w.kind}</type></wpt>")
    for e in legs:
        name = escape(f"{_short(e.origin)} → {_short(e.destination)}")
        x.append(f"<rte><name>{name}</name>")
        x += [f'<rtept lat="{w.lat:.6f}" lon="{w.lon:.6f}"><name>{escape(_label(w, t))}</name></rtept>'
              for w in e.nav]
        x.append("</rte>")
    for e in legs:
        if len(e.shape) < 2:
            continue
        pts = resample(e.shape, cumulative_km(e.shape), TRACK_STEP_KM)
        x.append(f"<trk><name>{escape(f'{_short(e.origin)} → {_short(e.destination)}')}</name><trkseg>")
        x += [f'<trkpt lat="{a:.6f}" lon="{b:.6f}"/>' for a, b in pts]
        x.append("</trkseg></trk>")
    x.append("</gpx>")
    return "\n".join(x) + "\n"


def _title(res: PlanResult, plan: VehiclePlan) -> str:
    return f"Joulney: {_short(res.trip.origin)} → {_short(res.trip.destination)} · {plan.vehicle.name}"


def _utc(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- calendar
def ics(res: PlanResult, plan: VehiclePlan, legs: list[LegExport], plan_url: str | None = None) -> str:
    """Every drive, charging/refuelling stop and night as calendar events (UTC times)."""
    t = TEXT.get(res.trip.lang, TEXT["en"])
    ev = isinstance(plan.vehicle, EVProfile)
    seed = hashlib.sha1(_title(res, plan).encode() + (legs[0].depart.isoformat() if legs else "").encode()).hexdigest()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Joulney//trip planner//EN", "CALSCALE:GREGORIAN",
           "METHOD:PUBLISH"]
    k = 0

    def event(summary: str, start: datetime, end: datetime, desc: str = "", where: Waypoint | None = None) -> None:
        nonlocal k
        k += 1
        out.extend(["BEGIN:VEVENT", f"UID:{seed[:16]}-{k}@joulney", f"DTSTAMP:{stamp}",
                    f"DTSTART:{_ics_time(start)}", f"DTEND:{_ics_time(max(end, start + timedelta(minutes=5)))}",
                    f"SUMMARY:{_ics_text(summary)}"])
        if desc:
            out.append(f"DESCRIPTION:{_ics_text(desc)}")
        if where is not None:
            out.extend([f"LOCATION:{_ics_text(where.name)}", f"GEO:{where.lat:.6f};{where.lon:.6f}"])
        out.append("END:VEVENT")

    for i, e in enumerate(legs):
        desc = "\n".join(schedule_lines(e, ev, t) + [f"{t['nav']}: {u}" for u in google_links(e)]
                         + ([f"{t['plan']}: {plan_url}"] if plan_url else []))
        event(t["drive"].format(a=_short(e.origin), b=_short(e.destination)), e.depart, e.arrive, desc)
        for w in e.points:
            if w.kind in ("charge", "refuel") and w.arrive and w.depart:
                what = t["stop_ev" if w.kind == "charge" else "stop_ice"].format(p=w.name)
                lvl = f" ({t['to'].format(x=f'{w.level_out:.0f}')})" if w.kind == "charge" and w.level_out else ""
                event(what + lvl, w.arrive, w.depart, where=w)
        end = e.points[-1]
        if end.kind == "hotel" and i + 1 < len(legs):
            event(t["night"].format(p=end.name), e.arrive, legs[i + 1].depart, where=end)
    out.append("END:VCALENDAR")
    return "\r\n".join(_fold(x) for x in out) + "\r\n"


def _ics_time(dt: datetime) -> str:
    return dt.astimezone(UTC).replace(second=0, microsecond=0).strftime("%Y%m%dT%H%M%SZ")


def _ics_text(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Lines of at most 75 octets (RFC 5545), continued with a leading space."""
    b = line.encode()
    if len(b) <= 75:
        return line
    parts, cur = [], b""
    for ch in line:
        c = ch.encode()
        if len(cur) + len(c) > (75 if not parts else 74):
            parts.append(cur.decode())
            cur = b""
        cur += c
    parts.append(cur.decode())
    return "\r\n ".join(parts)


# ---------------------------------------------------------------- choosing a plan
def night_for(res: PlanResult, plan: VehiclePlan) -> tuple[VehiclePlan, NightOption] | None:
    """The plan's variant with a night on the way, if Joulney suggested one."""
    for opt in res.nights:
        for np_ in opt.plans:
            if np_.base is plan:
                return np_.night, opt
    return None


def slug(plan: VehiclePlan, night: bool = False) -> str:
    import re

    base = re.sub(r"[^a-z0-9]+", "-", f"{plan.vehicle.name} {plan.variant}".lower()).strip("-")
    return base + ("-night" if night else "")


# ---------------------------------------------------------------- one call for a UI
def exports(res: PlanResult, plan: VehiclePlan, night: NightOption | None = None,
            plan_url: str | None = None) -> dict[str, Any]:
    legs = plan_legs(res, plan, night)
    return {"links": nav_links(legs), "text": share_text(res, plan, legs, plan_url), "gpx": gpx(res, plan, legs),
            "ics": ics(res, plan, legs, plan_url)}
