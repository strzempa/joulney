"""Orchestrates data fetching and the simulation for every vehicle × route variant."""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any
from zoneinfo import ZoneInfo

from .engine.breaks import apply_breaks
from .engine.context import Ctx
from .engine.home import HomeCharge, home_price
from .engine.legs import (
    STOP_HASSLE_MIN,
    LegResult,
    country_at,
    country_prices,
    simulate_ev_leg,
    simulate_ice_leg,
    time_value_per_min,
)
from .engine.night import MAX_OTHERS as NIGHT_MAX_OTHERS
from .engine.night import WINDOW_KM as NIGHT_WINDOW_KM
from .engine.night import (
    NightOption,
    NightPlan,
    NightStop,
    hotel_departure,
    nights_needed,
    rank_hotels,
    with_nights,
)
from .engine.phev import (
    DC_TARGET_PCT,
    PhevLeg,
    Saver,
    allocate,
    choose_dc,
    dc_stop_maker,
    fuel_price,
    litres_after,
    modes_of,
    phev_segments,
    spend,
)
from .engine.queues import Holidays, bundled_holidays
from .engine.refuel import plan_refuels
from .engine.speed import SpeedAdvice, speed_advice
from .engine.stations import MAX_OFF_HIGHWAY_KM
from .engine.stay import StayResult, plan_stay
from .engine.stress import StressResult, stress_test
from .engine.subscriptions import SubscriptionOffer, owned_plans, subscription_advice, with_plans
from .engine.wind_time import WindTime, best_departure
from .geo import resample
from .http import BaseHttp, FetchError
from .models import (
    NETWORK_ALIASES,
    Charger,
    DynamicTariff,
    EVProfile,
    ICEProfile,
    Location,
    PHEVProfile,
    Trip,
    Vehicle,
    in_network,
)
from .providers.chargers import Overpass
from .providers.community import DEFAULT_BASE_URL, CommunityData, TollEstimate, bundled
from .providers.eipa import EipaStations
from .providers.eipa import merge as eipa_merge
from .providers.electricity import (
    DEFAULT_ADDER_EUR,
    PSE,
    VAT,
    EnergyCharts,
    zone_for,
)
from .providers.fuel import FuelPrices, OilBulletin
from .providers.fx import NBP, Rates
from .providers.geocoding import Nominatim
from .providers.hotels import STAY_SHOWN, Hotel, hotels_along, hotels_near, room_price_eur
from .providers.routing import VALHALLA, Route, Segment, Valhalla
from .providers.stations import COUNTRIES as STATION_COUNTRIES
from .providers.stations import FuelStationPrices
from .providers.stations import along as stations_along
from .providers.weather import OpenMeteo

_LOGGER = logging.getLogger(__name__)

COUNTRY_SAMPLE_KM = 50.0
WEATHER_POINTS = 20
ASSUMED_CHARGER_SPACING_KM = 60.0


@dataclass
class RouteInfo:
    """One route variant over the whole itinerary: a route and its chargers per leg."""

    variant: str
    legs: list[Route]
    tolls: TollEstimate
    toll_cost: float
    chargers: list[list[Charger]]
    chargers_assumed: bool = False
    round_trip: bool = False
    dc_prices: dict[str, float] = field(default_factory=dict)  # typical DC price per country, trip currency

    @property
    def outbound(self) -> Route:
        return self.legs[0]

    @property
    def back(self) -> Route | None:
        return self.legs[-1] if self.round_trip and len(self.legs) > 1 else None

    @property
    def chargers_out(self) -> list[Charger]:
        return self.chargers[0]

    @property
    def distance_km(self) -> float:
        return sum(r.distance_km for r in self.legs)

    @property
    def duration_s(self) -> float:
        return sum(r.duration_s for r in self.legs)

    @property
    def countries(self) -> list[str]:
        return list(dict.fromkeys(cc for r in self.legs for cc in r.countries))


@dataclass
class VehiclePlan:
    vehicle: Vehicle
    variant: str
    legs: list[LegResult]
    stays: list[StayResult | None]  # the stay after each leg (None: home, or a car that needs no plan)
    cost_home: float
    cost_en_route: float
    cost_destination: float
    cost_tolls: float
    arrival_target_pct: float | None = None
    warnings: list[str] = field(default_factory=list)
    round_trip: bool = False
    speed_advice: list[SpeedAdvice | None] = field(default_factory=list)  # per leg (EVs)
    alternatives: list[ChargingAlternative] = field(default_factory=list)  # other ways to charge (EVs)
    subscriptions: list[SubscriptionOffer] = field(default_factory=list)  # would a monthly plan pay off
    stress: StressResult | None = None  # the plan in worse conditions (EVs)
    price_saving: float = 0.0  # fuel bought where it is cheaper vs filling up whenever the reserve is reached
    phev: PhevPlan | None = None  # plug-in hybrids: battery use, charging, other ways to charge

    @property
    def outbound(self) -> LegResult:
        return self.legs[0]

    @property
    def stay(self) -> StayResult | None:
        return self.stays[0] if self.stays else None

    @property
    def return_leg(self) -> LegResult | None:
        return self.legs[-1] if self.round_trip and len(self.legs) > 1 else None

    @property
    def total_cost(self) -> float:
        return self.cost_home + self.cost_en_route + self.cost_destination + self.cost_tolls

    @property
    def drive_min(self) -> float:
        return sum(leg.drive_min for leg in self.legs)

    @property
    def stop_min(self) -> float:
        return sum(leg.stop_min for leg in self.legs)

    @property
    def break_min(self) -> float:
        return sum(leg.break_min for leg in self.legs)

    @property
    def total_min(self) -> float:
        return self.drive_min + self.stop_min + self.break_min

    @property
    def feasible(self) -> bool:
        return all(leg.feasible for leg in self.legs)

    @property
    def label(self) -> str:
        return f"{self.vehicle.name} [{self.variant}]"


@dataclass
class PhevPlan:
    """How a plug-in hybrid's plan uses its battery."""

    charging: list[str]
    soc_start_pct: float
    soc_end_pct: float
    battery_kwh: float  # taken from the battery over the trip
    ev_km: float
    km: float
    litres: float
    kwh_home: float  # from the grid at home to refill after the trip
    kwh_stays: float  # charged during stays
    kwh_route: float  # charged at DC stops on the way
    naive_litres: float  # more fuel with the same charging if the battery were used from the start until empty
    naive_cost: float
    fuel_price: float  # average on the route, trip currency per litre
    dest_found: list[tuple[str, float]] = field(default_factory=list)  # a nearby charger it uses: name, walk m
    not_worth: list[str] = field(default_factory=list)  # allowed but left out: "dest", "route_dc"
    options: list[tuple[list[str], VehiclePlan]] = field(default_factory=list)  # the trip charged other ways


@dataclass
class ChargingAlternative:
    """Another way to charge on the same route: a different objective or a single network."""

    keys: list[str]  # "recommended", "cheapest", "fastest", "fewest_stops", "network:<name>"
    plan: VehiclePlan
    fallback: bool = False  # the network alone could not do it – other chargers fill the gaps

    def same_as(self, other: ChargingAlternative) -> bool:
        """Practically the same plan: as many stops, within a few złoty and minutes."""
        a, b = self.plan, other.plan
        return (sum(len(x.stops) for x in a.legs) == sum(len(x.stops) for x in b.legs)
                and abs(a.total_cost - b.total_cost) < ALT_SAME_COST and abs(a.total_min - b.total_min) < ALT_SAME_MIN)


# How each alternative weighs money against time (trip currency per minute, in PLN) and extra stops (minutes).
ALT_OBJECTIVES: dict[str, dict[str, float]] = {
    "cheapest": {"time_value_pln_h": 0.6, "stop_hassle_min": 0.0},
    "fastest": {"time_value_pln_h": 600.0},
    "fewest_stops": {"stop_hassle_min": 90.0},
}
MAX_NETWORK_ALTERNATIVES = 3
MIN_NETWORK_CHARGERS = 2
ALT_SAME_COST = 5.0  # trip currency
ALT_SAME_MIN = 5.0


PHEV_MODES_MIN_EUR = 1.5  # below this saving a plug-in hybrid simply drives on electricity from the start

DEST_RADIUS_M = 1000  # chargers within this walk of the destination are tried for charging during the stay
DEST_MAX_AC = 2
DEST_MAX_DC = 1
DEST_MIN_KW = 3.0


@dataclass
class DestOption:
    """A charger near the destination, and every EV's plan if it charges there during the stay."""

    charger: Charger
    walk_m: float
    plans: list[tuple[VehiclePlan, VehiclePlan]]  # (the plan without it, the plan with it)


@dataclass
class StayHotels:
    """Hotels with a charger around a place where the trip spends a night (the destination, a stop)."""

    point: int  # index in Trip.points
    place: Location
    hotels: list[Hotel]


@dataclass
class PlanResult:
    trip: Trip
    routes: dict[str, RouteInfo]
    plans: list[VehiclePlan]
    sources: dict[str, str]
    warnings: list[str]
    generated: datetime
    fuel_prices: dict[str, dict[str, float]] = field(default_factory=dict)  # country -> fuel -> trip ccy/l
    nights: list[NightOption] = field(default_factory=list)  # the trip with a night on the way, if worth it
    stay_hotels: list[StayHotels] = field(default_factory=list)  # hotels with a charger where the trip stays
    dest_charging: list[DestOption] = field(default_factory=list)  # chargers near the destination, compared
    # vehicle name -> price per kWh at home in the trip currency, and the slots used on a dynamic tariff
    home: dict[str, tuple[float, HomeCharge | None]] = field(default_factory=dict)
    wind_times: list[WindTime] = field(default_factory=list)  # a departure with less headwind, per route and leg


    @property
    def cheapest(self) -> VehiclePlan:
        ok = [p for p in self.plans if p.feasible] or self.plans
        return min(ok, key=lambda p: (p.total_cost, p.total_min))

    @property
    def fastest(self) -> VehiclePlan:
        ok = [p for p in self.plans if p.feasible] or self.plans
        return min(ok, key=lambda p: (p.total_min, p.total_cost))


class Planner:
    """Fetches live data and runs the simulation.

    progress: optional callback receiving stage keys ("geocoding", "routing", "countries", "weather",
    "chargers", "simulation") so a UI can show what is happening.
    fuel_snapshot_url: JSON produced by ``joulney fuel-snapshot`` – used where the EU bulletin itself cannot be
    fetched (browsers: the EC site does not allow cross-origin requests).
    eipa_snapshot_url: JSON produced by ``joulney eipa-snapshot`` – registered power and prices of Polish
    chargers (EIPA). Missing or unreachable = OpenStreetMap only.
    station_snapshot_url: folder of ``joulney station-snapshot`` (station prices in Italy); None = national average.
    tankerkoenig_key: the user's own Tankerkönig API key (station prices in Germany); None = national average.
    """

    _now: datetime | None = None  # when planning started (cheapest home-charging hours still ahead)
    electricity_src: list[str] = []  # noqa: RUF012 – replaced per plan

    def __init__(
        self,
        http: BaseHttp,
        community_base_url: str = DEFAULT_BASE_URL,
        valhalla_url: str = VALHALLA,
        progress: Callable[[str], None] | None = None,
        fuel_snapshot_url: str | None = None,
        eipa_snapshot_url: str | None = None,
        station_snapshot_url: str | None = None,
        tankerkoenig_key: str | None = None,
        market_snapshot_url: str | None = None,
    ) -> None:
        self.http = http
        self.eipa_snapshot_url = eipa_snapshot_url
        self.eipa: EipaStations | None = None
        self.progress = progress or (lambda _stage: None)
        self.fuel_snapshot_url = fuel_snapshot_url
        self.geo = Nominatim(http)
        self.router = Valhalla(http, valhalla_url)
        self.weather = OpenMeteo(http)
        self.fx = NBP(http)
        self.fuel = OilBulletin(http)
        self.stations = FuelStationPrices(http, station_snapshot_url, tankerkoenig_key or None)
        self.pse = PSE(http)
        self.market = EnergyCharts(http, market_snapshot_url)
        self.electricity_src: list[str] = []
        self.overpass = Overpass(http)
        self.community = CommunityData(http, community_base_url)
        self.subscription_data: dict | None = None  # loaded in plan(); bundled copy when planning directly
        self.dest_found: list[tuple[Charger, float]] = []  # chargers near the destination (none given), walk m

    # ------------------------------------------------------------------ data
    async def _assign_countries(self, route: Route) -> None:
        if not route.segments:
            return
        try:
            spans = await self.router.countries_by_km(route)
        except FetchError as err:
            _LOGGER.debug("trace_attributes failed, falling back to Nominatim: %s", err)
            spans = []
        if spans:
            for s in route.segments:
                mid = (s.km0 + s.km1) / 2
                s.country = next((cc for km_, cc in reversed(spans) if km_ <= mid), spans[0][1])
            route.countries = list(dict.fromkeys(cc for _, cc in spans))
            return
        samples: list[tuple[float, str | None]] = []
        km = 0.0
        while km <= route.distance_km + 1e-6:
            lat, lon = route.point_at(km)
            samples.append((km, await self.geo.country_at(lat, lon)))
            km += COUNTRY_SAMPLE_KM
        lat, lon = route.point_at(route.distance_km)
        samples.append((route.distance_km, await self.geo.country_at(lat, lon)))
        for s in route.segments:
            mid = (s.km0 + s.km1) / 2
            s.country = min(samples, key=lambda x: abs(x[0] - mid))[1]
        # near borders refine tolled chunks individually (toll prices depend on the country)
        for s in route.segments:
            if not s.toll:
                continue
            mid = (s.km0 + s.km1) / 2
            near = {cc for km_, cc in samples if abs(km_ - mid) <= COUNTRY_SAMPLE_KM}
            if len(near) > 1:
                s.country = await self.geo.country_at(s.lat, s.lon) or s.country
        seen: list[str] = []
        for _, cc in samples:
            if cc and cc not in seen:
                seen.append(cc)
        route.countries = seen

    @staticmethod
    def _samples(route: Route) -> tuple[list[tuple[float, float]], list[float]]:
        samples = resample(route.shape, route.shape_km, 3.0)
        return samples, [i * route.distance_km / max(len(samples) - 1, 1) for i in range(len(samples))]

    async def _corridor_stations(self, routes: list[Route]) -> dict | None:
        """All charging stations near every route in a single Overpass request (None if Overpass is down)."""
        boxes = [b for r in routes for b in self.overpass.corridor_boxes(self._samples(r)[0])]
        try:
            return await self.overpass.stations_in(boxes)
        except FetchError as err:
            _LOGGER.warning("Overpass failed: %s", err)
            return None

    async def _fuel_stations(self, trip: Trip, routes: list[Route], warnings: list[str]) -> list[str]:
        """Prices at each station near the routes, where a country publishes them (Austria, France); each
        route gets the stations close to it. Returns the sources used."""
        stretches: dict[str, list[list[tuple[float, float]]]] = {}
        for r in routes:
            pts = resample(r.shape, r.shape_km, 1.0)
            km = [i * r.distance_km / max(len(pts) - 1, 1) for i in range(len(pts))]
            for cc in set(r.countries) & set(STATION_COUNTRIES):
                run: list[tuple[float, float]] = []
                for p, k in zip(pts, km, strict=False):
                    seg = _segment_at(r, k)
                    if seg is not None and seg.country == cc:
                        run.append(p)
                    elif run:
                        stretches.setdefault(cc, []).append(run)
                        run = []
                if run:
                    stretches.setdefault(cc, []).append(run)
        if not stretches:
            return []
        fuels = {v.fuel for v in trip.vehicles if isinstance(v, ICEProfile)}
        self.progress("fuel_stations")
        res = await self.stations.along(stretches, fuels, datetime.now(trip.depart.tzinfo))
        for cc in res.failed:
            warnings.append(f"fuel_stations_failed:{cc}")
        for cc in res.no_key:
            warnings.append(f"fuel_stations_no_key:{cc}")
        for r in routes:
            samples, sample_km = self._samples(r)
            r.fuel_stations = stations_along(res.stations, samples, sample_km, MAX_OFF_HIGHWAY_KM)
        return res.sources

    async def _eipa(self, routes: list[Route]) -> EipaStations | None:
        """EIPA snapshot, only when a route passes through Poland."""
        if not self.eipa_snapshot_url or not any("PL" in r.countries for r in routes):
            return None
        try:
            return EipaStations.from_snapshot(await self.http.get_json(self.eipa_snapshot_url, ttl=12 * 3600))
        except (FetchError, ValueError, KeyError) as err:
            _LOGGER.info("EIPA snapshot unavailable, using OpenStreetMap only: %s", err)
            return None

    async def _route_chargers(self, ctx: Ctx, route: Route, stations: dict | None) -> tuple[list[Charger], bool]:
        samples, sample_km = self._samples(route)
        osm = self.overpass.along(stations, samples, sample_km) if stations else []
        if self.eipa is not None:
            osm = eipa_merge(osm, self.eipa.along(samples, sample_km))
        out: list[Charger] = []
        for c in osm:
            seg = min(route.segments, key=lambda s: abs((s.km0 + s.km1) / 2 - c.route_km))
            tariff, idle, conf = await self.community.charger_tariff(c.operator, seg.country, "DC", c.power_kw)
            owners = await self.community.owner_tariff(c.operator, seg.country, "DC", c.power_kw)
            if c.price_hint:
                conf = "eipa" if c.osm_id.startswith("eipa:") else "osm"
                tariff.price, tariff.currency, tariff.windows = c.price_hint[0], c.price_hint[1], []
            out.append(
                Charger(
                    name=c.name, kind="DC", power_kw=c.power_kw, tariff=tariff, operator=c.operator,
                    lat=c.lat, lon=c.lon, route_km=c.route_km, detour_km=c.detour_km, idle_fees=idle,
                    source=c.osm_id if c.osm_id.startswith("eipa:") else f"osm:{c.osm_id}",
                    price_confidence=conf,  # type: ignore[arg-type]
                    power_assumed=c.power_assumed,
                    owner_brands=owners[0] if owners else (), owner_tariff=owners[1] if owners else None,
                    stalls=c.capacity,
                )
            )
        if out:
            return out, False
        # No data: assume a generic fast charger every ~60 km on the corridor.
        assumed: list[Charger] = []
        km = ASSUMED_CHARGER_SPACING_KM
        while km < route.distance_km:
            lat, lon = route.point_at(km)
            seg = min(route.segments, key=lambda s: abs((s.km0 + s.km1) / 2 - km))
            tariff, idle, _ = await self.community.charger_tariff(None, seg.country, "DC", 150)
            assumed.append(Charger(f"DC @ km {km:.0f} (assumed)", "DC", 150, tariff, lat=lat, lon=lon,
                                   route_km=km, idle_fees=idle, source="assumed", price_confidence="estimate"))
            km += ASSUMED_CHARGER_SPACING_KM
        return assumed, True

    async def _fill_dynamic_tariffs(self, trip: Trip, tz: ZoneInfo, rates: Rates, warnings: list[str]) -> None:
        """Day-ahead prices for every home tariff that follows the market: Poland from PSE (RCE, what Polish
        dynamic tariffs use), elsewhere the bidding zone's price from Energy-Charts; plus the user's adder
        (grid fees and margin) and VAT."""
        days = sorted({(trip.depart + timedelta(days=d)).date() for d in range(-1, 3)}
                      | {(t + timedelta(days=d)).date() for t in trip.departures[1:] for d in (0, 1)})
        o = trip.origin
        self.electricity_src = []
        for v in trip.vehicles:
            t = getattr(v, "home_tariff", None)
            if not isinstance(t, DynamicTariff) or t.series:
                if isinstance(t, DynamicTariff) and t.provider == "series":
                    self.electricity_src.append(t.label or "price sensor")
                continue
            zone = t.zone or zone_for(o.country_code, o.lat, o.lon)
            if t.provider == "market" and zone == "PL":
                t.provider = "pse"
                if t.currency != "PLN" and "adder" in t.params:
                    t.params["adder"] = rates.convert(t.params["adder"], t.currency, "PLN")
                t.currency = "PLN"
            if t.provider == "pse":
                live = await self.pse.dynamic_tariff(
                    days, adder_pln_kwh=t.params.get("adder", 0.45), vat=t.params.get("vat", 0.23), tz=tz
                )
                t.series, t.fallback = live.series, live.fallback
                self.electricity_src.append("PSE RCE")
                continue
            vat = t.params.get("vat", VAT.get((o.country_code or "").upper(), 0.20))
            adder = t.params.get("adder", rates.convert(DEFAULT_ADDER_EUR, "EUR", t.currency))
            eur = rates.convert(1.0, "EUR", t.currency)
            t.fallback = (0.10 * eur + adder) * (1 + vat)  # a typical European day-ahead average
            if zone is None:
                warnings.append(f"market_zone_unknown:{o.country_code or '?'}")
                continue
            t.zone = zone
            start = min(datetime.now(tz).date(), trip.depart.date()) - timedelta(days=8)
            end = max(datetime.now(tz).date(), trip.depart.date()) + timedelta(days=1)
            try:
                raw, src = await self.market.eur_mwh(zone, start, end)
            except FetchError as err:
                _LOGGER.debug("day-ahead prices for %s failed: %s", zone, err)
                warnings.append(f"market_prices_missing:{zone}")
                continue
            t.series = {k.astimezone(tz): (x / 1000 * eur + adder) * (1 + vat) for k, x in raw.items()}
            t.fallback = sum(t.series.values()) / len(t.series)
            self.electricity_src.append(src)

    async def _fuel_prices(self) -> FuelPrices:
        if self.fuel_snapshot_url:
            return FuelPrices.from_dict(await self.http.get_json(self.fuel_snapshot_url, ttl=6 * 3600))
        return await self.fuel.prices()

    # ------------------------------------------------------------------ main
    async def plan(self, trip: Trip) -> PlanResult:
        tz = ZoneInfo(trip.timezone)
        warnings: list[str] = []
        self.progress("geocoding")
        trip.origin = await self.geo.geocode(trip.origin)
        for stop in trip.stops:
            stop.location = await self.geo.geocode(stop.location)
        trip.destination = await self.geo.geocode(trip.destination)
        pts, deps = trip.points, trip.departures

        routes: dict[str, list[Route]] = {}
        self.progress("routing")
        for variant in dict.fromkeys(trip.routes):
            legs: list[Route] = []
            for i, depart in enumerate(deps):
                try:
                    r = await self.router.route(pts[i], pts[i + 1], variant, depart, trip.max_speed_kmh)
                except FetchError:
                    # the way back of a simple round trip: drive the outbound route mirrored
                    if not (trip.round_trip and len(deps) == 2 and i == 1):
                        raise
                    legs.append(legs[0].reversed())  # carries the outbound countries, mirrored
                    continue
                self.progress("countries")
                await self._assign_countries(r)
                legs.append(r)
            routes[variant] = legs

        first = next(iter(routes.values()))
        approx_end = (deps[-1] if len(deps) > 1 else trip.stay.until or trip.depart + timedelta(hours=12)) + \
            timedelta(seconds=max(r.duration_s for r in first) * 2.5)
        step = max(25.0, sum(r.distance_km for r in first) / (WEATHER_POINTS * 1.5))
        points: list[tuple[float, float]] = []
        for i, r in enumerate(first):  # a leg that only drives back along an earlier one adds no new weather
            if i and any(pts[i] is pts[j + 1] and pts[i + 1] is pts[j] for j in range(i)):
                continue
            points += resample(r.shape, r.shape_km, step)
            points.append((pts[i + 1].lat, pts[i + 1].lon))  # type: ignore[arg-type]
        has_ice = any(isinstance(v, ICEProfile) for v in trip.vehicles)
        self.progress("weather")
        weather, rates, fuel = await asyncio.gather(
            self.weather.grid(points, trip.depart - timedelta(hours=2), approx_end),
            self.fx.rates(),
            self._fuel_prices() if has_ice else _none(),
        )
        station_src = await self._fuel_stations(trip, [r for legs in routes.values() for r in legs], warnings) \
            if has_ice else []
        if "weather_proxy" in weather.notes:
            warnings.append("weather_proxy")
        self._now = datetime.now(tz)
        await self._fill_dynamic_tariffs(trip, tz, rates, warnings)
        ctx = Ctx(trip, weather, rates, fuel, holidays=await self._holidays())

        infos: dict[str, RouteInfo] = {}
        has_ev = any(isinstance(v, EVProfile) for v in trip.vehicles)
        has_phev = any(isinstance(v, PHEVProfile) for v in trip.vehicles)
        plug_in = has_ev or has_phev
        stations = None
        if plug_in:
            self.progress("chargers")
            all_routes = [r for legs in routes.values() for r in legs]
            stations, self.eipa = await asyncio.gather(self._corridor_stations(all_routes), self._eipa(all_routes))
        for variant, legs in routes.items():
            chunks = [[(s.lat, s.lon, s.length_km, s.names, s.country) for s in r.segments if s.toll] for r in legs]
            hw = {s.country for r in legs for s in r.segments if s.highway and s.country}
            tolls = await self.community.tolls(chunks, hw)
            if trip.load is not None and trip.load.towing:
                _towing_tolls(trip, tolls)
            toll_cost = sum(ctx.money(i.amount, i.currency) for i in tolls.items)
            chargers: list[list[Charger]] = [[] for _ in legs]
            assumed = False
            if plug_in:
                for i, r in enumerate(legs):
                    chargers[i], a = await self._route_chargers(ctx, r, stations)
                    assumed = assumed or a
            infos[variant] = RouteInfo(variant, legs, tolls, toll_cost, chargers, assumed, trip.round_trip,
                                       _dc_prices(ctx, legs, chargers))
            if assumed:
                warnings.append(f"chargers_assumed:{variant}")
            warnings.extend(tolls.warnings)

        plans: list[VehiclePlan] = []
        try:
            self.subscription_data = await self.community.load("subscriptions.json")
            # a copy in an older format than this version reads (e.g. before a release reaches GitHub)
            if self.subscription_data.get("schema", 1) < bundled("subscriptions.json").get("schema", 1):
                self.subscription_data = None
        except (OSError, ValueError, AttributeError):
            self.subscription_data = None
        for v in trip.vehicles:
            if isinstance(v, EVProfile) and v.subscriptions:
                warnings.extend(f"subs_unknown:{x}" for x in owned_plans(self._subs(), v.subscriptions)[1])
        self.dest_found = []
        if plug_in and not trip.stay.chargers:
            self.dest_found = await self._dest_candidates(ctx, infos, stations)
        self.progress("simulation")
        for v in trip.vehicles:
            for info in infos.values():
                if isinstance(v, PHEVProfile):
                    plans.append(self._plan_phev(ctx, v, info))
                elif isinstance(v, EVProfile):
                    plans.append(self._plan_ev(ctx, v, info))
                else:
                    plans.append(self._plan_ice(ctx, v, info))

        nights: list[NightOption] = []
        for info in infos.values():
            mine = [p for p in plans if p.variant == info.variant]
            if nights_needed(trip, info, mine):
                self.progress("night")
                opt = await self._night_option(ctx, info, mine)
                if opt is not None:
                    nights.append(opt)

        stay_hotels: list[StayHotels] = []
        dest_charging: list[DestOption] = []
        if plug_in:
            stay_hotels = await self._stay_hotels(ctx, first, plans)
        if has_ev and self.dest_found:
            dest_charging = await self._dest_charging(ctx, infos, plans)

        sources = {
            "geocoding": "OpenStreetMap Nominatim",
            "routing": "Valhalla (FOSSGIS)",
            "elevation": "Valhalla / SRTM",
            "weather": weather.source,
            "fx": f"NBP table A {rates.as_of}",
            "tolls": self.community.origin.get("tolls.json", "bundled"),
        }
        if fuel is not None:
            sources["fuel"] = f"EC Weekly Oil Bulletin {fuel.as_of}"
        if station_src:
            today = f"{datetime.now(tz):%Y-%m-%d}"
            sources["fuel_stations"] = ", ".join(x if re.search(r"\d{4}-\d\d-\d\d", x) else f"{x} {today}"
                                                 for x in station_src)
        if plug_in:
            sources["chargers"] = "OpenStreetMap Overpass" + (
                f" + EIPA (UDT) {(self.eipa.generated or '')[:10]}".rstrip() if self.eipa else "")
            sources["charging_prices"] = self.community.origin.get("charging_tariffs.json", "bundled")
        if self.electricity_src:
            sources["electricity"] = ", ".join(dict.fromkeys(self.electricity_src))
        fuel_prices: dict[str, dict[str, float]] = {}
        if fuel is not None:
            for info in infos.values():
                for cc in info.countries:
                    for v in trip.vehicles:
                        if isinstance(v, ICEProfile):
                            price, exact = ctx.fuel_price(cc, v.fuel)
                            if exact:
                                fuel_prices.setdefault(cc, {})[v.fuel] = price
        if nights or stay_hotels:
            sources["hotels"] = "OpenStreetMap Overpass"
        home: dict[str, tuple[float, HomeCharge | None]] = {}
        for v in trip.vehicles:
            if getattr(v, "home_tariff", None) is not None:
                price, hc = home_price(v, trip.depart, self._now)
                home[v.name] = (ctx.money(price, v.home_tariff.currency), hc)  # type: ignore[attr-defined]
        wind_times = [] if "weather_proxy" in warnings else self._wind_times(ctx, infos, plans, home)
        return PlanResult(trip, infos, plans, sources, list(dict.fromkeys(warnings)), datetime.now(tz), fuel_prices,
                          nights, stay_hotels, dest_charging, home, wind_times)

    def _wind_times(self, ctx: Ctx, infos: dict[str, RouteInfo], plans: list[VehiclePlan],
                    home: dict[str, tuple[float, HomeCharge | None]]) -> list[WindTime]:
        """Per route and leg: a departure hour with less headwind, valued at what each vehicle pays for energy
        on that leg (its stops, else home or the home country's fuel)."""
        out: list[WindTime] = []
        for variant, info in infos.items():
            mine = [p for p in plans if p.variant == variant and p.feasible and not isinstance(p.vehicle, PHEVProfile)]
            for i, route in enumerate(info.legs):
                vehicles = []
                for p in mine:
                    if i >= len(p.legs):
                        continue
                    leg, v = p.legs[i], p.vehicle
                    bought = [s for s in leg.stops if s.amount > 0]
                    if bought:
                        price = sum(s.cost for s in bought) / sum(s.amount for s in bought)
                    elif isinstance(v, EVProfile):
                        price = home.get(v.name, (0.0, None))[0] / v.home_charge_efficiency
                    else:
                        price = ctx.fuel_price(ctx.trip.origin.country_code, v.fuel)[0]  # type: ignore[union-attr]
                    vehicles.append((v, leg.energy_used, price))
                if vehicles:
                    wt = best_departure(ctx, variant, i, route, mine[0].legs[i].depart, vehicles, self._now)
                    if wt is not None:
                        out.append(wt)
        return out

    async def _dest_charging(self, ctx: Ctx, infos: dict[str, RouteInfo], plans: list[VehiclePlan]
                             ) -> list[DestOption]:
        """Every EV planned again as if it charged at a charger found near the destination during the stay (when
        to plug in, what it saves)."""
        self.progress("dest_chargers")
        out: list[DestOption] = []
        for ch, walk in self.dest_found:
            vtrip = replace(ctx.trip, stay=replace(ctx.trip.stay, chargers=[ch]))
            vctx = replace(ctx, trip=vtrip, warnings=[])
            pairs = [(p, self._plan_ev(vctx, p.vehicle, infos[p.variant], extras=False))  # type: ignore[arg-type]
                     for p in plans if isinstance(p.vehicle, EVProfile) and p.variant in infos]
            if pairs:
                out.append(DestOption(ch, walk, pairs))
        return out

    async def _dest_candidates(self, ctx: Ctx, infos: dict[str, RouteInfo], stations: dict | None
                               ) -> list[tuple[Charger, float]]:
        """When no charger at the destination is given: the closest AC posts (and a DC site) within a short walk,
        with their prices, and how far each is to walk."""
        trip = ctx.trip
        k = len(trip.stops)  # the outbound leg that ends at the destination
        info = next(iter(infos.values()))
        if k >= len(info.legs):
            return []
        loc = info.legs[k].destination
        if loc.lat is None or loc.lon is None:
            return []
        if stations is not None:
            near = self.overpass._to_chargers(stations, [(loc.lat, loc.lon)], [0.0], 0, False)
        else:
            try:
                near = await self.overpass.chargers_near(loc.lat, loc.lon, DEST_RADIUS_M)
            except FetchError:
                near = []
        if self.eipa is not None:
            near = eipa_merge(near, self.eipa.along([(loc.lat, loc.lon)], [0.0], DEST_RADIUS_M, min_kw=0))
        near = [c for c in near if c.detour_km * 1000 <= DEST_RADIUS_M and c.power_kw >= DEST_MIN_KW]
        ac = sorted((c for c in near if not c.dc), key=lambda c: (round(c.detour_km * 5), -c.power_kw))
        dc = sorted((c for c in near if c.dc), key=lambda c: (round(c.detour_km * 3), -c.power_kw))
        picked = ac[:DEST_MAX_AC] + dc[:DEST_MAX_DC]
        if not picked:
            return []
        cc = loc.country_code
        out: list[tuple[Charger, float]] = []
        for c in picked:
            kind = "DC" if c.dc else "AC"
            tariff, idle, conf = await self.community.charger_tariff(c.operator, cc, kind, c.power_kw)
            if c.price_hint:
                conf = "eipa" if c.osm_id.startswith("eipa:") else "osm"
                tariff.price, tariff.currency, tariff.windows = c.price_hint[0], c.price_hint[1], []
            ch = Charger(c.name, kind, c.power_kw, tariff, operator=c.operator, lat=c.lat, lon=c.lon,
                         idle_fees=idle, source=c.osm_id if c.osm_id.startswith("eipa:") else f"osm:{c.osm_id}",
                         price_confidence=conf, power_assumed=c.power_assumed,  # type: ignore[arg-type]
                         stalls=c.capacity)
            out.append((ch, c.detour_km * 1000))
        return out

    async def _price_hotels(self, ctx: Ctx, hotels: list[Hotel], checkin: date, checkout: date) -> None:
        """The stay's dates and a rough room price per night (trip currency, rounded to 10) on every hotel."""
        try:
            data = await self.community.load("hotel_prices.json")
        except (OSError, ValueError):
            data = None
        for h in hotels:
            h.checkin, h.checkout = checkin, max(checkout, checkin + timedelta(days=1))
            if data:
                lo, hi = room_price_eur(data, h)
                cur = data.get("currency", "EUR")
                h.price = (round(ctx.money(lo, cur), -1), round(ctx.money(hi, cur), -1))

    async def _stay_hotels(self, ctx: Ctx, legs: list[Route], plans: list[VehiclePlan] | None = None
                           ) -> list[StayHotels]:
        """Hotels with a charger around every place the trip stays overnight on the way out: its stops left on a
        later day and the destination (unless the trip comes back the same day)."""
        trip = ctx.trip
        deps = trip.departures
        places: list[int] = []
        for k in range(1, len(trip.stops) + 2):
            nxt = deps[k] if k < len(deps) else trip.stay.until
            if nxt is None or nxt.date() > deps[k - 1].date():
                places.append(k)

        async def near(k: int) -> StayHotels | None:
            loc = legs[k - 1].destination
            if loc.lat is None or loc.lon is None:
                return None
            try:
                hs = await hotels_near(self.overpass, loc.lat, loc.lon)
            except FetchError as err:
                _LOGGER.info("Hotel search failed: %s", err)
                return None
            hs = hs[:STAY_SHOWN]
            arrivals = [p.legs[k - 1].arrive for p in plans or [] if k - 1 < len(p.legs)]
            arrive = min(arrivals) if arrivals else deps[k - 1]
            nxt = deps[k] if k < len(deps) else trip.stay.until
            where = str(trip.points[k].query or trip.points[k].name or loc.name or "").split(",")[0].strip()
            for h in hs:
                h.country = h.country or loc.country_code
                h.area = where or None
            await self._price_hotels(ctx, hs, (arrive - timedelta(hours=6)).date(),
                                     nxt.date() if nxt else arrive.date() + timedelta(days=1))
            return StayHotels(k, trip.points[k], hs)

        if not places:
            return []
        self.progress("stay_hotels")
        return [s for s in await asyncio.gather(*(near(k) for k in places)) if s is not None]

    async def _night_option(self, ctx: Ctx, info: RouteInfo, plans: list[VehiclePlan]) -> NightOption | None:
        """The same trip with a night halfway through every leg that is too long or ends too late: a hotel with
        a charger from OpenStreetMap, then every vehicle planned again with that night (its charger included)."""
        trip = ctx.trip
        deps = trip.departures
        stops = nights_needed(trip, info, plans)

        async def hotels(i: int, km: float) -> list:
            samples, sample_km = self._samples(info.legs[i])
            window = [(p, k) for p, k in zip(samples, sample_km, strict=False) if abs(k - km) <= NIGHT_WINDOW_KM]
            if not window:
                return []
            try:
                return await hotels_along(self.overpass, [p for p, _ in window], [k for _, k in window])
            except FetchError as err:
                _LOGGER.info("Hotel search failed: %s", err)
                return []

        found = await asyncio.gather(*(hotels(n.leg, n.route_km) for n in stops))
        # a hotel charger matters only to a car that charges overnight; otherwise the cheaper room wins
        need_charger = any(isinstance(p.vehicle, EVProfile | PHEVProfile) for p in plans)
        by_leg: dict[int, list[tuple[NightStop, list[Hotel]]]] = {}
        for n, hs in zip(stops, found, strict=True):
            by_leg.setdefault(n.leg, []).append((n, hs))
        chosen = []
        for i, items in by_leg.items():
            legs = [p.legs[i] for p in plans]
            dist = max(info.legs[i].distance_km, 1.0)
            prev_frac, prev_dep, prev_km = 0.0, None, 0.0
            picked = []
            for n, hs in sorted(items, key=lambda x: x[0].route_km):
                def at(frac: float, pf: float = prev_frac, pd: datetime | None = prev_dep,
                       legs: list[LegResult] = legs) -> datetime:
                    return max((pd or x.depart) + (x.arrive - x.depart) * (frac - pf) for x in legs)

                guess = at(n.route_km / dist)
                hs = [h for h in hs if h.route_km > prev_km + 1.0]
                await self._price_hotels(ctx, hs, (guess - timedelta(hours=6)).date(), hotel_departure(guess).date())
                ranked = rank_hotels(hs, n.route_km, need_charger)
                if ranked:
                    n.hotel = ranked[0]
                    n.route_km = max(prev_km + 1.0, min(info.legs[i].distance_km - 1.0, ranked[0].route_km))
                    n.others = [h for h in ranked[1:] if h.charger or not need_charger][:NIGHT_MAX_OTHERS]
                frac = n.route_km / dist
                at_hotel = at(frac)
                n.depart = hotel_departure(at_hotel)
                prev_frac, prev_dep, prev_km = frac, n.depart, n.route_km
                for x in ([n.hotel] if n.hotel else []) + n.others:
                    x.country = x.country or country_at(info.legs[i], x.route_km)
                await self._price_hotels(ctx, [n.hotel, *n.others] if n.hotel else [],
                                         (at_hotel - timedelta(hours=6)).date(), n.depart.date())
                cs: list[Charger] = []
                h = n.hotel
                if h is not None and h.charger is not None:
                    c = h.charger
                    kind = "DC" if c.dc else "AC"
                    cc = country_at(info.legs[i], n.route_km)
                    tariff, idle, conf = await self.community.charger_tariff(c.operator, cc, kind, c.power_kw)
                    if c.price_hint:
                        tariff.price, tariff.currency, tariff.windows = c.price_hint[0], c.price_hint[1], []
                    cs.append(Charger(c.name, kind, c.power_kw, tariff, operator=c.operator, lat=c.lat, lon=c.lon,
                                      idle_fees=idle, source=f"osm:{c.osm_id}", price_confidence=conf,  # type: ignore[arg-type]
                                      power_assumed=c.power_assumed))
                picked.append((n, cs))
            end = max((prev_dep or x.depart) + (x.arrive - x.depart) * (1 - prev_frac) for x in legs)
            if i + 1 < len(deps) and end > deps[i + 1]:
                continue  # would arrive after the next fixed departure (e.g. the way back)
            chosen += picked
        if not chosen:
            return None
        vtrip, vinfo = with_nights(trip, info, chosen)
        vctx = replace(ctx, trip=vtrip, warnings=[])
        out = NightOption(info.variant, [n for n, _ in chosen])
        for p in plans:
            v = p.vehicle
            if isinstance(v, PHEVProfile):
                night = self._plan_phev(vctx, v, vinfo, extras=False)
            elif isinstance(v, EVProfile):
                night = self._plan_ev(vctx, v, vinfo, extras=False)
            else:
                night = self._plan_ice(vctx, v, vinfo)
            out.plans.append(NightPlan(p, night))
        return out

    # ------------------------------------------------------------------ vehicles
    def _home_price(self, ctx: Ctx, ev: EVProfile) -> float:
        return ctx.money(home_price(ev, ctx.trip.depart, self._now)[0], ev.home_tariff.currency)

    def _plan_ev(self, ctx: Ctx, ev: EVProfile, info: RouteInfo, extras: bool = True) -> VehiclePlan:
        """Every leg with its charging stops and every stay with its charging decision, chosen together: how
        full to arrive at a stop depends on what charging there and on the following legs costs."""
        trip = ctx.trip
        if ev.subscriptions:  # pay with the driver's own plans wherever they are cheaper
            mine, _ = owned_plans(self._subs(), ev.subscriptions)
            info = replace(info, chargers=with_plans(ctx, info.chargers, mine,
                                                     [partial(country_at, r) for r in info.legs], ev.brand))
        pts, deps, n = trip.points, trip.departures, len(info.legs)
        home_price = self._home_price(ctx, ev)
        vot = time_value_per_min(ctx)
        targets = sorted({ev.arrival_soc_pct, *[t for t in (20.0, 30.0, 40.0, 50.0, 60.0) if t > ev.arrival_soc_pct]})

        def home_refill(end_pct: float) -> float:
            return (ev.start_soc_pct - end_pct) / 100 * ev.battery_kwh / ev.home_charge_efficiency * home_price

        memo: dict[tuple[int, int], _Chain] = {}

        def parked_at(i: int) -> float | None:
            """Where the car stood before leg i: at home (garage or not), then wherever it stayed."""
            if i == 0:
                return ev.garage_temp_c if ev.start_in_garage else None
            return trip.stay.garage_temp_c if trip.stay.parking == "garage" else None

        def chain(i: int, soc: float) -> _Chain:
            """Best plan from leaving points[i] with ``soc`` % to the end of the trip."""
            key = (i, round(soc))
            if key in memo:
                return memo[key]
            start = soc if i == 0 else float(round(soc))
            last = i == n - 1
            parked = parked_at(i)
            if last and trip.round_trip:  # the way home: the home charger refills whatever is left
                leg = simulate_ev_leg(ctx, ev, info.legs[i], deps[i], start, info.chargers[i],
                                      arrival_target_pct=ev.min_soc_pct, direction="return", parked_c=parked)
                memo[key] = _Chain(leg.stop_cost + home_refill(leg.end_level_pct), leg.total_min, leg.feasible,
                                   [leg], [None], ev.min_soc_pct)
                return memo[key]
            best: _Chain | None = None
            best_key: tuple[int, float, float] | None = None
            seen: set[tuple] = set()
            stay_cfg = replace(trip.stay, chargers=trip.stay_chargers(i + 1))
            here = pts[i + 1]
            if last:
                def follow(s: float) -> tuple[float, float, bool]:
                    return home_refill(s), 0.0, s >= trip.stay.min_departure_soc_pct
            else:
                def follow(s: float) -> tuple[float, float, bool]:
                    c = chain(i + 1, s)
                    return c.cost, c.minutes, c.feasible
            for target in targets:
                leg = simulate_ev_leg(ctx, ev, info.legs[i], deps[i], start, info.chargers[i], target,
                                      direction="return" if trip.round_trip and i == n - 1 else "outbound",
                                      parked_c=parked)
                sig = tuple((round(x.route_km), round(x.level_out_pct)) for x in leg.stops)
                if sig in seen:
                    continue
                seen.add(sig)
                stay_end = deps[i + 1] if not last else (trip.stay.until or leg.arrive + timedelta(hours=12))
                stay_end = max(stay_end, leg.arrive)
                st = plan_stay(ctx, ev, stay_cfg, here.lat, here.lon,  # type: ignore[arg-type]
                               leg.arrive, stay_end, leg.end_level_pct, follow)
                total = leg.stop_cost + st.best.total_with_followup
                minutes = leg.total_min + st.best.followup_minutes
                feasible = leg.feasible and st.best.feasible
                # money plus the value of the time it takes: 5 PLN is not worth an extra 40-minute stop
                k = (0 if feasible else 1, round(total + minutes * vot, 1), minutes)
                if best_key is None or k < best_key:
                    rest = chain(i + 1, st.best.soc_departure_pct) if not last else None
                    best_key = k
                    best = _Chain(total, minutes, feasible, [leg, *(rest.legs if rest else [])],
                                  [st, *(rest.stays if rest else [])], target)
            assert best is not None
            memo[key] = best
            return best

        plan = chain(0, ev.start_soc_pct)
        legs, stays = [apply_breaks(x, trip.break_every_h, trip.break_min) for x in plan.legs], plan.stays
        end_pct = legs[-1].end_level_pct if trip.round_trip else stays[-1].best.soc_departure_pct  # type: ignore[union-attr]
        warnings = [w for leg in legs for w in leg.warnings]
        if any(deps[i + 1] < legs[i].arrive for i in range(len(legs) - 1)):
            warnings.append("return_before_arrival")
        energy_value = home_price / ev.home_charge_efficiency
        advice = [
            speed_advice(ctx, ev, info.legs[i], deps[i], leg, info.chargers[i],
                         max(ev.min_soc_pct, float(int(leg.end_level_pct))), energy_value)
            for i, leg in enumerate(legs)
        ] if extras else []
        result = VehiclePlan(
            vehicle=ev,
            variant=info.variant,
            legs=legs,
            stays=stays,
            cost_home=home_refill(end_pct),
            cost_en_route=sum(leg.stop_cost for leg in legs),
            cost_destination=sum(st.best.cost for st in stays if st is not None),
            cost_tolls=info.toll_cost,
            arrival_target_pct=plan.target,
            warnings=warnings,
            round_trip=trip.round_trip,
            speed_advice=advice,
        )
        if extras and not ev.charging_networks:  # the driver chose the network – nothing to compare
            result.alternatives = self._alternatives(ctx, ev, info, result)
        if extras:
            result.stress = stress_test(ctx, ev, info.legs, legs, stays)
            result.subscriptions = subscription_advice(
                ctx, ev, info.chargers, [partial(country_at, r) for r in info.legs], result, self._subs(),
                lambda chargers: self._plan_ev(ctx, ev, replace(info, chargers=chargers), extras=False),
                ev.subscriptions)
        return result

    async def _holidays(self) -> Holidays:
        """Public and school holidays: the repository's copy (refreshed between releases), else the bundled one."""
        try:
            data = await self.community.load("holidays.json")
            if data.get("schema") == 1 and data.get("countries"):
                return Holidays(data)
        except (OSError, ValueError, AttributeError):
            pass
        return bundled_holidays()

    def _subs(self) -> dict[str, Any]:
        return self.subscription_data if self.subscription_data is not None else bundled("subscriptions.json")

    def _alternatives(self, ctx: Ctx, ev: EVProfile, info: RouteInfo, main: VehiclePlan) -> list[ChargingAlternative]:
        """The same trip charged differently: on single networks, on any network, and plans tuned for money,
        time or few stops. "Cheapest", "fastest" and "fewest stops" are badges given to whichever row really is
        that, so they never contradict the numbers next to them."""
        rows = [ChargingAlternative(["recommended"], main)]

        def add(key: str, plan: VehiclePlan, fallback: bool = False) -> None:
            alt = ChargingAlternative([key], plan, fallback)
            same = next((a for a in rows if a.same_as(alt) and a.fallback == fallback), None)
            if same is not None:
                same.keys.append(key)
            else:
                rows.append(alt)

        
        counts: dict[str, int] = {}
        for chargers in info.chargers:
            for c in {(c.name, round(c.lat or 0, 3), round(c.lon or 0, 3)): c for c in chargers}.values():
                for n in NETWORK_ALIASES:
                    if c.in_network([n]):
                        counts[n] = counts.get(n, 0) + 1
        nets = [n for n, k in sorted(counts.items(), key=lambda x: -x[1]) if k >= MIN_NETWORK_CHARGERS]
        own = [n for n in nets if n == ev.brand]  # a brand network (Tesla) is always worth showing its owner
        for n in (own + [n for n in nets if n not in own])[:MAX_NETWORK_ALTERNATIVES + len(own)]:
            plan = self._plan_ev(ctx, replace(ev, charging_networks=[n]), info, extras=False)
            stops = [st for leg in plan.legs for st in leg.stops]
            on_net = sum(in_network(st.name, st.operator, [n]) for st in stops)
            if stops and on_net * 2 < len(stops):  # mostly other networks – not really a plan on this one
                continue
            add(f"network:{n}", plan, on_net < len(stops))

        # Plans tuned for money / time / few stops, on any network – kept only if one of them wins a badge.
        extra: list[ChargingAlternative] = []
        for o in ALT_OBJECTIVES.values():
            knobs = replace(ctx, time_value_per_min=ctx.money(o["time_value_pln_h"], "PLN") / 60
                            if "time_value_pln_h" in o else ctx.time_value_per_min,
                            stop_hassle_min=o.get("stop_hassle_min", ctx.stop_hassle_min))
            alt = ChargingAlternative([], self._plan_ev(knobs, ev, info, extras=False))
            if not any(a.same_as(alt) for a in rows + extra):
                extra.append(alt)

        pool = [a for a in rows + extra if a.plan.feasible]
        if pool:
            def stops(a: ChargingAlternative) -> int:
                return sum(len(leg.stops) for leg in a.plan.legs)

            min(pool, key=lambda a: (round(a.plan.total_cost, 2), a.plan.total_min)).keys.append("cheapest")
            min(pool, key=lambda a: (round(a.plan.total_min), a.plan.total_cost)).keys.append("fastest")
            fewest = min(pool, key=lambda a: (stops(a), a.plan.total_cost))
            if stops(fewest) < max(stops(a) for a in pool):
                fewest.keys.append("fewest_stops")
        return rows + [a for a in extra if a.keys]

    def _plan_phev(self, ctx: Ctx, phev: PHEVProfile, info: RouteInfo, charging: list[str] | None = None,
                   extras: bool = True) -> VehiclePlan:
        """A plug-in hybrid: between the places it charges (home, a stay with a charger, a DC stop that pays
        off) the battery goes where it saves the most fuel; the fuel is bought like a combustion car's."""
        trip = ctx.trip
        charging = list(phev.charging if charging is None else charging)
        pts, deps, n = trip.points, trip.departures, len(info.legs)
        bat = phev.battery_kwh
        ev = phev.ev_view()
        vot = time_value_per_min(ctx)
        hassle = STOP_HASSLE_MIN if ctx.stop_hassle_min is None else ctx.stop_hassle_min
        home_e = ctx.money(home_price(phev, trip.depart, self._now)[0], phev.home_tariff.currency)
        home_fuel = phev.home_fuel_price if phev.home_fuel_price is not None else \
            ctx.fuel_price(trip.origin.country_code, phev.fuel)[0]
        built = [phev_segments(ctx, phev, r, deps[i], i) for i, r in enumerate(info.legs)]
        segs = [b[0] for b in built]
        price = fuel_price(ctx, phev, [s for leg in segs for s in leg], home_fuel)
        dest_k = len(trip.stops)
        found = {id(c): (c.name, walk) for c, walk in self.dest_found}

        def stay_pool(i: int) -> list[Charger]:
            if trip.round_trip and i == n - 1:
                return []
            given = trip.stay_chargers(i + 1)
            return given or ([c for c, _ in self.dest_found] if i == dest_k else [])

        def usable(c: Charger, how: list[str]) -> bool:
            return (c.kind == "AC" and "dest_ac" in how) or (c.kind != "AC" and "dest_dc" in how
                                                              and phev.dc_max_kw > 0)

        at_stay = [[c for c in stay_pool(i) if usable(c, charging)] for i in range(n)]
        start_soc = phev.start_soc_pct if "home" in charging else 0.0
        fr: list[list[float]] = [[] for _ in range(n)]
        on: list[list[bool]] = [[] for _ in range(n)]
        dc_at: dict[int, tuple[int, Callable[[datetime], Any]]] = {}
        dc_min: dict[int, float] = {}
        stays: list[StayResult | None] = [None] * n
        stay_args: dict[int, tuple[Any, datetime, float, Callable[[float], tuple[float, float, bool]]]] = {}
        soc_leg = [(0.0, 0.0)] * n
        naive_l = 0.0
        soc, i = start_soc, 0
        while i < n:
            j = i
            while j < n - 1 and not at_stay[j]:
                j += 1
            group = [s for k in range(i, j + 1) for s in segs[k]]
            b = bat * soc / 100
            cut = choose_dc(ctx, phev, group, b, info.chargers, price, vot, hassle) \
                if "route_dc" in charging and phev.dc_max_kw > 0 else None
            def pools(cut: Any, group: list[Any] = group, b: float = b) -> tuple[Any, ...]:
                """Electric shares and modes over the group, split at the DC stop; the stop (segment index,
                level on arrival) or None when the battery would still be too full there."""
                g_fr: list[float] = []
                g_on: list[bool] = []
                left, stop, extra_l = b, None, 0.0
                for a, z in ([(0, len(group))] if cut is None else [(0, cut.pos), (cut.pos, len(group))]):
                    part = group[a:z]
                    if a > 0:
                        if 100 * left / bat >= DC_TARGET_PCT - 5:
                            return None
                        stop = (a, 100 * left / bat)
                        left = bat * DC_TARGET_PCT / 100
                    modes, f, rest = allocate(part, left)
                    nf, n_rest = spend(part, [True] * len(part), left)
                    extra = sum(litres_after(part, nf)) - sum(litres_after(part, f))
                    if extra * price < ctx.money(PHEV_MODES_MIN_EUR, "EUR"):  # not worth switching modes for
                        modes, f, rest = [True] * len(part), nf, n_rest
                    else:
                        extra_l += extra
                    g_fr += f
                    g_on += modes
                    left = rest
                return g_fr, g_on, extra_l, stop

            done = pools(cut) if cut is not None else None
            if done is None:
                cut, done = None, pools(None)
            g_fr, g_on, extra_l, stop = done
            naive_l += extra_l
            dc_pos = None
            if stop is not None and cut is not None:
                s0 = group[stop[0]]
                dc_at[s0.leg] = (s0.j, dc_stop_maker(ctx, phev, cut.charger, stop[1], DC_TARGET_PCT, vot, s0.country))
                dc_min[s0.leg] = cut.minutes
                dc_pos = stop[0]
            run, pos = b, 0
            for k in range(i, j + 1):
                m = len(segs[k])
                fr[k], on[k] = g_fr[pos:pos + m], g_on[pos:pos + m]
                start_k = run
                for q, s in enumerate(segs[k]):
                    if dc_pos is not None and pos + q == dc_pos:
                        run = bat * DC_TARGET_PCT / 100
                    run -= g_fr[pos + q] * s.kwh
                soc_leg[k] = (100 * start_k / bat, 100 * max(0.0, run) / bat)
                pos += m
            soc = soc_leg[j][1]
            if at_stay[j]:
                arrive = built[j][1] + timedelta(minutes=dc_min.get(j, 0.0))
                last = j == n - 1
                stay_end = deps[j + 1] if not last else (trip.stay.until or arrive + timedelta(hours=12))
                nxt: list[Any] = []
                if not last:
                    e = j + 1
                    while e < n - 1 and not at_stay[e]:
                        e += 1
                    nxt = [s for k in range(j + 1, e + 1) for s in segs[k]]
                sv, total_l = Saver(nxt), sum(x.litres for x in nxt)

                def follow(s: float, sv: Saver = sv, total_l: float = total_l, nxt: list[Any] = nxt
                           ) -> tuple[float, float, bool]:
                    kwh = bat * s / 100
                    cost = (total_l - sv.saved(kwh)) * price
                    ends = not nxt or nxt[-1].leg == n - 1
                    if ends and "home" in charging:
                        cost += (bat * start_soc / 100 - max(0.0, kwh - sv.need)) / phev.home_charge_efficiency \
                            * home_e
                    return cost, 0.0, True

                here = pts[j + 1]
                st = plan_stay(ctx, ev, replace(trip.stay, chargers=at_stay[j]), here.lat, here.lon,  # type: ignore[arg-type]
                               arrive, max(stay_end, arrive), soc, follow)
                stays[j] = st
                stay_args[j] = (here, stay_end, soc, follow)
                soc = st.best.soc_departure_pct
            i = j + 1

        litres = [litres_after(segs[k], fr[k]) for k in range(n)]
        refuels = plan_refuels(ctx, phev, info.legs, deps, phev.start_fuel_pct, home_fuel, vot, hassle, litres)
        legs: list[LegResult] = []
        level = phev.start_fuel_pct
        for k, r in enumerate(info.legs):
            direction = "return" if trip.round_trip and k == n - 1 and k > 0 else "outbound"
            leg = simulate_ice_leg(ctx, phev, r, deps[k], level, direction, refuels.fills[k] if refuels else None,
                                   litres[k], {dc_at[k][0]: dc_at[k][1]} if k in dc_at else None, vot)
            used = [f * s.kwh for f, s in zip(fr[k], segs[k], strict=True)]
            empty = None
            if soc_leg[k][1] < 0.5 and any(used):
                lastq = max(q for q, u in enumerate(used) if u > 0)
                empty = segs[k][lastq].km0 + segs[k][lastq].km
            leg.phev = PhevLeg(soc_leg[k][0], soc_leg[k][1], sum(used),
                               sum(f * s.elig * s.km for f, s in zip(fr[k], segs[k], strict=True)), sum(litres[k]),
                               modes_of(segs[k], on[k], fr[k]), empty)
            legs.append(leg)
            level = leg.end_level_pct
        legs = [apply_breaks(x, trip.break_every_h, trip.break_min) for x in legs]
        for j, (here, stay_end, soc_in, follow_j) in stay_args.items():  # again, from the real arrival time
            arrive = legs[j].arrive
            stays[j] = plan_stay(ctx, ev, replace(trip.stay, chargers=at_stay[j]), here.lat, here.lon, arrive,
                                 max(stay_end, arrive), soc_in, follow_j)
        end_soc = stays[-1].best.soc_departure_pct if stays[-1] is not None else soc_leg[-1][1]
        kwh_home = bat * (start_soc - end_soc) / 100 / phev.home_charge_efficiency if "home" in charging else 0.0
        warnings = []
        if any(deps[k + 1] < legs[k].arrive for k in range(n - 1)):
            warnings.append("return_before_arrival")
        result = VehiclePlan(
            vehicle=phev,
            variant=info.variant,
            legs=legs,
            stays=stays,
            cost_home=(phev.start_fuel_pct - level) / 100 * phev.tank_l * home_fuel + kwh_home * home_e,
            cost_en_route=sum(leg.stop_cost for leg in legs),
            cost_destination=sum(st.best.cost for st in stays if st is not None),
            cost_tolls=info.toll_cost,
            warnings=warnings,
            round_trip=trip.round_trip,
            price_saving=refuels.saving if refuels else 0.0,
        )
        result.phev = PhevPlan(
            charging=charging, soc_start_pct=start_soc, soc_end_pct=end_soc,
            battery_kwh=sum(leg.phev.kwh for leg in legs), ev_km=sum(leg.phev.ev_km for leg in legs),
            km=sum(r.distance_km for r in info.legs), litres=sum(sum(x) for x in litres), kwh_home=kwh_home,
            kwh_stays=sum(st.best.kwh_grid for st in stays if st is not None),
            kwh_route=sum(s.amount for leg in legs for s in leg.stops if s.kind == "charge"),
            naive_litres=naive_l, naive_cost=naive_l * price, fuel_price=price,
            dest_found=[found[id(st.best.charger)] for st in stays
                        if st is not None and st.best.charger is not None and id(st.best.charger) in found],
        )
        # charging away from home is chosen on estimates – keep it only if the whole plan really comes out better
        used = {"dest": any(at_stay), "route_dc": bool(dc_at)}  # a stay with a charger splits the battery plan
        if "route_dc" in charging and phev.dc_max_kw > 0 and not dc_at \
                and any(c.kind == "DC" for cs in info.chargers for c in cs):
            result.phev.not_worth.append("route_dc")
        for what, drop in (("route_dc", ("route_dc",)), ("dest", ("dest_ac", "dest_dc"))):
            if not used[what]:
                continue
            alt = self._plan_phev(ctx, phev, info, [c for c in charging if c not in drop], extras=False)
            if alt.total_cost + alt.total_min * vot < result.total_cost + result.total_min * vot - 0.01:
                assert alt.phev is not None
                alt.phev.charging, alt.phev.not_worth = charging, [*result.phev.not_worth, what]
                result = alt
        assert result.phev is not None
        if used["dest"] and result.phev.kwh_stays < 0.05 and "dest" not in result.phev.not_worth:
            result.phev.not_worth.append("dest")
        if extras:
            pool = [c for k in range(n) for c in stay_pool(k)]
            combos: list[list[str]] = [[], ["home"]]
            if any(usable(c, ["dest_ac"]) for c in pool):
                combos += [["home", "dest_ac"], ["dest_ac"]]
            if any(usable(c, ["dest_dc"]) for c in pool):
                combos += [["home", "dest_dc"], ["dest_dc"]]
            if phev.dc_max_kw > 0 and any(c.kind == "DC" for cs in info.chargers for c in cs):
                combos.append(["home", "dest_ac", "route_dc"] if any(usable(c, ["dest_ac"]) for c in pool)
                              else ["home", "route_dc"])
            opts: list[tuple[list[str], VehiclePlan]] = [(charging, result)]
            for combo in combos:
                if set(combo) != set(charging):
                    opts.append((combo, self._plan_phev(ctx, phev, info, combo, extras=False)))
            result.phev.options = opts
        return result

    def _plan_ice(self, ctx: Ctx, ice: ICEProfile, info: RouteInfo) -> VehiclePlan:
        trip = ctx.trip
        deps = trip.departures
        legs: list[LegResult] = []
        level = ice.start_fuel_pct
        if ice.home_fuel_price is not None:
            home_price = ice.home_fuel_price
        else:
            home_price, _ = ctx.fuel_price(trip.origin.country_code, ice.fuel)
        hassle = STOP_HASSLE_MIN if ctx.stop_hassle_min is None else ctx.stop_hassle_min
        vot = time_value_per_min(ctx)
        refuels = plan_refuels(ctx, ice, info.legs, deps, ice.start_fuel_pct, home_price, vot, hassle)
        for i, r in enumerate(info.legs):
            direction = "return" if trip.round_trip and i == len(info.legs) - 1 and i > 0 else "outbound"
            legs.append(simulate_ice_leg(ctx, ice, r, deps[i], level, direction,
                                         refuels.fills[i] if refuels else None, vot_per_min=vot))
            level = legs[-1].end_level_pct
        legs = [apply_breaks(x, trip.break_every_h, trip.break_min) for x in legs]
        cost_home = (ice.start_fuel_pct - level) / 100 * ice.tank_l * home_price
        return VehiclePlan(
            vehicle=ice,
            variant=info.variant,
            legs=legs,
            stays=[None] * len(legs),
            cost_home=cost_home,
            cost_en_route=sum(leg.stop_cost for leg in legs),
            cost_destination=0.0,
            cost_tolls=info.toll_cost,
            round_trip=trip.round_trip,
            price_saving=refuels.saving if refuels else 0.0,
        )


@dataclass
class _Chain:
    cost: float  # money from leaving a point to the end, home refill included
    minutes: float
    feasible: bool
    legs: list[LegResult]
    stays: list[StayResult | None]
    target: float  # arrival target chosen for the first of these legs


def _dc_prices(ctx: Ctx, legs: list[Route], chargers: list[list[Charger]]) -> dict[str, float]:
    """The typical DC price per country over all legs (generic price, no owner or member tariffs)."""
    countries: list[str | None] = []
    prices: list[float] = []
    for r, cs in zip(legs, chargers, strict=False):
        for c in cs:
            if c.kind == "DC" and c.route_km is not None:
                countries.append(country_at(r, c.route_km))
                prices.append(ctx.money(c.tariff.price, c.currency))
    return country_prices(countries, prices)


async def _none() -> None:
    return None


def _segment_at(route: Route, km: float) -> Segment | None:
    for s in route.segments:
        if s.km0 <= km < s.km1:
            return s
    return route.segments[-1] if route.segments and km >= route.segments[-1].km0 else None


# A trailer needs its own vignette here (the car's does not cover it); elsewhere vignettes cover the combination.
TRAILER_VIGNETTE_SAME_PRICE = ("CH",)
TRAILER_VIGNETTE_OWN = ("HU",)


def _towing_tolls(trip: Trip, tolls: TollEstimate) -> None:
    """With a trailer: Switzerland sells the trailer a second vignette at the car's price; Hungary has its own
    trailer category (warned, no price); distance tolls charge a higher class (warned – prices are for cars)."""
    extra = [replace(i, label=f"{i.label} ({'przyczepa' if trip.lang == 'pl' else 'trailer'})")
             for i in tolls.items if i.kind == "vignette" and i.country in TRAILER_VIGNETTE_SAME_PRICE]
    tolls.items.extend(extra)
    own = sorted({i.country for i in tolls.items if i.kind == "vignette" and i.country in TRAILER_VIGNETTE_OWN})
    if own:
        tolls.warnings.append("tow_vignette:" + ",".join(own))
    sections = sorted({i.country for i in tolls.items if i.kind in ("section", "unknown")}
                      | {w.split(":")[1] for w in tolls.warnings if w.startswith("toll_unknown:")})
    if sections:
        tolls.warnings.append("tow_toll_class:" + ",".join(sections))
