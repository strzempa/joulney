"""Small geometry helpers (no external deps)."""

from __future__ import annotations

import bisect
import math

EARTH_R_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R_KM * math.asin(math.sqrt(a))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Initial compass bearing from the first point to the second (0 = north, 90 = east)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def decode_polyline(encoded: str, precision: int = 6) -> list[tuple[float, float]]:
    """Decode a Google-style encoded polyline (Valhalla uses precision 6)."""
    coords: list[tuple[float, float]] = []
    index = lat = lon = 0
    factor = 10**precision
    n = len(encoded)
    while index < n:
        vals = []
        for _ in range(2):
            shift = result = 0
            while True:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            vals.append(~(result >> 1) if result & 1 else result >> 1)
        lat += vals[0]
        lon += vals[1]
        coords.append((lat / factor, lon / factor))
    return coords


def cumulative_km(points: list[tuple[float, float]]) -> list[float]:
    out = [0.0]
    for (a, b), (c, d) in zip(points, points[1:], strict=False):
        out.append(out[-1] + haversine_km(a, b, c, d))
    return out


def point_at_km(points: list[tuple[float, float]], cum: list[float], km: float) -> tuple[float, float]:
    if km <= 0:
        return points[0]
    if km >= cum[-1]:
        return points[-1]
    i = bisect.bisect_right(cum, km) - 1
    seg = cum[i + 1] - cum[i]
    f = 0.0 if seg == 0 else (km - cum[i]) / seg
    return (
        points[i][0] + f * (points[i + 1][0] - points[i][0]),
        points[i][1] + f * (points[i + 1][1] - points[i][1]),
    )


def resample(points: list[tuple[float, float]], cum: list[float], step_km: float) -> list[tuple[float, float]]:
    total = cum[-1]
    n = max(1, int(total // step_km))
    out = [point_at_km(points, cum, i * total / n) for i in range(n + 1)]
    return out


def nearest_on_route(
    samples: list[tuple[float, float]], sample_km: list[float], lat: float, lon: float
) -> tuple[float, float]:
    """Return (route_km, distance_km_from_route) using a pre-sampled route."""
    best_i, best_d = 0, float("inf")
    for i, (a, b) in enumerate(samples):
        d = haversine_km(a, b, lat, lon)
        if d < best_d:
            best_i, best_d = i, d
    return sample_km[best_i], best_d
