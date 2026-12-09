"""Starter vehicle presets. Values are approximate community figures – calibrate with your own data.

Consumption tables: km/h -> kWh/100 km (EV) or l/100 km (ICE) at ~20°C, flat road, no HVAC.
"""

from __future__ import annotations

from typing import Any

_TESLA_CURVE = [(0, 170), (10, 250), (20, 240), (30, 200), (40, 160), (50, 130), (60, 105), (70, 80),
                (80, 60), (90, 35), (100, 10)]

PRESETS: dict[str, dict[str, Any]] = {
    "tesla-model-3-lr": {
        "type": "ev", "brand": "tesla", "name": "Tesla Model 3 Long Range", "battery_kwh": 75.0, "mass_kg": 1850,
        "consumption": {50: 10.5, 90: 13.5, 110: 16.0, 130: 19.5, 150: 24.0},
        "charge_curve": _TESLA_CURVE, "ac_max_kw": 11, "heat_pump": True, "standby_w": 25, "sentry_w": 250,
    },
    "tesla-model-y-lr": {
        "type": "ev", "brand": "tesla", "name": "Tesla Model Y Long Range", "battery_kwh": 75.0, "mass_kg": 2000,
        "consumption": {50: 12.5, 90: 15.5, 110: 18.0, 130: 21.5, 150: 26.5},
        "charge_curve": _TESLA_CURVE, "ac_max_kw": 11, "heat_pump": True, "standby_w": 25, "sentry_w": 250,
    },
    "vw-id4-77": {
        "type": "ev", "brand": "volkswagen", "name": "Volkswagen ID.4 Pro 77 kWh", "battery_kwh": 77.0, "mass_kg": 2120,
        "consumption": {50: 13.5, 90: 16.5, 110: 19.5, 130: 23.5, 150: 28.5},
        "charge_curve": [(0, 110), (10, 135), (30, 130), (50, 100), (60, 85), (70, 70), (80, 55), (90, 25),
                         (100, 7)],
        "ac_max_kw": 11, "heat_pump": False, "standby_w": 20, "sentry_w": 0,
    },
    "hyundai-ioniq5-77": {
        "type": "ev", "brand": "hyundai", "name": "Hyundai Ioniq 5 77 kWh", "battery_kwh": 74.0, "mass_kg": 2000,
        "consumption": {50: 12.5, 90: 16.0, 110: 19.0, 130: 23.0, 150: 28.0},
        "charge_curve": [(0, 200), (10, 235), (50, 230), (65, 200), (75, 150), (80, 110), (90, 50), (100, 10)],
        "ac_max_kw": 11, "heat_pump": True, "standby_w": 20, "sentry_w": 0,
    },
    "generic-ev-60": {
        "type": "ev", "brand": "generic", "name": "Generic EV 60 kWh", "battery_kwh": 60.0, "mass_kg": 1800,
        "consumption": {50: 12.5, 90: 15.5, 110: 18.5, 130: 22.0, 150: 27.0},
        "charge_curve": [(0, 100), (10, 120), (40, 110), (60, 85), (80, 50), (90, 25), (100, 7)],
        "ac_max_kw": 11, "heat_pump": False, "standby_w": 25, "sentry_w": 0,
    },
    "generic-petrol": {
        "type": "ice", "name": "Petrol car (Pb95)", "fuel": "pb95", "tank_l": 50, "mass_kg": 1400,
        "consumption": {50: 5.5, 90: 5.8, 110: 6.5, 130: 7.6, 150: 9.0},
    },
    "generic-diesel": {
        "type": "ice", "name": "Diesel car", "fuel": "diesel", "tank_l": 55, "mass_kg": 1550,
        "consumption": {50: 4.6, 90: 4.9, 110: 5.5, 130: 6.4, 150: 7.6},
    },
    "generic-lpg": {
        "type": "ice", "name": "LPG car", "fuel": "lpg", "tank_l": 45, "mass_kg": 1450,
        "consumption": {50: 7.0, 90: 7.4, 110: 8.3, 130: 9.7, 150: 11.5},
    },
}
