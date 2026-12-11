"""Home Assistant integration tests (config flow, subentries, sensors, plan_trip action) – offline."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER, ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from tests.offline import fake_plan

DOMAIN = "joulney"
HOME = {"language": "pl", "currency": "PLN", "home_price": 1.2, "home_cheap_price": 0.65,
        "home_cheap_hours": "22:00-06:00"}
VEHICLE = {"preset": "tesla-model-y-lr", "start_level": 90}
ICE = {"preset": "generic-petrol", "start_level": 100}
TRIP = {"destination": "Berlin", "depart": "2026-12-12 08:00:00", "return_depart": "2026-12-13 10:00:00",
        "routes": ["fastest"], "max_speed": 130, "parking": "outdoor", "sentry": True,
        "dest_charger": "Hotel post", "dest_power_kw": 11, "dest_price": 0.59, "dest_currency": "EUR",
        "idle_trigger": "session_start", "idle_grace_minutes": 60, "idle_price_per_minute": 0.1,
        "idle_free_hours": "22:00-07:00"}

PATCH = "joulney.planner.Planner.plan"


async def test_config_flow_and_subentries(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    bad = await hass.config_entries.flow.async_configure(result["flow_id"], {**HOME, "home_cheap_hours": "nonsense"})
    assert bad["errors"] == {"home_cheap_hours": "invalid_hours"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], HOME)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]

    with patch(PATCH, new=fake_plan):
        res = await hass.config_entries.subentries.async_init(
            (entry.entry_id, "vehicle"), context={"source": SOURCE_USER}
        )
        assert res["type"] is FlowResultType.FORM
        res = await hass.config_entries.subentries.async_configure(res["flow_id"], VEHICLE)
        assert res["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()

        res = await hass.config_entries.subentries.async_init((entry.entry_id, "trip"), context={"source": SOURCE_USER})
        res = await hass.config_entries.subentries.async_configure(res["flow_id"], TRIP)
        assert res["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()

    titles = sorted(s.title for s in entry.subentries.values())
    assert titles == ["Berlin", "Tesla Model Y Long Range"]


async def test_sensors_and_action(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Joulney",
        data=HOME,
        subentries_data=[
            ConfigSubentryData(data=VEHICLE, subentry_type="vehicle", title="Model Y", unique_id=None),
            ConfigSubentryData(data=ICE, subentry_type="vehicle", title="Octavia", unique_id=None),
            ConfigSubentryData(data=TRIP, subentry_type="trip", title="Berlin", unique_id=None),
        ],
    )
    entry.add_to_hass(hass)
    with patch(PATCH, new=fake_plan):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        states = {s.entity_id: s for s in hass.states.async_all("sensor")}
        verdict = [s for s in states.values() if "verdict" in s.attributes]
        assert len(verdict) == 1 and verdict[0].state in ("Model Y [najszybsza]", "Octavia [najszybsza]")
        # what the dashboard card reads: the whole comparison on the one entity
        card = verdict[0].attributes
        assert [p["vehicle"] for p in card["plans"]] == ["Model Y", "Octavia"] and card["currency"] == "PLN"
        assert card["plans"][0]["cost"]["total"] > 0 and card["places"][1] == "Berlin" and card["round_trip"]
        costs = [s for s in states.values() if s.attributes.get("unit_of_measurement") == "PLN"]
        assert len(costs) == 3  # savings + 2 vehicle costs
        for s in costs:
            assert float(s.state) >= 0
        socs = [s for s in states.values() if s.attributes.get("unit_of_measurement") == "%"]
        assert len(socs) == 2  # arrival + departure SoC for the EV only
        cost_ev = next(s for s in costs if "strategy" in s.attributes and "Model Y" in s.name)
        assert cost_ev.attributes["checklist"]

        resp = await hass.services.async_call(
            DOMAIN, "plan_trip",
            {"destination": "Praha", "depart": "2026-12-20 07:00:00", "vehicles": ["Model Y"]},
            blocking=True, return_response=True,
        )
        assert resp["plans"][0]["vehicle"] == "Model Y"
        assert "text" in resp and resp["verdict"]

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_card_is_served(hass: HomeAssistant, hass_client) -> None:
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()
    client = await hass_client()
    resp = await client.get("/joulney/joulney-card.js")
    assert resp.status == 200
    body = await resp.text()
    assert 'customElements.define("joulney-card"' in body


async def test_price_sensor_with_tomorrow(hass: HomeAssistant) -> None:
    from custom_components.joulney.trip_builder import home_tariff

    rows = [{"start": f"2026-12-12T{h:02d}:00:00+01:00", "end": f"2026-12-12T{h + 1:02d}:00:00+01:00",
             "value": 0.2 + h / 100} for h in range(23)]
    hass.states.async_set("sensor.nordpool", "0.31", {"unit_of_measurement": "EUR/kWh", "raw_today": rows,
                                                      "raw_tomorrow": [], "friendly_name": "Nord Pool"})
    entry = MockConfigEntry(domain=DOMAIN, data={**HOME, "home_price_entity": "sensor.nordpool"})
    t = home_tariff(hass, entry)
    assert t["source"] == "series" and t["currency"] == "EUR" and len(t["prices"]) == 23
    hass.states.async_set("sensor.flat", "0.9", {"unit_of_measurement": "PLN/kWh"})
    entry = MockConfigEntry(domain=DOMAIN, data={**HOME, "home_price_entity": "sensor.flat"})
    assert home_tariff(hass, entry) == 0.9


async def test_send_to_car(hass: HomeAssistant) -> None:
    from homeassistant.exceptions import ServiceValidationError
    from homeassistant.helpers import device_registry as dr

    entry = MockConfigEntry(
        domain=DOMAIN, title="Joulney", data=HOME,
        subentries_data=[
            ConfigSubentryData(data=VEHICLE, subentry_type="vehicle", title="Model Y", unique_id=None),
            ConfigSubentryData(data=ICE, subentry_type="vehicle", title="Octavia", unique_id=None),
            ConfigSubentryData(data=TRIP, subentry_type="trip", title="Berlin", unique_id=None),
        ],
    )
    entry.add_to_hass(hass)
    cars = {}
    for domain in ("teslemetry", "tesla_fleet"):
        car_entry = MockConfigEntry(domain=domain, title=domain)
        car_entry.add_to_hass(hass)
        cars[domain] = dr.async_get(hass).async_get_or_create(
            config_entry_id=car_entry.entry_id, identifiers={(domain, "VIN1")}, name="Model Y").id
    calls: list[tuple[str, dict]] = []

    async def record(call) -> None:
        calls.append((f"{call.domain}.{call.service}", dict(call.data)))

    hass.services.async_register("teslemetry", "navigation_gps_request", record)
    hass.services.async_register("tesla_fleet", "navigate_to_coordinates", record)
    with patch(PATCH, new=fake_plan):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        # every stop of the way there, in order (Teslemetry takes several)
        resp = await hass.services.async_call(
            DOMAIN, "send_to_car", {"trip": "berlin", "car": cars["teslemetry"], "target": "all_stops", "leg": 0},
            blocking=True, return_response=True)
        assert resp["vehicle"] == "Model Y" and resp["service"] == "teslemetry.navigation_gps_request"
        assert [c[1]["order"] for c in calls] == list(range(1, len(resp["sent"]) + 1)) and len(calls) >= 2
        assert resp["sent"][0]["kind"] == "charge" and resp["sent"][-1]["kind"] == "end"
        assert calls[0][1]["gps"] == {"latitude": resp["sent"][0]["lat"], "longitude": resp["sent"][0]["lon"]}

        # Tesla Fleet: one place, the next charger
        calls.clear()
        resp = await hass.services.async_call(
            DOMAIN, "send_to_car", {"trip": "Berlin", "car": cars["tesla_fleet"], "leg": 0},
            blocking=True, return_response=True)
        assert len(calls) == 1 and calls[0][0] == "tesla_fleet.navigate_to_coordinates" and "order" not in calls[0][1]
        assert resp["sent"][0]["kind"] == "charge"
        try:
            await hass.services.async_call(
                DOMAIN, "send_to_car", {"trip": "Berlin", "car": cars["tesla_fleet"], "target": "all_stops"},
                blocking=True)
            raise AssertionError("Tesla Fleet cannot take every stop")
        except ServiceValidationError:
            pass

    assert await hass.config_entries.async_unload(entry.entry_id)
