"""Constants for the Joulney integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "joulney"
UPDATE_INTERVAL = timedelta(hours=1)

SUBENTRY_VEHICLE = "vehicle"
SUBENTRY_TRIP = "trip"

CONF_LANGUAGE = "language"
CONF_CURRENCY = "currency"
CONF_HOME_PRICE = "home_price"
CONF_HOME_CHEAP_PRICE = "home_cheap_price"
CONF_HOME_CHEAP_HOURS = "home_cheap_hours"
CONF_HOME_PRICE_ENTITY = "home_price_entity"

CONF_PRESET = "preset"
CONF_NAME = "name"
CONF_SOC_ENTITY = "soc_entity"
CONF_START_LEVEL = "start_level"
CONF_BATTERY_KWH = "battery_kwh"
CONF_CONSUMPTION_SCALE = "consumption_scale"
CONF_ARRIVAL_SOC = "arrival_soc"
CONF_SUBSCRIPTIONS = "subscriptions"
CONF_FUEL_PRICE = "home_fuel_price"

CONF_DESTINATION = "destination"
CONF_DEPART = "depart"
CONF_RETURN_DEPART = "return_depart"
CONF_ROUTES = "routes"
CONF_MAX_SPEED = "max_speed"
CONF_PARKING = "parking"
CONF_SENTRY = "sentry"
CONF_VEHICLES = "vehicles"
CONF_DEST_CHARGER = "dest_charger"
CONF_DEST_POWER = "dest_power_kw"
CONF_DEST_PRICE = "dest_price"
CONF_DEST_CURRENCY = "dest_currency"
CONF_IDLE_TRIGGER = "idle_trigger"
CONF_IDLE_GRACE = "idle_grace_minutes"
CONF_IDLE_PRICE = "idle_price_per_minute"
CONF_IDLE_FREE = "idle_free_hours"

SERVICE_PLAN_TRIP = "plan_trip"
SERVICE_SEND_TO_CAR = "send_to_car"
