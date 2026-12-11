"""Sensors for each configured trip: verdict, savings and per vehicle × route cost, time and SoC."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from joulney.presets import PRESETS

from . import JoulneyConfigEntry
from .const import CONF_CURRENCY, CONF_LANGUAGE, CONF_PRESET, CONF_ROUTES, DOMAIN
from .coordinator import TripCoordinator

NAMES = {
    "pl": {"verdict": "Rekomendacja", "savings": "Oszczędność", "cost": "koszt", "time": "czas",
           "arrival": "SoC na miejscu", "morning": "SoC przed powrotem"},
    "en": {"verdict": "Recommendation", "savings": "Savings", "cost": "cost", "time": "time",
           "arrival": "arrival SoC", "morning": "departure SoC"},
}


@dataclass(frozen=True, kw_only=True)
class PlanSensorDescription(SensorEntityDescription):
    value: Callable[[dict[str, Any]], Any]
    ev_only: bool = False
    name_key: str = ""


PLAN_SENSORS = (
    PlanSensorDescription(
        key="cost", name_key="cost", device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL, suggested_display_precision=2,
        value=lambda p: p["cost"]["total"],
    ),
    PlanSensorDescription(
        key="time", name_key="time", device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES, value=lambda p: p["time_min"]["total"],
    ),
    PlanSensorDescription(
        key="arrival_soc", name_key="arrival", native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY, ev_only=True,
        value=lambda p: p["stay"]["soc_arrival_pct"] if p.get("stay") else None,
    ),
    PlanSensorDescription(
        key="departure_soc", name_key="morning", native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY, ev_only=True,
        value=lambda p: p["stay"]["soc_departure_pct"] if p.get("stay") else None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: JoulneyConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    data = {**entry.data, **entry.options}
    lang = data.get(CONF_LANGUAGE, "en")
    names = NAMES.get(lang, NAMES["en"])
    currency = data.get(CONF_CURRENCY, "EUR")
    for trip_id, coord in entry.runtime_data.trips.items():
        entities: list[SensorEntity] = [
            VerdictSensor(coord, trip_id, names["verdict"]),
            SavingsSensor(coord, trip_id, names["savings"], currency),
        ]
        routes = coord.trip_sub.data.get(CONF_ROUTES) or ["fastest"]
        for vsub in coord.vehicle_subs:
            is_ev = PRESETS.get(vsub.data.get(CONF_PRESET, ""), {}).get("type") == "ev"
            for variant in routes:
                for desc in PLAN_SENSORS:
                    if desc.ev_only and not is_ev:
                        continue
                    label = f"{vsub.title} [{variant}] {names[desc.name_key]}"
                    entities.append(PlanSensor(coord, trip_id, vsub.subentry_id, variant, desc, label, currency))
        async_add_entities(entities, config_subentry_id=trip_id)


class _TripEntity(CoordinatorEntity[TripCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coord: TripCoordinator, trip_id: str) -> None:
        super().__init__(coord)
        self._trip_id = trip_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, trip_id)},
            name=coord.trip_sub.title,
            manufacturer="Joulney",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def _report(self) -> dict[str, Any] | None:
        return (self.coordinator.data or {}).get("report")


class VerdictSensor(_TripEntity):
    _attr_icon = "mdi:car-electric"

    def __init__(self, coord: TripCoordinator, trip_id: str, name: str) -> None:
        super().__init__(coord, trip_id)
        self._attr_unique_id = f"{trip_id}_verdict"
        self._attr_name = name

    @property
    def native_value(self) -> str | None:
        r = self._report
        return r["cheapest"][:255] if r else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        r = self._report
        if not r:
            return None
        return {
            "verdict": r["verdict"],
            "route_verdicts": r["route_verdicts"],
            "fastest": r["fastest"],
            "extra_minutes": r["extra_minutes"],
            "routes": r["routes"],
            "warnings": r["warnings"],
            "sources": r["sources"],
            "generated": r["generated"],
            # for the Joulney card: the whole comparison from one entity
            "places": r.get("places", []),
            "round_trip": r.get("round_trip", False),
            "currency": r.get("currency"),
            "savings": r.get("savings"),
            "plans": [{
                "vehicle": p["vehicle"], "kind": p["kind"], "route": p["route"], "label": p.get("label"),
                "route_label": p.get("route_label"), "feasible": p["feasible"], "cost": p["cost"],
                "time_min": p["time_min"], "stops": p.get("stops"),
            } for p in r["plans"]],
        }


class SavingsSensor(_TripEntity):
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:cash-plus"

    def __init__(self, coord: TripCoordinator, trip_id: str, name: str, currency: str) -> None:
        super().__init__(coord, trip_id)
        self._attr_unique_id = f"{trip_id}_savings"
        self._attr_name = name
        self._attr_native_unit_of_measurement = currency

    @property
    def native_value(self) -> float | None:
        r = self._report
        return r["savings"] if r else None


class PlanSensor(_TripEntity):
    entity_description: PlanSensorDescription

    def __init__(self, coord: TripCoordinator, trip_id: str, vehicle_id: str, variant: str,
                 desc: PlanSensorDescription, name: str, currency: str) -> None:
        super().__init__(coord, trip_id)
        self.entity_description = desc
        self._vehicle_id = vehicle_id
        self._variant = variant
        self._attr_unique_id = f"{trip_id}_{vehicle_id}_{variant}_{desc.key}"
        self._attr_name = name
        if desc.device_class == SensorDeviceClass.MONETARY:
            self._attr_native_unit_of_measurement = currency

    def _plan(self) -> dict[str, Any] | None:
        data = self.coordinator.data or {}
        report, ids = data.get("report"), data.get("vehicle_ids", [])
        if not report or self._vehicle_id not in ids:
            return None
        idx = ids.index(self._vehicle_id)
        routes = list(report["routes"])
        if self._variant not in routes:
            return None
        pos = idx * len(routes) + routes.index(self._variant)
        plans = report["plans"]
        return plans[pos] if pos < len(plans) else None

    @property
    def available(self) -> bool:
        return super().available and self._plan() is not None

    @property
    def native_value(self) -> Any:
        p = self._plan()
        return None if p is None else self.entity_description.value(p)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.key != "cost":
            return None
        p = self._plan()
        if p is None:
            return None
        return {
            "breakdown": p["cost"],
            "time_min": p["time_min"],
            "feasible": p["feasible"],
            "strategy": p["strategy"],
            "checklist": p["checklist"],
            "stay": p["stay"],
        }
