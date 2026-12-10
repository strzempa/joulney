"""Weather from Open-Meteo (forecast up to 16 days; beyond that last year's observations as a proxy)."""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from ..geo import haversine_km
from ..http import BaseHttp

FORECAST = "https://api.open-meteo.com/v1/forecast"
ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_DAYS = 16
HOURLY = "temperature_2m,precipitation,wind_speed_10m,wind_direction_10m"


@dataclass
class WeatherSample:
    temp_c: float
    precip_mm: float
    wind_kmh: float
    wind_dir: float | None = None  # where the wind blows from (degrees); None = no forecast, wind ignored


@dataclass
class WeatherGrid:
    points: list[tuple[float, float]]
    hours: list[list[datetime]]
    values: list[list[WeatherSample]]
    source: str = "open-meteo forecast"
    notes: list[str] = field(default_factory=list)

    def at(self, lat: float, lon: float, when: datetime) -> WeatherSample:
        if not self.points:
            return WeatherSample(10.0, 0.0, 10.0)
        cache = self.__dict__.setdefault("_nearest", {})
        i = cache.get((lat, lon))
        if i is None:
            i = cache[(lat, lon)] = min(range(len(self.points)),
                                        key=lambda k: haversine_km(lat, lon, *self.points[k]))
        hrs = self.hours[i]
        if not hrs:
            return WeatherSample(10.0, 0.0, 10.0)
        w = when.astimezone(UTC)
        j = bisect.bisect_left(hrs, w)  # the nearest hour (the earlier one on a tie)
        if j == len(hrs) or (j > 0 and (w - hrs[j - 1]) <= (hrs[j] - w)):
            j -= 1
        return self.values[i][j]

    def min_temp(self, lat: float, lon: float, start: datetime, end: datetime) -> float:
        t, out = start, []
        while t <= end:
            out.append(self.at(lat, lon, t).temp_c)
            t += timedelta(hours=1)
        return min(out) if out else self.at(lat, lon, start).temp_c


class OpenMeteo:
    def __init__(self, http: BaseHttp) -> None:
        self.http = http

    async def grid(self, points: list[tuple[float, float]], start: datetime, end: datetime) -> WeatherGrid:
        today = datetime.now(UTC).date()
        s, e = start.astimezone(UTC).date(), end.astimezone(UTC).date() + timedelta(days=1)
        notes: list[str] = []
        if today <= s and e <= today + timedelta(days=FORECAST_DAYS - 1):
            url, source = FORECAST, "open-meteo forecast"
            ss, ee = s, e
            ttl = 3 * 3600
        else:
            # Outside the forecast horizon: use the same dates one year earlier as a climatological proxy.
            url, source = ARCHIVE, "open-meteo archive (same dates last year)"
            ss, ee = _year_back(s), _year_back(e)
            if ee >= today - timedelta(days=5):  # archive lags a few days
                ss, ee = ss - timedelta(days=7), ee - timedelta(days=7)
            ttl = 30 * 86400
            notes.append("weather_proxy")
        lats = ",".join(f"{p[0]:.3f}" for p in points)
        lons = ",".join(f"{p[1]:.3f}" for p in points)
        data = await self.http.get_json(
            url,
            {
                "latitude": lats,
                "longitude": lons,
                "hourly": HOURLY,
                "timezone": "UTC",
                "start_date": ss.isoformat(),
                "end_date": ee.isoformat(),
                "wind_speed_unit": "kmh",
            },
            ttl=ttl,
        )
        if isinstance(data, dict):
            data = [data]
        shift = (s - ss) if url == ARCHIVE else timedelta(0)
        hours, values = [], []
        for d in data:
            h = d["hourly"]
            hrs = [datetime.fromisoformat(t).replace(tzinfo=UTC) + shift for t in h["time"]]
            vals = [
                WeatherSample(
                    temp_c=_num(h["temperature_2m"][k], 10.0),
                    precip_mm=_num(h["precipitation"][k], 0.0),
                    wind_kmh=_num(h["wind_speed_10m"][k], 0.0),
                    # last year's wind on the same date is chance, not a forecast: left out
                    wind_dir=None if url == ARCHIVE else _opt(h.get("wind_direction_10m", [None] * len(hrs))[k]),
                )
                for k in range(len(hrs))
            ]
            hours.append(hrs)
            values.append(vals)
        return WeatherGrid(points, hours, values, source, notes)


def _num(v: float | None, default: float) -> float:
    return default if v is None else float(v)


def _opt(v: float | None) -> float | None:
    return None if v is None else float(v)


def _year_back(d: date) -> date:
    try:
        return d.replace(year=d.year - 1)
    except ValueError:  # 29 Feb
        return d.replace(year=d.year - 1, day=28)
