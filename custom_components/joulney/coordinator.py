"""Data update coordinator: re-plans a configured trip periodically (forecasts and prices change)."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from joulney.config import ConfigError, trip_from_dict
from joulney.http import FetchError, Http
from joulney.planner import Planner, PlanResult
from joulney.providers.eipa import DEFAULT_SNAPSHOT_URL as EIPA_SNAPSHOT
from joulney.report import to_dict

from .const import DOMAIN, UPDATE_INTERVAL
from .trip_builder import selected_vehicles, trip_dict

_LOGGER = logging.getLogger(__name__)


def make_planner(hass: HomeAssistant) -> Planner:
    http = Http(session=async_get_clientsession(hass), cache_dir=hass.config.path(".storage", "joulney_cache"))
    return Planner(http, eipa_snapshot_url=EIPA_SNAPSHOT)


class TripCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """One coordinator per trip subentry. data = {"result": PlanResult, "report": dict, "vehicle_ids": [...]}."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, trip: ConfigSubentry, planner: Planner) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {trip.title}",
            update_interval=UPDATE_INTERVAL,
        )
        self.trip_sub = trip
        self.planner = planner

    @property
    def vehicle_subs(self) -> list[ConfigSubentry]:
        assert self.config_entry is not None
        return selected_vehicles(self.config_entry, dict(self.trip_sub.data))

    async def _async_update_data(self) -> dict[str, Any]:
        assert self.config_entry is not None
        vehicles = self.vehicle_subs
        if not vehicles:
            raise UpdateFailed("Add at least one vehicle to Joulney")
        try:
            trip = trip_from_dict(trip_dict(self.hass, self.config_entry, dict(self.trip_sub.data), vehicles))
        except (ConfigError, KeyError, ValueError) as err:
            raise UpdateFailed(f"Invalid trip configuration: {err}") from err
        last = trip.return_depart or trip.depart
        if last < dt_util.now() - timedelta(hours=12):
            # Trip is over: keep the last plan, stop hitting public APIs.
            self.update_interval = None
            if self.data:
                return self.data
        try:
            result: PlanResult = await self.planner.plan(trip)
        except FetchError as err:
            raise UpdateFailed(f"Data source unavailable: {err}") from err
        return {
            "result": result,
            "report": to_dict(result),
            "vehicle_ids": [s.subentry_id for s in vehicles],
        }
