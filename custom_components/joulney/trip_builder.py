"""Turn the integration's config entry + subentries + live entity states into a Joulney trip dict."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from joulney.presets import PRESETS

from .const import (
    CONF_ARRIVAL_SOC,
    CONF_BATTERY_KWH,
    CONF_CONSUMPTION_SCALE,
    CONF_CURRENCY,
    CONF_DEPART,
    CONF_DEST_CHARGER,
    CONF_DEST_CURRENCY,
    CONF_DEST_POWER,
    CONF_DEST_PRICE,
    CONF_DESTINATION,
    CONF_FUEL_PRICE,
    CONF_HOME_CHEAP_HOURS,
    CONF_HOME_CHEAP_PRICE,
    CONF_HOME_PRICE,
    CONF_HOME_PRICE_ENTITY,
    CONF_IDLE_FREE,
    CONF_IDLE_GRACE,
    CONF_IDLE_PRICE,
    CONF_IDLE_TRIGGER,
    CONF_LANGUAGE,
    CONF_MAX_SPEED,
    CONF_NAME,
    CONF_PARKING,
    CONF_PRESET,
    CONF_RETURN_DEPART,
    CONF_ROUTES,
    CONF_SENTRY,
    CONF_SOC_ENTITY,
    CONF_START_LEVEL,
    CONF_SUBSCRIPTIONS,
    CONF_VEHICLES,
    SUBENTRY_VEHICLE,
)


def _state_float(hass: HomeAssistant, entity_id: str | None) -> float | None:
    if not entity_id:
        return None
    st = hass.states.get(entity_id)
    if st is None or st.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
        return None
    try:
        return float(st.state)
    except ValueError:
        return None


# Price sensors that carry today's and tomorrow's prices as attributes: Nord Pool (raw_today/raw_tomorrow),
# ENTSO-e (prices_today/prices_tomorrow/prices), EPEX Spot (data), and similar.
SERIES_ATTRS = ("raw_today", "raw_tomorrow", "prices_today", "prices_tomorrow", "prices", "data", "forecast")
TIME_KEYS = ("start", "start_time", "time", "startsAt", "from")
PRICE_KEYS = ("value", "price", "price_per_kwh", "total", "price_eur_per_mwh")


def price_series(hass: HomeAssistant, entity_id: str) -> dict[str, Any] | None:
    """The sensor's hourly / quarter-hourly prices as a "series" tariff, when it publishes them."""
    st = hass.states.get(entity_id)
    if st is None:
        return None
    unit = str(st.attributes.get("unit_of_measurement") or st.attributes.get("unit") or "")
    per_mwh = "mwh" in unit.lower()
    prices: dict[str, float] = {}
    for attr in SERIES_ATTRS:
        rows = st.attributes.get(attr)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            t = next((row[k] for k in TIME_KEYS if row.get(k) is not None), None)
            key = next((k for k in PRICE_KEYS if row.get(k) is not None), None)
            if t is None or key is None:
                continue
            try:
                when = t if isinstance(t, datetime) else datetime.fromisoformat(str(t))
                value = float(row[key]) / (1000 if per_mwh or "mwh" in key else 1)
            except (TypeError, ValueError):
                continue
            if when.tzinfo is None:
                when = when.replace(tzinfo=dt_util.get_default_time_zone())
            prices[when.isoformat()] = value
    if len(prices) < 4:
        return None
    cur = unit.split("/")[0].strip().upper()
    out: dict[str, Any] = {"source": "series", "prices": sorted(prices.items()),
                           "label": st.attributes.get("friendly_name") or entity_id}
    if len(cur) == 3 and cur.isalpha():
        out["currency"] = cur
    return out


def home_tariff(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any] | float:
    data = {**entry.data, **entry.options}
    entity = data.get(CONF_HOME_PRICE_ENTITY)
    if entity:
        series = price_series(hass, entity)
        if series is not None:
            return series
        current = _state_float(hass, entity)
        if current is not None:
            return current
    price = float(data.get(CONF_HOME_PRICE, 1.0))
    cheap = data.get(CONF_HOME_CHEAP_PRICE)
    hours = data.get(CONF_HOME_CHEAP_HOURS)
    if cheap and hours:
        windows = [{"hours": h.strip(), "price": float(cheap)} for h in str(hours).split(",") if h.strip()]
        return {"price_per_kwh": price, "windows": windows}
    return price


def vehicle_dict(hass: HomeAssistant, entry: ConfigEntry, sub: ConfigSubentry) -> dict[str, Any]:
    d = sub.data
    v: dict[str, Any] = {"preset": d[CONF_PRESET], "name": d.get(CONF_NAME) or sub.title}
    live = _state_float(hass, d.get(CONF_SOC_ENTITY))
    level = live if live is not None else d.get(CONF_START_LEVEL, 100)
    if PRESETS.get(d[CONF_PRESET], {}).get("type") == "ev":
        v["start_soc_pct"] = float(level)
        v["home_tariff"] = home_tariff(hass, entry)
        if d.get(CONF_ARRIVAL_SOC):
            v["arrival_soc_pct"] = float(d[CONF_ARRIVAL_SOC])
        if d.get(CONF_BATTERY_KWH):
            v["battery_kwh"] = float(d[CONF_BATTERY_KWH])
        if d.get(CONF_SUBSCRIPTIONS):
            v["subscriptions"] = list(d[CONF_SUBSCRIPTIONS])
    else:
        v["start_fuel_pct"] = float(level)
        if d.get(CONF_FUEL_PRICE):
            v["home_fuel_price"] = float(d[CONF_FUEL_PRICE])
        if PRESETS.get(d[CONF_PRESET], {}).get("type") == "phev":  # charged at home at the entry's tariff
            v["home_tariff"] = home_tariff(hass, entry)
    if d.get(CONF_CONSUMPTION_SCALE):
        v["consumption_scale"] = float(d[CONF_CONSUMPTION_SCALE])
    return v


def vehicle_subentries(entry: ConfigEntry) -> list[ConfigSubentry]:
    return [s for s in entry.subentries.values() if s.subentry_type == SUBENTRY_VEHICLE]


def selected_vehicles(entry: ConfigEntry, trip_data: dict[str, Any]) -> list[ConfigSubentry]:
    wanted = trip_data.get(CONF_VEHICLES) or []
    subs = vehicle_subentries(entry)
    return [s for s in subs if not wanted or s.subentry_id in wanted]


def trip_dict(hass: HomeAssistant, entry: ConfigEntry, trip_data: dict[str, Any],
              vehicles: list[ConfigSubentry]) -> dict[str, Any]:
    data = {**entry.data, **entry.options}
    t: dict[str, Any] = {
        "origin": {"lat": hass.config.latitude, "lon": hass.config.longitude, "name": hass.config.location_name},
        "destination": trip_data[CONF_DESTINATION],
        "depart": _iso(trip_data[CONF_DEPART]),
        "routes": trip_data.get(CONF_ROUTES) or ["fastest"],
        "max_speed_kmh": float(trip_data.get(CONF_MAX_SPEED, 130)),
    }
    if trip_data.get(CONF_RETURN_DEPART):
        t["return_depart"] = _iso(trip_data[CONF_RETURN_DEPART])
    stay: dict[str, Any] = {
        "parking": trip_data.get(CONF_PARKING, "outdoor"),
        "sentry": bool(trip_data.get(CONF_SENTRY, False)),
    }
    if trip_data.get(CONF_DEST_PRICE):
        charger: dict[str, Any] = {
            "name": trip_data.get(CONF_DEST_CHARGER) or "Destination charger",
            "kind": "AC",
            "power_kw": float(trip_data.get(CONF_DEST_POWER, 11)),
            "price_per_kwh": float(trip_data[CONF_DEST_PRICE]),
            "currency": trip_data.get(CONF_DEST_CURRENCY) or data.get(CONF_CURRENCY, "PLN"),
        }
        if trip_data.get(CONF_IDLE_PRICE):
            charger["idle_fees"] = [{
                "trigger": trip_data.get(CONF_IDLE_TRIGGER, "session_start"),
                "grace_minutes": float(trip_data.get(CONF_IDLE_GRACE, 0)),
                "price_per_minute": float(trip_data[CONF_IDLE_PRICE]),
                "free_windows": [h.strip() for h in str(trip_data.get(CONF_IDLE_FREE) or "").split(",") if h.strip()],
            }]
        stay["chargers"] = [charger]
    return {
        "lang": data.get(CONF_LANGUAGE, "en"),
        "currency": data.get(CONF_CURRENCY, hass.config.currency or "EUR"),
        "timezone": hass.config.time_zone,
        "trip": t,
        "stay": stay,
        "vehicles": [vehicle_dict(hass, entry, s) for s in vehicles],
    }


def _iso(v: Any) -> str:
    return v.isoformat() if isinstance(v, datetime) else str(v)
