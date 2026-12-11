"""Config flow: the integration entry holds home settings; vehicles and trips are config subentries."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    SubentryFlowResult,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from joulney.models import TimeWindow
from joulney.presets import PRESETS
from joulney.providers.community import bundled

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
    DOMAIN,
    SUBENTRY_TRIP,
    SUBENTRY_VEHICLE,
)
from .trip_builder import vehicle_subentries


def _num(min_: float, max_: float, step: float, unit: str | None = None) -> selector.NumberSelector:
    cfg = selector.NumberSelectorConfig(min=min_, max=max_, step=step, mode=selector.NumberSelectorMode.BOX)
    if unit:
        cfg["unit_of_measurement"] = unit
    return selector.NumberSelector(cfg)


def _windows_ok(text: str | None) -> bool:
    if not text:
        return True
    try:
        for part in str(text).split(","):
            if part.strip():
                TimeWindow.parse(part.strip())
    except (ValueError, IndexError):
        return False
    return True


def _home_schema(hass_currency: str, defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_LANGUAGE, default=defaults.get(CONF_LANGUAGE, "pl")): selector.SelectSelector(
                selector.SelectSelectorConfig(options=["pl", "en"], translation_key="language")
            ),
            vol.Required(CONF_CURRENCY, default=defaults.get(CONF_CURRENCY, hass_currency)): str,
            vol.Required(CONF_HOME_PRICE, default=defaults.get(CONF_HOME_PRICE, 1.10)): _num(0, 100, 0.01),
            vol.Optional(CONF_HOME_CHEAP_PRICE, description={"suggested_value": defaults.get(CONF_HOME_CHEAP_PRICE)}):
                _num(0, 100, 0.01),
            vol.Optional(CONF_HOME_CHEAP_HOURS,
                         description={"suggested_value": defaults.get(CONF_HOME_CHEAP_HOURS, "22:00-06:00")}): str,
            vol.Optional(CONF_HOME_PRICE_ENTITY,
                         description={"suggested_value": defaults.get(CONF_HOME_PRICE_ENTITY)}):
                selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
        }
    )


class JoulneyConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if not _windows_ok(user_input.get(CONF_HOME_CHEAP_HOURS)):
                errors[CONF_HOME_CHEAP_HOURS] = "invalid_hours"
            else:
                user_input[CONF_CURRENCY] = user_input[CONF_CURRENCY].upper()
                return self.async_create_entry(title="Joulney", data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=_home_schema(self.hass.config.currency or "EUR", user_input or {}),
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            if not _windows_ok(user_input.get(CONF_HOME_CHEAP_HOURS)):
                errors[CONF_HOME_CHEAP_HOURS] = "invalid_hours"
            else:
                user_input[CONF_CURRENCY] = user_input[CONF_CURRENCY].upper()
                return self.async_update_reload_and_abort(entry, data=user_input)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_home_schema(self.hass.config.currency or "EUR", user_input or dict(entry.data)),
            errors=errors,
        )

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_VEHICLE: VehicleSubentryFlow, SUBENTRY_TRIP: TripSubentryFlow}


# --------------------------------------------------------------------------- vehicles
def _vehicle_schema(d: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_PRESET, default=d.get(CONF_PRESET, "tesla-model-y-lr")): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[selector.SelectOptionDict(value=k, label=v["name"]) for k, v in PRESETS.items()],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional(CONF_NAME, description={"suggested_value": d.get(CONF_NAME)}): str,
            vol.Optional(CONF_SOC_ENTITY, description={"suggested_value": d.get(CONF_SOC_ENTITY)}):
                selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
            vol.Required(CONF_START_LEVEL, default=d.get(CONF_START_LEVEL, 100)): _num(1, 100, 1, "%"),
            vol.Optional(CONF_ARRIVAL_SOC, description={"suggested_value": d.get(CONF_ARRIVAL_SOC, 15)}):
                _num(5, 80, 1, "%"),
            vol.Optional(CONF_BATTERY_KWH, description={"suggested_value": d.get(CONF_BATTERY_KWH)}):
                _num(10, 250, 0.1, "kWh"),
            vol.Optional(CONF_CONSUMPTION_SCALE, description={"suggested_value": d.get(CONF_CONSUMPTION_SCALE, 1.0)}):
                _num(0.5, 2.0, 0.01),
            vol.Optional(CONF_FUEL_PRICE, description={"suggested_value": d.get(CONF_FUEL_PRICE)}):
                _num(0, 100, 0.01),
            vol.Optional(CONF_SUBSCRIPTIONS, default=d.get(CONF_SUBSCRIPTIONS, [])): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[selector.SelectOptionDict(value=s.get("id", s["name"]), label=s["name"])
                             for s in bundled("subscriptions.json")["plans"]],
                    multiple=True,
                )
            ),
        }
    )


class VehicleSubentryFlow(ConfigSubentryFlow):
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        if user_input is not None:
            title = user_input.get(CONF_NAME) or PRESETS[user_input[CONF_PRESET]]["name"]
            return self.async_create_entry(title=title, data=user_input)
        return self.async_show_form(step_id="user", data_schema=_vehicle_schema({}))

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        sub = self._get_reconfigure_subentry()
        if user_input is not None:
            title = user_input.get(CONF_NAME) or PRESETS[user_input[CONF_PRESET]]["name"]
            return self.async_update_and_abort(self._get_entry(), sub, title=title, data=user_input)
        return self.async_show_form(step_id="reconfigure", data_schema=_vehicle_schema(dict(sub.data)))


# --------------------------------------------------------------------------- trips
def _trip_schema(entry: ConfigEntry, d: dict[str, Any]) -> vol.Schema:
    vehicles = [selector.SelectOptionDict(value=s.subentry_id, label=s.title) for s in vehicle_subentries(entry)]
    return vol.Schema(
        {
            vol.Required(CONF_DESTINATION, default=d.get(CONF_DESTINATION, "")): str,
            vol.Required(CONF_DEPART, description={"suggested_value": d.get(CONF_DEPART)}): selector.DateTimeSelector(),
            vol.Optional(CONF_RETURN_DEPART, description={"suggested_value": d.get(CONF_RETURN_DEPART)}):
                selector.DateTimeSelector(),
            vol.Optional(CONF_VEHICLES, default=d.get(CONF_VEHICLES, [])): selector.SelectSelector(
                selector.SelectSelectorConfig(options=vehicles, multiple=True)
            ),
            vol.Required(CONF_ROUTES, default=d.get(CONF_ROUTES, ["fastest", "no_tolls"])): selector.SelectSelector(
                selector.SelectSelectorConfig(options=["fastest", "no_tolls"], multiple=True, translation_key="routes")
            ),
            vol.Required(CONF_MAX_SPEED, default=d.get(CONF_MAX_SPEED, 130)): _num(60, 200, 5, "km/h"),
            vol.Required(CONF_PARKING, default=d.get(CONF_PARKING, "outdoor")): selector.SelectSelector(
                selector.SelectSelectorConfig(options=["outdoor", "garage"], translation_key="parking")
            ),
            vol.Required(CONF_SENTRY, default=d.get(CONF_SENTRY, False)): selector.BooleanSelector(),
            vol.Optional(CONF_DEST_CHARGER, description={"suggested_value": d.get(CONF_DEST_CHARGER)}): str,
            vol.Optional(CONF_DEST_POWER, description={"suggested_value": d.get(CONF_DEST_POWER, 11)}):
                _num(1, 50, 0.1, "kW"),
            vol.Optional(CONF_DEST_PRICE, description={"suggested_value": d.get(CONF_DEST_PRICE)}): _num(0, 100, 0.01),
            vol.Optional(CONF_DEST_CURRENCY, description={"suggested_value": d.get(CONF_DEST_CURRENCY)}): str,
            vol.Optional(CONF_IDLE_TRIGGER, default=d.get(CONF_IDLE_TRIGGER, "session_start")): selector.SelectSelector(
                selector.SelectSelectorConfig(options=["session_start", "charge_complete"],
                                              translation_key="idle_trigger")
            ),
            vol.Optional(CONF_IDLE_GRACE, description={"suggested_value": d.get(CONF_IDLE_GRACE)}):
                _num(0, 1440, 1, "min"),
            vol.Optional(CONF_IDLE_PRICE, description={"suggested_value": d.get(CONF_IDLE_PRICE)}):
                _num(0, 100, 0.01),
            vol.Optional(CONF_IDLE_FREE, description={"suggested_value": d.get(CONF_IDLE_FREE)}): str,
        }
    )


class TripSubentryFlow(ConfigSubentryFlow):
    def _validate(self, user_input: dict[str, Any]) -> dict[str, str]:
        errors: dict[str, str] = {}
        if not _windows_ok(user_input.get(CONF_IDLE_FREE)):
            errors[CONF_IDLE_FREE] = "invalid_hours"
        if not user_input.get(CONF_ROUTES):
            errors[CONF_ROUTES] = "no_routes"
        if not vehicle_subentries(self._get_entry()):
            errors["base"] = "no_vehicles"
        return errors

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._validate(user_input)
            if not errors:
                return self.async_create_entry(title=user_input[CONF_DESTINATION], data=user_input)
        return self.async_show_form(step_id="user", data_schema=_trip_schema(self._get_entry(), user_input or {}),
                                    errors=errors)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        sub = self._get_reconfigure_subentry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._validate(user_input)
            if not errors:
                return self.async_update_and_abort(self._get_entry(), sub, title=user_input[CONF_DESTINATION],
                                                   data=user_input)
        return self.async_show_form(step_id="reconfigure",
                                    data_schema=_trip_schema(self._get_entry(), user_input or dict(sub.data)),
                                    errors=errors)
