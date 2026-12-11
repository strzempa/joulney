"""Build a :class:`~joulney.models.Trip` from a plain dict (TOML file, Home Assistant config, JSON API)."""

from __future__ import annotations

import tomllib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .engine.physics import interp
from .models import (
    LOAD_DEFAULTS,
    PHEV_CHARGING,
    Charger,
    DynamicTariff,
    EnergyTariff,
    EVProfile,
    ICEProfile,
    IdleFeeRule,
    Load,
    Location,
    PHEVProfile,
    Stay,
    TimeWindow,
    Trip,
    TripStop,
    Vehicle,
    parse_hhmm,
)
from .presets import PRESETS


class ConfigError(ValueError):
    pass


def load_trip_file(path: str | Path) -> Trip:
    with open(path, "rb") as fh:
        return trip_from_dict(tomllib.load(fh))


def _dt(value: Any, tz: ZoneInfo) -> datetime | None:
    if value is None or value == "":
        return None
    dt = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return dt.replace(tzinfo=tz) if dt.tzinfo is None else dt.astimezone(tz)


def _location(v: Any) -> Location:
    if isinstance(v, str):
        return Location(query=v)
    if isinstance(v, dict):
        return Location(query=v.get("query") or v.get("address"), lat=v.get("lat"), lon=v.get("lon"),
                        name=v.get("name", ""), country_code=v.get("country"))
    raise ConfigError(f"Invalid location: {v!r}")


def tariff_from(v: Any, currency: str) -> EnergyTariff | DynamicTariff:
    """Accepts a number, {price_per_kwh, windows=[{hours, days, price}]}, a day-ahead tariff
    {source="market", zone?, adder?, vat?, currency?} ({source="pse"} = Poland's RCE), or a price list
    {source="series", prices=[[iso time, price per kWh], ...]} (e.g. from a Home Assistant price sensor)."""
    if isinstance(v, int | float):
        return EnergyTariff(float(v), currency)
    if not isinstance(v, dict):
        raise ConfigError(f"Invalid tariff: {v!r}")
    if v.get("source") == "pse":
        return DynamicTariff({}, "PLN", provider="pse",
                             params={"adder": float(v.get("adder", 0.45)), "vat": float(v.get("vat", 0.23))},
                             label="PSE RCE dynamic")
    if v.get("source") == "market":
        params = {k: float(v[k]) for k in ("adder", "vat") if v.get(k) is not None}
        return DynamicTariff({}, str(v.get("currency", currency)).upper(), provider="market", params=params,
                             zone=v.get("zone"), label="day-ahead")
    if v.get("source") == "series":
        rows = sorted((datetime.fromisoformat(str(t)), float(p)) for t, p in v.get("prices") or [] if p is not None)
        if any(t.tzinfo is None for t, _ in rows):
            raise ConfigError("series prices need times with a UTC offset")
        gaps = [int((b[0] - a[0]).total_seconds() // 900) for a, b in zip(rows, rows[1:], strict=False)]
        per = max(1, min([g for g in gaps if g > 0], default=1))  # quarter hours per price (4 = hourly)
        series: dict[datetime, float] = {}
        for start, p in rows:
            for q in range(per):
                series[start + timedelta(minutes=15 * q)] = p
        if not series:
            raise ConfigError("a series tariff needs prices")
        return DynamicTariff(series, str(v.get("currency", currency)).upper(), provider="series",
                             fallback=sum(series.values()) / len(series), label=v.get("label", "price sensor"))
    price = v.get("price_per_kwh", v.get("price"))
    if price is None:
        raise ConfigError("tariff needs price_per_kwh")
    windows = [(TimeWindow.parse(w["hours"], w.get("days")), float(w["price"])) for w in v.get("windows", [])]
    return EnergyTariff(float(price), v.get("currency", currency), windows, v.get("label", ""))


def _idle(v: dict[str, Any]) -> IdleFeeRule:
    trigger = v.get("trigger", "session_start")
    if trigger not in ("session_start", "charge_complete"):
        raise ConfigError(f"idle fee trigger must be session_start or charge_complete, got {trigger!r}")
    return IdleFeeRule(
        trigger=trigger,
        grace_minutes=float(v.get("grace_minutes", 0)),
        price_per_minute=float(v["price_per_minute"]),
        free_windows=[TimeWindow.parse(w) if isinstance(w, str) else TimeWindow.parse(w["hours"], w.get("days"))
                      for w in v.get("free_windows", [])],
        cap=v.get("cap"),
    )


def charger_from(v: dict[str, Any], currency: str) -> Charger:
    cur = v.get("currency", currency)
    tariff_spec = v.get("tariff", {"price_per_kwh": v.get("price_per_kwh"), "windows": v.get("windows", []),
                                   "currency": cur})
    return Charger(
        name=v.get("name", "Charger"),
        kind=v.get("kind", "AC").upper(),
        power_kw=float(v.get("power_kw", 11)),
        tariff=tariff_from(tariff_spec, cur),
        operator=v.get("operator"),
        lat=v.get("lat"),
        lon=v.get("lon"),
        session_fee=float(v.get("session_fee", 0)),
        idle_fees=[_idle(r) for r in v.get("idle_fees", [])],
        source="user",
        price_confidence="user",
    )


# "My car burns 6.5 l/100 km on a trip" is read as the consumption at this steady speed (motorway/expressway mix).
AVG_REFERENCE_KMH = 110.0


def _table(v: dict[Any, Any]) -> dict[float, float]:
    return {float(k): float(x) for k, x in v.items()}


def vehicle_from(v: dict[str, Any], currency: str) -> Vehicle:
    base: dict[str, Any] = {}
    if "preset" in v:
        if v["preset"] not in PRESETS:
            raise ConfigError(f"Unknown preset {v['preset']!r}. Available: {', '.join(PRESETS)}")
        base = dict(PRESETS[v["preset"]])
    spec = {**base, **{k: x for k, x in v.items() if k != "preset"}}
    vtype = spec.get("type", "ev")
    if vtype == "ev":
        ev = EVProfile(
            name=spec.get("name", "EV"),
            battery_kwh=float(spec["battery_kwh"]),
            consumption=_table(spec["consumption"]),
            charge_curve=[(float(a), float(b)) for a, b in spec["charge_curve"]],
            ac_max_kw=float(spec.get("ac_max_kw", 11)),
            mass_kg=float(spec.get("mass_kg", 2000)),
            heat_pump=bool(spec.get("heat_pump", True)),
            standby_w=float(spec.get("standby_w", 30)),
            sentry_w=float(spec.get("sentry_w", 250)),
            start_soc_pct=float(spec.get("start_soc_pct", 100)),
            min_soc_pct=float(spec.get("min_soc_pct", 10)),
            arrival_soc_pct=float(spec.get("arrival_soc_pct", 15)),
            dc_max_pct=float(spec.get("dc_max_pct", 80)),
            preconditioning=bool(spec.get("preconditioning", True)),
            start_in_garage=bool(spec.get("start_in_garage", False)),
            garage_temp_c=float(spec.get("garage_temp_c", 8)),
            home_tariff=tariff_from(spec.get("home_tariff", 1.0), currency),
            home_charge_efficiency=float(spec.get("home_charge_efficiency", 0.9)),
            brand=str(spec.get("brand") or spec.get("name", "").split(" ")[0]).lower(),
            charging_networks=[str(n).lower() for n in spec.get("charging_networks", [])],
            subscriptions=[str(n) for n in spec.get("subscriptions", [])],
        )
        if "consumption_scale" in spec:
            ev.consumption = {k: x * float(spec["consumption_scale"]) for k, x in ev.consumption.items()}
        return ev
    if vtype in ("ice", "phev"):
        if spec.get("fuel", "pb95") not in ("pb95", "pb98", "diesel", "lpg"):
            raise ConfigError(f"Unknown fuel {spec.get('fuel')!r} (pb95 | pb98 | diesel | lpg)")
        table = _table(spec["consumption"])
        avg = spec.get("avg_consumption_l_100km")
        if avg:  # the driver's own figure: the table keeps its shape over speed, scaled to match at cruising speed
            factor = float(avg) / interp(table, AVG_REFERENCE_KMH)
            table = {k: x * factor for k, x in table.items()}
        elif "consumption_scale" in spec:
            table = {k: x * float(spec["consumption_scale"]) for k, x in table.items()}
        if vtype == "phev":
            charging = [str(c) for c in spec.get("charging", ["home", "dest_ac"])]
            bad = [c for c in charging if c not in PHEV_CHARGING]
            if bad:
                raise ConfigError(f"Unknown PHEV charging {bad} ({' | '.join(PHEV_CHARGING)})")
            ev_table = _table(spec.get("ev_consumption", {30: 14, 50: 15, 90: 18.5, 120: 24, 140: 29}))
            if "consumption_scale" in spec:
                ev_table = {k: x * float(spec["consumption_scale"]) for k, x in ev_table.items()}
            return PHEVProfile(
                name=spec.get("name", "PHEV"),
                fuel=spec.get("fuel", "pb95"),
                tank_l=float(spec.get("tank_l", 45)),
                consumption=table,
                mass_kg=float(spec.get("mass_kg", 1800)),
                start_fuel_pct=float(spec.get("start_fuel_pct", 100)),
                reserve_pct=float(spec.get("reserve_pct", 12)),
                home_fuel_price=spec.get("home_fuel_price"),
                refuel_minutes=float(spec.get("refuel_minutes", 10)),
                battery_kwh=float(spec.get("battery_kwh", 15)),
                ev_consumption=ev_table,
                ev_max_kmh=float(spec.get("ev_max_kmh", 135)),
                ac_max_kw=float(spec.get("ac_max_kw", 3.7)),
                dc_max_kw=float(spec.get("dc_max_kw", 0) or 0),
                start_soc_pct=float(spec.get("start_soc_pct", 100)),
                heat_pump=bool(spec.get("heat_pump", False)),
                home_tariff=tariff_from(spec.get("home_tariff", 1.0), currency),
                home_charge_efficiency=float(spec.get("home_charge_efficiency", 0.88)),
                charging=charging,
            )
        return ICEProfile(
            name=spec.get("name", "ICE"),
            fuel=spec.get("fuel", "pb95"),
            tank_l=float(spec.get("tank_l", 50)),
            consumption=table,
            mass_kg=float(spec.get("mass_kg", 1500)),
            start_fuel_pct=float(spec.get("start_fuel_pct", 100)),
            reserve_pct=float(spec.get("reserve_pct", 12)),
            home_fuel_price=spec.get("home_fuel_price"),
            refuel_minutes=float(spec.get("refuel_minutes", 10)),
        )
    raise ConfigError(f"Unknown vehicle type {vtype!r}")


def trip_from_dict(d: dict[str, Any]) -> Trip:
    tzname = d.get("timezone", "Europe/Warsaw")
    tz = ZoneInfo(tzname)
    currency = d.get("currency", "PLN").upper()
    t = d.get("trip", {})
    s = d.get("stay", {})
    if "origin" not in t or "destination" not in t or "depart" not in t:
        raise ConfigError("[trip] needs origin, destination and depart")
    stay = Stay(
        parking=s.get("parking", "outdoor"),
        garage_temp_c=float(s.get("garage_temp_c", 8)),
        sentry=bool(s.get("sentry", False)),
        chargers=[charger_from(c, currency) for c in s.get("chargers", [])],
        awake_from=parse_hhmm(s.get("awake_from", "07:00")),
        awake_until=parse_hhmm(s.get("awake_until", "23:00")),
        min_departure_soc_pct=float(s.get("min_departure_soc_pct", 20)),
        until=_dt(s.get("until"), tz),
    )
    vehicles = [vehicle_from(v, currency) for v in d.get("vehicles", [])]
    if not vehicles:
        raise ConfigError("Add at least one [[vehicles]] entry")
    routes = t.get("routes", ["fastest"])
    if isinstance(routes, str):
        routes = [routes]
    for r in routes:
        if r not in ("fastest", "no_tolls"):
            raise ConfigError(f"Unknown route variant {r!r} (fastest | no_tolls)")
    depart = _dt(t["depart"], tz)
    assert depart is not None
    stops = []
    for i, st in enumerate(t.get("stops", []), 1):
        if not isinstance(st, dict) or not st.get("location") or not st.get("depart"):
            raise ConfigError(f"[[trip.stops]] #{i} needs location and depart")
        stops.append(TripStop(_location(st["location"]), _dt(st["depart"], tz),  # type: ignore[arg-type]
                              [charger_from(c, currency) for c in st.get("chargers", [])]))
    prev = depart
    for i, st in enumerate(stops, 1):
        if st.depart <= prev:
            raise ConfigError(f"Stop #{i} ({st.location.query or st.location.name}): departure must be later than "
                              "the previous one")
        prev = st.depart
    return Trip(
        origin=_location(t["origin"]),
        destination=_location(t["destination"]),
        depart=depart,
        return_depart=_dt(t.get("return_depart"), tz),
        vehicles=vehicles,
        routes=routes,
        max_speed_kmh=float(t.get("max_speed_kmh", 130)),
        min_charger_kw=float(t.get("min_charger_kw", 100)),
        break_every_h=float(t.get("break_every_h", 2.0)),
        break_min=float(t.get("break_min", 15.0)),
        night_after_h=float(t.get("night_after_h", 9.0)),
        night_if_arrive_after=None if t.get("night_if_arrive_after", "22:00") in ("", None, False)
        else parse_hhmm(t.get("night_if_arrive_after", "22:00")),
        time_value_per_hour=None if t.get("time_value_per_hour") is None else float(t["time_value_per_hour"]),
        stay=stay,
        stops=stops,
        currency=currency,
        lang=d.get("lang", "pl"),
        timezone=tzname,
        load=_load(t.get("load")),
    )


def _load(v: Any) -> Load | None:
    """``load = "roof_box"`` or ``[trip.load] kind = "caravan", mass_kg = 1400`` (optional cda_m2)."""
    if v in (None, "", "none", False):
        return None
    if isinstance(v, str):
        v = {"kind": v}
    if not isinstance(v, dict) or v.get("kind") not in LOAD_DEFAULTS:
        raise ConfigError(f"[trip] load: kind is one of {', '.join(LOAD_DEFAULTS)}")
    mass = v.get("mass_kg")
    cda = v.get("cda_m2")
    return Load(v["kind"], None if mass in (None, "") else float(mass), None if cda in (None, "") else float(cda))
