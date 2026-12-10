"""Energy / fuel consumption, cold-weather and charging-speed models.

The models are deliberately simple and transparent – every coefficient is a named constant so it can be
calibrated with real logs (Home Assistant history, TeslaMate, ABRP exports) later.
"""

from __future__ import annotations

import bisect
import math
from dataclasses import dataclass, field
from functools import cache

from ..models import EVProfile, ICEProfile
from ..providers.routing import Segment
from ..providers.weather import WeatherSample

G = 9.81
DRIVETRAIN_EFF = 0.90
REGEN_RECOVERY = 0.60
TEMP_REF_C = 20.0
# Extra rolling/aero/battery-resistance losses per °C below reference (air density, tyres, cold cells).
COLD_DRIVE_FACTOR_PER_C = 0.006  # ~+13% at -1°C: denser air, winter tyres, wet/slushy roads, cold cells
RAIN_FACTOR = 0.05
CABIN_TARGET_C = 18.0
HEATER_KW_PER_C_HEAT_PUMP = 0.08
HEATER_KW_PER_C_RESISTIVE = 0.12
HEATER_KW_MAX = 4.0
AC_COOLING_KW_PER_C = 0.08
FUEL_KWH_PER_L = {"pb95": 8.9, "pb98": 8.9, "diesel": 9.9, "lpg": 6.6}
ICE_EFF = 0.30
ICE_COLD_FACTOR_PER_C = 0.002
ICE_RAIN_FACTOR = 0.03
DC_EFFICIENCY = 0.94
AC_EFFICIENCY = 0.88
# Reversible "frozen" capacity: share of usable capacity the BMS hides when the pack is cold.
COLD_CAPACITY_PER_C = 0.004
COLD_CAPACITY_MAX = 0.20
COLD_CAPACITY_REF_C = 10.0
# Battery heating while charging on AC in frost (kW drawn by the pack heater instead of the pack).
AC_COLD_HEATER_KW = 1.0
# After a long park the cabin and the pack have cooled to the air around the car; warming them up in the first
# minutes of driving comes out of the battery (kWh per °C below the target, heat pump cars need less for the cabin).
CABIN_WARMUP_KWH_PER_C = 0.04
BATTERY_WARMUP_KWH_PER_C = 0.04
BATTERY_WARMUP_TARGET_C = 15.0
HEAT_PUMP_CABIN_SHARE = 0.6
# Wind: the forecast is for 10 m above ground; around a car (trees, buildings, the road's own wake) it is weaker.
WIND_CAR_HEIGHT = 0.7
AERO_FIT_FROM_KMH = 60.0  # the speed table above this is fitted as a + b·v² to find the car's air drag b
# A load outside the car (roof box, bikes, trailer): its own air drag ½·ρ·CdA·v² and rolling resistance.
RHO_AIR = 1.2
CRR = 0.011


@dataclass(frozen=True)
class SpeedCap:
    """The driver's cruise limit plus the legal limits that apply with a trailer, per country:
    (motorway or expressway, other roads outside towns)."""

    top: float
    limits: dict[str, tuple[float, float]] = field(default_factory=dict)
    default: tuple[float, float] = (80.0, 80.0)

    def for_country(self, cc: str | None) -> tuple[float, float]:
        fast, other = self.limits.get(cc or "", self.default)
        return min(self.top, fast), min(self.top, other)


Cap = float | SpeedCap


def _caps(seg: Segment, cap: Cap) -> tuple[float, float]:
    return cap.for_country(seg.country) if isinstance(cap, SpeedCap) else (cap, cap)


def interp(table: dict[float, float], x: float) -> float:
    keys = sorted(table)
    if x <= keys[0]:
        return table[keys[0]]
    if x >= keys[-1]:
        # extrapolate quadratically-ish for speeds above the table (aero drag)
        k0, k1 = keys[-2], keys[-1]
        slope = (table[k1] - table[k0]) / (k1 - k0)
        return table[k1] + slope * (x - k1) * 1.2
    i = bisect.bisect_right(keys, x) - 1
    a, b = keys[i], keys[i + 1]
    return table[a] + (table[b] - table[a]) * (x - a) / (b - a)


# On motorways and expressways the car cruises at the driver's limit (or the legal one, if lower); traffic,
# lorries overtaking and roadworks take a little off on average. Map routing speeds there are conservative
# averages (~100 km/h on a 140 km/h motorway) and would hide what driving fast costs.
MOTORWAY_FLOW = 0.95
UNKNOWN_FAST_LIMIT_KMH = 120.0
MIN_SPEED_KMH = 5.0


def road_speeds(seg: Segment, speed_cap: Cap) -> list[tuple[float, float]]:
    """(km, km/h) pieces of a segment at the given cruise limit."""
    fast_cap, other_cap = _caps(seg, speed_cap)
    if not seg.roads:
        return [(seg.length_km, max(MIN_SPEED_KMH, min(seg.speed_kmh, fast_cap if seg.highway else other_cap)))]
    total = sum(r[0] for r in seg.roads) or 1.0
    scale = seg.length_km / total
    out = []
    for km, routed, limit, fast in seg.roads:
        if fast:
            v = min(fast_cap, UNKNOWN_FAST_LIMIT_KMH if limit is None else limit) * MOTORWAY_FLOW
        else:
            v = min(routed, other_cap, math.inf if limit is None else limit)
        out.append((km * scale, max(MIN_SPEED_KMH, v)))
    return out


def _base(table: dict[float, float], pieces: list[tuple[float, float]]) -> float:
    return sum(interp(table, v) * km for km, v in pieces) / 100


@cache
def _aero(table: tuple[tuple[float, float], ...]) -> float:
    """b in consumption ≈ a + b·v² (per 100 km), least squares over the table's faster speeds – the share that
    grows with the square of the air speed, i.e. drag. No new vehicle data needed."""
    pts = [(v, c) for v, c in table if v >= AERO_FIT_FROM_KMH] or list(table)
    if len(pts) < 2:
        return 0.0
    xs = [v * v for v, _ in pts]
    mx, my = sum(xs) / len(xs), sum(c for _, c in pts) / len(pts)
    den = sum((x - mx) ** 2 for x in xs)
    return max(0.0, sum((x - mx) * (c - my) for x, (_, c) in zip(xs, pts, strict=True)) / den) if den else 0.0


def headwind_kmh(seg: Segment, wx: WeatherSample) -> float:
    """The wind's component against the direction of travel at 10 m (negative = tailwind); 0 without a forecast."""
    if wx.wind_dir is None or seg.bearing is None or wx.wind_kmh <= 0:
        return 0.0
    return wx.wind_kmh * math.cos(math.radians(wx.wind_dir - seg.bearing))


def wind_extra(table: dict[float, float], pieces: list[tuple[float, float]], head_kmh: float) -> float:
    """Extra energy (table units) over the pieces from a headwind: drag at (v + w)² instead of v²."""
    if head_kmh == 0:
        return 0.0
    b = _aero(tuple(sorted(table.items())))
    w = head_kmh * WIND_CAR_HEIGHT
    return sum(b * ((v + w) * abs(v + w) - v * v) * km for km, v in pieces) / 100


def ev_wind_kwh(ev: EVProfile, seg: Segment, wx: WeatherSample, speed_cap: Cap) -> float:
    return wind_extra(ev.consumption, road_speeds(seg, speed_cap), headwind_kmh(seg, wx))


def ice_wind_l(ice: ICEProfile, seg: Segment, wx: WeatherSample, speed_cap: Cap) -> float:
    return wind_extra(ice.consumption, road_speeds(seg, speed_cap), headwind_kmh(seg, wx))


def load_wheel_kwh(cda: float, kg: float, pieces: list[tuple[float, float]], head_kmh: float) -> float:
    """Energy at the wheels (kWh) a load outside the car adds on flat road: its air drag, in the wind the car
    feels, and the rolling resistance of its mass."""
    if cda <= 0 and kg <= 0:
        return 0.0
    w = head_kmh * WIND_CAR_HEIGHT
    joules = 0.0
    for km, v in pieces:
        air = (v + w) / 3.6
        joules += (0.5 * RHO_AIR * cda * air * abs(air) + CRR * kg * G) * km * 1000
    return joules / 3.6e6


def ev_load_kwh(ev: EVProfile, seg: Segment, wx: WeatherSample, speed_cap: Cap) -> float:
    """What the load adds to the battery's energy on this segment (climbs included, part of descents back)."""
    if ev.extra_cda_m2 <= 0 and ev.extra_kg <= 0:
        return 0.0
    flat = load_wheel_kwh(ev.extra_cda_m2, ev.extra_kg, road_speeds(seg, speed_cap), headwind_kmh(seg, wx))
    hills = ev.extra_kg * G * (seg.elev_gain_m / DRIVETRAIN_EFF - seg.elev_loss_m * REGEN_RECOVERY) / 3.6e6
    return flat / DRIVETRAIN_EFF + hills


def ice_load_l(ice: ICEProfile, seg: Segment, wx: WeatherSample, speed_cap: Cap) -> float:
    if ice.extra_cda_m2 <= 0 and ice.extra_kg <= 0:
        return 0.0
    flat = load_wheel_kwh(ice.extra_cda_m2, ice.extra_kg, road_speeds(seg, speed_cap), headwind_kmh(seg, wx))
    return (flat + ice.extra_kg * G * seg.elev_gain_m / 3.6e6) / (FUEL_KWH_PER_L[ice.fuel] * ICE_EFF)


def ev_segment_kwh(ev: EVProfile, seg: Segment, wx: WeatherSample, speed_cap: Cap) -> float:
    pieces = road_speeds(seg, speed_cap)
    hours = sum(km / v for km, v in pieces)
    base = _base(ev.consumption, pieces)
    mult = 1 + COLD_DRIVE_FACTOR_PER_C * max(0.0, TEMP_REF_C - wx.temp_c)
    if wx.precip_mm > 0.3:
        mult += RAIN_FACTOR
    per_c = HEATER_KW_PER_C_HEAT_PUMP if ev.heat_pump else HEATER_KW_PER_C_RESISTIVE
    hvac_kw = min(HEATER_KW_MAX, max(0.0, CABIN_TARGET_C - wx.temp_c) * per_c)
    hvac_kw += max(0.0, wx.temp_c - 26) * AC_COOLING_KW_PER_C
    climb = ev.mass_kg * G * seg.elev_gain_m / 3.6e6 / DRIVETRAIN_EFF
    descent = ev.mass_kg * G * seg.elev_loss_m / 3.6e6 * REGEN_RECOVERY
    wind = wind_extra(ev.consumption, pieces, headwind_kmh(seg, wx))
    load = ev_load_kwh(ev, seg, wx, speed_cap)
    return max(0.02 * seg.length_km, base * mult + wind + hvac_kw * hours + climb - descent + load)


def ice_segment_l(ice: ICEProfile, seg: Segment, wx: WeatherSample, speed_cap: Cap) -> float:
    pieces = road_speeds(seg, speed_cap)
    base = _base(ice.consumption, pieces)
    mult = 1 + ICE_COLD_FACTOR_PER_C * max(0.0, 15 - wx.temp_c)
    if wx.precip_mm > 0.3:
        mult += ICE_RAIN_FACTOR
    climb_l = ice.mass_kg * G * seg.elev_gain_m / 3.6e6 / (FUEL_KWH_PER_L[ice.fuel] * ICE_EFF)
    load = ice_load_l(ice, seg, wx, speed_cap)
    return max(0.01 * base, base * mult + wind_extra(ice.consumption, pieces, headwind_kmh(seg, wx)) + climb_l + load)


def segment_hours(seg: Segment, speed_cap: Cap) -> float:
    if not seg.roads:
        natural = seg.duration_s / 3600
        fast_cap, other_cap = _caps(seg, speed_cap)
        cap = fast_cap if seg.highway else other_cap
        capped = seg.length_km / cap if cap > 0 else natural
        return max(natural, capped)
    return sum(km / v for km, v in road_speeds(seg, speed_cap))


def cold_capacity_loss_pct(temp_c: float) -> float:
    """Percentage points of displayed SoC temporarily unavailable when the pack is cold (comes back when warm)."""
    return 100 * min(COLD_CAPACITY_MAX, max(0.0, COLD_CAPACITY_REF_C - temp_c) * COLD_CAPACITY_PER_C)


def dc_temp_factor(battery_temp_c: float) -> float:
    """Share of the nominal charging curve available at a given pack temperature."""
    if battery_temp_c >= 20:
        return 1.0
    return max(0.25, 0.30 + 0.035 * battery_temp_c)


def battery_temp_estimate(ambient_c: float, hours_driving: float, preconditioned: bool,
                          start_c: float | None = None) -> float:
    if preconditioned:
        return 25.0
    return min(25.0, max(ambient_c, start_c if start_c is not None else ambient_c) + 8.0 * hours_driving)


def cold_start_kwh(ev: EVProfile, parked_c: float) -> float:
    """Energy to warm the cabin and the pack of a car that has been parked at ``parked_c``."""
    cabin = max(0.0, CABIN_TARGET_C - parked_c) * CABIN_WARMUP_KWH_PER_C
    if ev.heat_pump:
        cabin *= HEAT_PUMP_CABIN_SHARE
    return cabin + max(0.0, BATTERY_WARMUP_TARGET_C - parked_c) * BATTERY_WARMUP_KWH_PER_C


def curve_kw(curve: list[tuple[float, float]], soc_pct: float) -> float:
    pts = sorted(curve)
    if soc_pct <= pts[0][0]:
        return pts[0][1]
    for (s0, p0), (s1, p1) in zip(pts, pts[1:], strict=False):
        if s0 <= soc_pct <= s1:
            return p0 + (p1 - p0) * (soc_pct - s0) / (s1 - s0) if s1 > s0 else p1
    return pts[-1][1]
