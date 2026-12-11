"""Joulney – EV vs ICE trip cost & charging strategy planner for Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from joulney.config import ConfigError, trip_from_dict
from joulney.http import FetchError
from joulney.planner import Planner
from joulney.report import render_text, to_dict

from .const import (
    CONF_DEPART,
    CONF_DESTINATION,
    CONF_PARKING,
    CONF_RETURN_DEPART,
    CONF_ROUTES,
    CONF_SENTRY,
    CONF_VEHICLES,
    DOMAIN,
    SERVICE_PLAN_TRIP,
    SUBENTRY_TRIP,
)
from .coordinator import TripCoordinator, make_planner
from .trip_builder import trip_dict, vehicle_subentries

PLATFORMS = [Platform.SENSOR]
CARD_URL = "/joulney/joulney-card.js"
CARD_FILE = Path(__file__).parent / "frontend" / "joulney-card.js"
CARD_VERSION = "1"  # bump when the card changes, so browsers load the new file
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


@dataclass
class JoulneyData:
    planner: Planner
    trips: dict[str, TripCoordinator] = field(default_factory=dict)


type JoulneyConfigEntry = ConfigEntry[JoulneyData]

PLAN_SCHEMA = vol.Schema(
    {
        vol.Optional("config_entry_id"): cv.string,
        vol.Required(CONF_DESTINATION): cv.string,
        vol.Required(CONF_DEPART): cv.datetime,
        vol.Optional(CONF_RETURN_DEPART): cv.datetime,
        vol.Optional(CONF_VEHICLES): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(CONF_ROUTES): vol.All(cv.ensure_list, [vol.In(["fastest", "no_tolls"])]),
        vol.Optional(CONF_PARKING): vol.In(["garage", "outdoor"]),
        vol.Optional(CONF_SENTRY): cv.boolean,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    # The dashboard card ships with the integration: no separate HACS frontend repository or resource to add.
    if hass.http is not None:
        await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(CARD_FILE), True)])
        if "frontend" in hass.config.components:
            add_extra_js_url(hass, f"{CARD_URL}?v={CARD_VERSION}")

    async def plan_trip(call: ServiceCall) -> ServiceResponse:
        entries: list[JoulneyConfigEntry] = hass.config_entries.async_loaded_entries(DOMAIN)
        if call.data.get("config_entry_id"):
            entries = [e for e in entries if e.entry_id == call.data["config_entry_id"]]
        if not entries:
            raise ServiceValidationError("Joulney is not set up")
        entry = entries[0]
        vehicles = vehicle_subentries(entry)
        if wanted := call.data.get(CONF_VEHICLES):
            low = {w.lower() for w in wanted}
            vehicles = [v for v in vehicles if v.title.lower() in low or v.subentry_id in wanted]
        if not vehicles:
            raise ServiceValidationError("No matching vehicles – add a vehicle to the Joulney integration first")
        data: dict[str, Any] = {k: v for k, v in call.data.items() if k not in ("config_entry_id", CONF_VEHICLES)}
        try:
            trip = trip_from_dict(trip_dict(hass, entry, data, vehicles))
            res = await entry.runtime_data.planner.plan(trip)
        except ConfigError as err:
            raise ServiceValidationError(str(err)) from err
        except FetchError as err:
            raise HomeAssistantError(f"Data source unavailable: {err}") from err
        out = to_dict(res)
        out["text"] = render_text(res)
        return out

    hass.services.async_register(
        DOMAIN, SERVICE_PLAN_TRIP, plan_trip, schema=PLAN_SCHEMA, supports_response=SupportsResponse.ONLY
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: JoulneyConfigEntry) -> bool:
    planner = make_planner(hass)
    data = JoulneyData(planner)
    for sub in entry.subentries.values():
        if sub.subentry_type == SUBENTRY_TRIP:
            coordinator = TripCoordinator(hass, entry, sub, planner)
            await coordinator.async_config_entry_first_refresh()
            data.trips[sub.subentry_id] = coordinator
    entry.runtime_data = data
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: JoulneyConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: JoulneyConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
