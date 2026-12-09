"""Orchestrates data fetching and the simulation for every vehicle × route variant."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .engine.context import Ctx
from .engine.legs import LegResult, simulate_ev_leg, simulate_ice_leg, time_value_per_min
from .engine.stay import StayResult, plan_stay
from .geo import resample
from .http import BaseHttp, FetchError
from .models import Charger, DynamicTariff, EVProfile, ICEProfile, Trip, Vehicle
from .providers.chargers import Overpass
from .providers.community import DEFAULT_BASE_URL, CommunityData, TollEstimate
from .providers.eipa import EipaStations
from .providers.eipa import merge as eipa_merge
from .providers.electricity import PSE
from .providers.fuel import FuelPrices, OilBulletin
from .providers.fx import NBP
from .providers.geocoding import Nominatim
from .providers.routing import VALHALLA, Route, Valhalla
from .providers.weather import OpenMeteo

_LOGGER = logging.getLogger(__name__)

COUNTRY_SAMPLE_KM = 50.0
WEATHER_POINTS = 20
ASSUMED_CHARGER_SPACING_KM = 60.0


@dataclass
class RouteInfo:
    variant: str
    outbound: Route
    back: Route | None
    tolls: TollEstimate
    toll_cost: float
    chargers_out: list[Charger]
    chargers_back: list[Charger]
    chargers_assumed: bool = False


@dataclass
class VehiclePlan:
    vehicle: Vehicle
    variant: str
    outbound: LegResult
    stay: StayResult | None
    return_leg: LegResult | None
    cost_home: float
    cost_en_route: float
    cost_destination: float
    cost_tolls: float
    arrival_target_pct: float | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def total_cost(self) -> float:
        return self.cost_home + self.cost_en_route + self.cost_destination + self.cost_tolls

    @property
    def drive_min(self) -> float:
        return self.outbound.drive_min + (self.return_leg.drive_min if self.return_leg else 0)

    @property
    def stop_min(self) -> float:
        return self.outbound.stop_min + (self.return_leg.stop_min if self.return_leg else 0)

    @property
    def total_min(self) -> float:
        return self.drive_min + self.stop_min

    @property
    def feasible(self) -> bool:
        return self.outbound.feasible and (self.return_leg.feasible if self.return_leg else True)

    @property
    def label(self) -> str:
        return f"{self.vehicle.name} [{self.variant}]"


@dataclass
class PlanResult:
    trip: Trip
    routes: dict[str, RouteInfo]
    plans: list[VehiclePlan]
    sources: dict[str, str]
    warnings: list[str]
    generated: datetime
    fuel_prices: dict[str, dict[str, float]] = field(default_factory=dict)  # country -> fuel -> trip ccy/l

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
    """

    def __init__(
        self,
        http: BaseHttp,
        community_base_url: str = DEFAULT_BASE_URL,
        valhalla_url: str = VALHALLA,
        progress: Callable[[str], None] | None = None,
        fuel_snapshot_url: str | None = None,
        eipa_snapshot_url: str | None = None,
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
        self.pse = PSE(http)
        self.overpass = Overpass(http)
        self.community = CommunityData(http, community_base_url)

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

    async def _fill_dynamic_tariffs(self, trip: Trip, tz: ZoneInfo) -> None:
        days = sorted({(trip.depart + timedelta(days=d)).date() for d in range(-1, 3)})
        if trip.return_depart:
            days = sorted(set(days) | {trip.return_depart.date(), (trip.return_depart + timedelta(days=1)).date()})
        for v in trip.vehicles:
            t = getattr(v, "home_tariff", None)
            if isinstance(t, DynamicTariff) and t.provider == "pse" and not t.series:
                live = await self.pse.dynamic_tariff(
                    days, adder_pln_kwh=t.params.get("adder", 0.45), vat=t.params.get("vat", 0.23), tz=tz
                )
                t.series, t.fallback = live.series, live.fallback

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
        trip.destination = await self.geo.geocode(trip.destination)

        routes: dict[str, tuple[Route, Route | None]] = {}
        self.progress("routing")
        for variant in dict.fromkeys(trip.routes):
            out = await self.router.route(trip.origin, trip.destination, variant, trip.depart, trip.max_speed_kmh)
            back = None
            if trip.return_depart:
                try:
                    back = await self.router.route(
                        trip.destination, trip.origin, variant, trip.return_depart, trip.max_speed_kmh
                    )
                except FetchError:
                    back = None
            self.progress("countries")
            await self._assign_countries(out)
            if trip.return_depart and back is None:
                back = out.reversed()  # carries the outbound countries, mirrored
            elif back is not None:
                await self._assign_countries(back)
            routes[variant] = (out, back)

        first_out = next(iter(routes.values()))[0]
        approx_end = (trip.return_depart or trip.stay.until or trip.depart + timedelta(hours=12)) + timedelta(
            seconds=first_out.duration_s * 2.5
        )
        points = resample(first_out.shape, first_out.shape_km, max(25.0, first_out.distance_km / WEATHER_POINTS))
        points.append((trip.destination.lat, trip.destination.lon))  # type: ignore[arg-type]
        has_ice = any(isinstance(v, ICEProfile) for v in trip.vehicles)
        self.progress("weather")
        weather, rates, fuel = await asyncio.gather(
            self.weather.grid(points, trip.depart - timedelta(hours=2), approx_end),
            self.fx.rates(),
            self._fuel_prices() if has_ice else _none(),
        )
        if "weather_proxy" in weather.notes:
            warnings.append("weather_proxy")
        await self._fill_dynamic_tariffs(trip, tz)
        ctx = Ctx(trip, weather, rates, fuel)

        infos: dict[str, RouteInfo] = {}
        has_ev = any(isinstance(v, EVProfile) for v in trip.vehicles)
        stations = None
        if has_ev:
            self.progress("chargers")
            all_routes = [r for pair in routes.values() for r in pair if r is not None]
            stations, self.eipa = await asyncio.gather(self._corridor_stations(all_routes), self._eipa(all_routes))
        for variant, (out, back) in routes.items():
            chunks = [(s.lat, s.lon, s.length_km, s.names, s.country) for s in out.segments if s.toll]
            hw = {s.country for s in out.segments if s.highway and s.country}
            if back is not None:
                chunks += [(s.lat, s.lon, s.length_km, s.names, s.country) for s in back.segments if s.toll]
                hw |= {s.country for s in back.segments if s.highway and s.country}
            tolls = await self.community.tolls(chunks, hw)
            toll_cost = sum(ctx.money(i.amount, i.currency) for i in tolls.items)
            ch_out: list[Charger] = []
            ch_back: list[Charger] = []
            assumed = False
            if has_ev:
                ch_out, a1 = await self._route_chargers(ctx, out, stations)
                ch_back, a2 = (await self._route_chargers(ctx, back, stations)) if back else ([], False)
                assumed = a1 or a2
            infos[variant] = RouteInfo(variant, out, back, tolls, toll_cost, ch_out, ch_back, assumed)
            if assumed:
                warnings.append(f"chargers_assumed:{variant}")
            warnings.extend(tolls.warnings)

        plans: list[VehiclePlan] = []
        self.progress("simulation")
        for v in trip.vehicles:
            for info in infos.values():
                if isinstance(v, EVProfile):
                    plans.append(self._plan_ev(ctx, v, info))
                else:
                    plans.append(self._plan_ice(ctx, v, info))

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
        if has_ev:
            sources["chargers"] = "OpenStreetMap Overpass" + (
                f" + EIPA (UDT) {(self.eipa.generated or '')[:10]}".rstrip() if self.eipa else "")
            sources["charging_prices"] = self.community.origin.get("charging_tariffs.json", "bundled")
        if any(isinstance(getattr(v, "home_tariff", None), DynamicTariff) for v in trip.vehicles):
            sources["electricity"] = "PSE RCE"
        fuel_prices: dict[str, dict[str, float]] = {}
        if fuel is not None:
            for info in infos.values():
                for cc in info.outbound.countries:
                    for v in trip.vehicles:
                        if isinstance(v, ICEProfile):
                            price, exact = ctx.fuel_price(cc, v.fuel)
                            if exact:
                                fuel_prices.setdefault(cc, {})[v.fuel] = price
        return PlanResult(trip, infos, plans, sources, list(dict.fromkeys(warnings)), datetime.now(tz), fuel_prices)

    # ------------------------------------------------------------------ vehicles
    def _home_price(self, ctx: Ctx, ev: EVProfile) -> float:
        return ctx.money(ev.home_tariff.cheapest_price(), ev.home_tariff.currency)

    def _plan_ev(self, ctx: Ctx, ev: EVProfile, info: RouteInfo) -> VehiclePlan:
        trip = ctx.trip
        home_price = self._home_price(ctx, ev)

        def home_refill(end_pct: float) -> float:
            return (ev.start_soc_pct - end_pct) / 100 * ev.battery_kwh / ev.home_charge_efficiency * home_price

        depart_back = trip.return_depart
        return_legs: dict[int, LegResult] = {}

        def followup(soc: float) -> tuple[float, float, bool]:
            if info.back is None or depart_back is None:
                ok = soc >= trip.stay.min_departure_soc_pct
                return home_refill(soc), 0.0, ok
            leg = simulate_ev_leg(ctx, ev, info.back, depart_back, soc, info.chargers_back,
                                  arrival_target_pct=ev.min_soc_pct, direction="return")
            return_legs[round(soc)] = leg
            return leg.stop_cost + home_refill(leg.end_level_pct), leg.total_min, leg.feasible

        vot = time_value_per_min(ctx)
        best: tuple[LegResult, StayResult, float] | None = None
        best_key: tuple[int, float, float] | None = None
        targets = sorted({ev.arrival_soc_pct, *[t for t in (20.0, 30.0, 40.0, 50.0, 60.0) if t > ev.arrival_soc_pct]})
        seen_out: set[tuple] = set()
        for target in targets:
            out = simulate_ev_leg(ctx, ev, info.outbound, trip.depart, ev.start_soc_pct, info.chargers_out, target)
            sig = tuple((round(s.route_km), round(s.level_out_pct)) for s in out.stops)
            if sig in seen_out:
                continue
            seen_out.add(sig)
            stay_end = depart_back or trip.stay.until or out.arrive + timedelta(hours=12)
            if stay_end < out.arrive:
                stay_end = out.arrive
            st = plan_stay(ctx, ev, trip.stay, trip.destination.lat, trip.destination.lon,  # type: ignore[arg-type]
                           out.arrive, stay_end, out.end_level_pct, followup)
            total = out.stop_cost + st.best.total_with_followup
            minutes = out.total_min + st.best.followup_minutes
            feasible = out.feasible and st.best.feasible
            # money plus the value of the time it takes: 5 PLN is not worth an extra 40-minute stop
            key = (0 if feasible else 1, round(total + minutes * vot, 1), minutes)
            if best_key is None or key < best_key:
                best, best_key = (out, st, target), key
        assert best is not None
        out, st, target = best
        ret = None
        if info.back is not None and depart_back is not None:
            k = round(st.best.soc_departure_pct)
            ret = return_legs.get(k)
            if ret is None:
                followup(float(k))
                ret = return_legs[k]
        end_pct = ret.end_level_pct if ret else st.best.soc_departure_pct
        warnings = list(out.warnings) + (list(ret.warnings) if ret else [])
        if trip.return_depart and trip.return_depart < out.arrive:
            warnings.append("return_before_arrival")
        return VehiclePlan(
            vehicle=ev,
            variant=info.variant,
            outbound=out,
            stay=st,
            return_leg=ret,
            cost_home=home_refill(end_pct),
            cost_en_route=out.stop_cost + (ret.stop_cost if ret else 0.0),
            cost_destination=st.best.cost,
            cost_tolls=info.toll_cost,
            arrival_target_pct=target,
            warnings=warnings,
        )

    def _plan_ice(self, ctx: Ctx, ice: ICEProfile, info: RouteInfo) -> VehiclePlan:
        trip = ctx.trip
        out = simulate_ice_leg(ctx, ice, info.outbound, trip.depart, ice.start_fuel_pct)
        ret = None
        if info.back is not None and trip.return_depart is not None:
            ret = simulate_ice_leg(ctx, ice, info.back, trip.return_depart, out.end_level_pct, "return")
        end_pct = ret.end_level_pct if ret else out.end_level_pct
        if ice.home_fuel_price is not None:
            home_price = ice.home_fuel_price
        else:
            home_price, _ = ctx.fuel_price(trip.origin.country_code, ice.fuel)
        cost_home = (ice.start_fuel_pct - end_pct) / 100 * ice.tank_l * home_price
        return VehiclePlan(
            vehicle=ice,
            variant=info.variant,
            outbound=out,
            stay=None,
            return_leg=ret,
            cost_home=cost_home,
            cost_en_route=out.stop_cost + (ret.stop_cost if ret else 0.0),
            cost_destination=0.0,
            cost_tolls=info.toll_cost,
        )


async def _none() -> None:
    return None
