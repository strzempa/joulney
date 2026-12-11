"""Domain model: locations, tariffs, idle-fee rules, vehicles, trips."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import datetime, time, timedelta
from typing import Literal, Protocol

DAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
_DAY_ALIASES = {
    "all": set(range(7)),
    "daily": set(range(7)),
    "weekdays": set(range(5)),
    "workdays": set(range(5)),
    "weekend": {5, 6},
}


def parse_days(spec: str | list[str] | None) -> frozenset[int]:
    """Parse "mon-fri", "sat,sun", "weekend", ["mon", "tue"] into weekday numbers (Mon=0)."""
    if spec is None:
        return frozenset(range(7))
    parts = spec if isinstance(spec, list) else re.split(r"[,\s]+", spec.strip().lower())
    days: set[int] = set()
    for part in parts:
        part = part.strip().lower()
        if not part:
            continue
        if part in _DAY_ALIASES:
            days |= _DAY_ALIASES[part]
        elif "-" in part:
            a, b = (DAY_NAMES.index(p[:3]) for p in part.split("-", 1))
            d = a
            while True:
                days.add(d)
                if d == b:
                    break
                d = (d + 1) % 7
        else:
            days.add(DAY_NAMES.index(part[:3]))
    return frozenset(days)


def parse_hhmm(s: str) -> time:
    h, m = s.strip().split(":")
    h_i = int(h)
    return time(0, 0) if h_i == 24 else time(h_i, int(m))


@dataclass(frozen=True)
class TimeWindow:
    """Recurring daily window, e.g. 22:00-06:00 on weekdays. ``days`` are the days on which it *starts*.

    ``start == end`` means the whole day.
    """

    start: time
    end: time
    days: frozenset[int] = frozenset(range(7))

    @classmethod
    def parse(cls, hours: str, days: str | list[str] | None = None) -> TimeWindow:
        a, b = hours.split("-")
        return cls(parse_hhmm(a), parse_hhmm(b), parse_days(days))

    def contains(self, dt: datetime) -> bool:
        t, wd = dt.time(), dt.weekday()
        if self.start == self.end:
            return wd in self.days
        if self.start < self.end:
            return wd in self.days and self.start <= t < self.end
        if t >= self.start:
            return wd in self.days
        if t < self.end:
            return (wd - 1) % 7 in self.days
        return False

    def __str__(self) -> str:
        return f"{self.start:%H:%M}-{self.end:%H:%M}"


class PriceSource(Protocol):
    currency: str

    def price_at(self, dt: datetime) -> float: ...

    def cheapest_price(self) -> float: ...


@dataclass
class EnergyTariff:
    """Price per unit (kWh) with optional time-of-use windows; first matching window wins."""

    price: float
    currency: str = "PLN"
    windows: list[tuple[TimeWindow, float]] = field(default_factory=list)
    label: str = ""

    def price_at(self, dt: datetime) -> float:
        for win, p in self.windows:
            if win.contains(dt):
                return p
        return self.price

    def cheapest_price(self) -> float:
        return min([self.price, *[p for _, p in self.windows]])

    def cheap_window_starts(self) -> list[TimeWindow]:
        cheapest = self.cheapest_price()
        return [w for w, p in self.windows if p <= cheapest + 1e-9]


@dataclass
class DynamicTariff:
    """Tariff driven by a time series (e.g. day-ahead market price + fixed adders)."""

    series: dict[datetime, float]  # 15-minute interval start (aware) -> price per kWh
    currency: str = "PLN"
    interval: timedelta = timedelta(minutes=15)
    fallback: float = 1.0
    label: str = ""
    provider: str | None = None  # "pse" (Poland) or "market" (day-ahead price of a bidding zone), filled in live
    params: dict[str, float] = field(default_factory=dict)  # adder (per kWh, tariff currency), vat (0.23 = 23%)
    zone: str | None = None  # bidding zone for "market", e.g. "DE-LU"; None = from the trip's origin

    def price_at(self, dt: datetime) -> float:
        if not self.series:
            return self.fallback
        key = dt.replace(minute=(dt.minute // 15) * 15, second=0, microsecond=0)
        if key in self.series:
            return self.series[key]
        return self._profile().get((key.hour, key.minute), self.fallback)

    def known(self, dt: datetime) -> bool:
        """Whether the price at ``dt`` is published (not the typical day)."""
        return dt.replace(minute=(dt.minute // 15) * 15, second=0, microsecond=0) in self.series

    def _profile(self) -> dict[tuple[int, int], float]:
        """Outside the published horizon: the average of the same quarter hour over the last week published."""
        if getattr(self, "_prof_for", None) != len(self.series):
            last = max(self.series)
            out: dict[tuple[int, int], list[float]] = {}
            for k, v in self.series.items():
                if last - k < timedelta(days=7):
                    out.setdefault((k.hour, k.minute), []).append(v)
            self._prof = {k: sum(v) / len(v) for k, v in out.items()}
            self._prof_for = len(self.series)
        return self._prof

    def cheapest_price(self) -> float:
        return min(self.series.values()) if self.series else self.fallback


@dataclass
class IdleFeeRule:
    """Blocking / idle fee.

    trigger:
      * ``session_start`` – billing starts ``grace_minutes`` after plugging in, whether or not the car still
        charges (throttling the car's charging power does NOT avoid it).
      * ``charge_complete`` – billing starts ``grace_minutes`` after the battery stops taking energy.
    Minutes falling inside ``free_windows`` are never billed.
    """

    trigger: Literal["session_start", "charge_complete"]
    grace_minutes: float
    price_per_minute: float
    free_windows: list[TimeWindow] = field(default_factory=list)
    cap: float | None = None

    def billed_intervals(
        self, plug_in: datetime, charge_done: datetime, unplug: datetime
    ) -> list[tuple[datetime, datetime]]:
        start = (plug_in if self.trigger == "session_start" else charge_done) + timedelta(
            minutes=self.grace_minutes
        )
        out: list[tuple[datetime, datetime]] = []
        t = start
        cur: datetime | None = None
        step = timedelta(minutes=1)
        while t < unplug:
            free = any(w.contains(t) for w in self.free_windows)
            if not free and cur is None:
                cur = t
            elif free and cur is not None:
                out.append((cur, t))
                cur = None
            t += step
        if cur is not None:
            out.append((cur, unplug))
        return out

    def fee(self, plug_in: datetime, charge_done: datetime, unplug: datetime) -> float:
        minutes = sum((b - a).total_seconds() / 60 for a, b in self.billed_intervals(plug_in, charge_done, unplug))
        fee = minutes * self.price_per_minute
        return min(fee, self.cap) if self.cap is not None else fee


# How a charging network shows up in operator / station names (OSM, EIPA, community data).
def in_network(name: str, operator: str | None, networks: list[str]) -> bool:
    """Whether a charger (by its name and operator) belongs to one of the named networks."""
    who = f"{operator or ''} {name}".lower()
    return any(alias in who for n in networks for alias in NETWORK_ALIASES.get(n.lower(), (n.lower(),)))


NETWORK_ALIASES: dict[str, tuple[str, ...]] = {
    "tesla": ("tesla", "supercharger"),
    "ionity": ("ionity",),
    "greenway": ("greenway", "green way"),
    "orlen": ("orlen",),
    "powerdot": ("powerdot", "power dot"),
    "eleport": ("eleport",),
    "fastned": ("fastned",),
    "allego": ("allego",),
    "enbw": ("enbw",),
    "aral": ("aral pulse", "aral"),
    "electra": ("electra",),
    "atlante": ("atlante",),
    "zunder": ("zunder",),
}


@dataclass
class Charger:
    name: str
    kind: Literal["AC", "DC"]
    power_kw: float
    tariff: EnergyTariff | DynamicTariff
    operator: str | None = None
    lat: float | None = None
    lon: float | None = None
    route_km: float | None = None
    detour_km: float = 0.0
    session_fee: float = 0.0
    idle_fees: list[IdleFeeRule] = field(default_factory=list)
    source: str = "user"  # user | osm | community | estimate
    price_confidence: Literal["user", "osm", "eipa", "community", "estimate"] = "user"
    power_assumed: bool = False  # OSM had no power tag; power_kw is a guess
    # Some networks bill their own brand's cars less (Tesla Superchargers for Tesla owners).
    owner_brands: tuple[str, ...] = ()
    owner_tariff: EnergyTariff | None = None
    stalls: int | None = None  # charging points at the site (OSM capacity / EIPA), None = unknown

    @property
    def currency(self) -> str:
        return self.tariff.currency

    def in_network(self, networks: list[str]) -> bool:
        return in_network(self.name, self.operator, networks)

    def for_brand(self, brand: str) -> Charger:
        """This charger as priced for a car of ``brand`` (owner pricing where the network has one)."""
        if self.owner_tariff is not None and brand and brand.lower() in self.owner_brands:
            conf = "community"  # the owner price comes from data/charging_tariffs.json, not from the listed price
            return replace(self, tariff=self.owner_tariff, owner_tariff=None, owner_brands=(), price_confidence=conf)
        return self

    def idle_fee(self, plug_in: datetime, charge_done: datetime, unplug: datetime) -> float:
        return sum(r.fee(plug_in, charge_done, unplug) for r in self.idle_fees)


@dataclass
class Location:
    query: str | None = None
    lat: float | None = None
    lon: float | None = None
    name: str = ""
    country_code: str | None = None

    @property
    def resolved(self) -> bool:
        return self.lat is not None and self.lon is not None


FuelType = Literal["pb95", "pb98", "diesel", "lpg"]


@dataclass
class EVProfile:
    name: str
    battery_kwh: float
    consumption: dict[float, float]  # km/h -> kWh/100 km at ~20°C, no HVAC, flat road
    charge_curve: list[tuple[float, float]]  # (SoC %, max DC kW)
    ac_max_kw: float = 11.0
    mass_kg: float = 2000.0
    heat_pump: bool = True
    standby_w: float = 30.0
    sentry_w: float = 250.0
    start_soc_pct: float = 100.0
    min_soc_pct: float = 10.0
    arrival_soc_pct: float = 15.0
    dc_max_pct: float = 80.0
    preconditioning: bool = True
    start_in_garage: bool = False  # leaves home from a garage – warmer cabin and pack at the start
    garage_temp_c: float = 8.0
    home_tariff: EnergyTariff | DynamicTariff = field(default_factory=lambda: EnergyTariff(1.0))
    home_charge_efficiency: float = 0.9
    brand: str = ""  # lower-case make, e.g. "tesla" – selects owner pricing on brand networks
    # Charge en route only at these networks (e.g. ["tesla"] = Superchargers only); empty = any network.
    # If they cannot get the car there, the plan falls back to every charger and says so.
    charging_networks: list[str] = field(default_factory=list)
    # Charging subscriptions / cards the driver has (ids or names from data/subscriptions.json): the plan pays
    # with them wherever they are cheaper than paying ad hoc, and they are not offered again.
    subscriptions: list[str] = field(default_factory=list)
    # What the trip carries outside the car (roof box, bikes, trailer): set from Trip.load, not configured per car.
    extra_cda_m2: float = 0.0
    extra_kg: float = 0.0
    kind: Literal["ev"] = "ev"

    def kwh(self, pct: float) -> float:
        return self.battery_kwh * pct / 100

    def pct(self, kwh: float) -> float:
        return 100 * kwh / self.battery_kwh


@dataclass
class ICEProfile:
    name: str
    fuel: FuelType
    tank_l: float
    consumption: dict[float, float]  # km/h -> l/100 km
    mass_kg: float = 1500.0
    start_fuel_pct: float = 100.0
    reserve_pct: float = 12.0
    home_fuel_price: float | None = None  # per litre in trip currency; None = fetched national average
    refuel_minutes: float = 10.0
    extra_cda_m2: float = 0.0  # from Trip.load
    extra_kg: float = 0.0
    kind: Literal["ice"] = "ice"


PHEV_CHARGING = ("home", "dest_ac", "dest_dc", "route_dc")


@dataclass
class PHEVProfile(ICEProfile):
    """A plug-in hybrid: a small battery used first where it saves the most fuel, then a hybrid (charge-sustaining)
    with ``consumption`` as its fuel table. ``charging`` says where it may charge: "home" (full at the start, the
    electricity to refill counted at home), "dest_ac" / "dest_dc" (at a stay: the given or a nearby charger),
    "route_dc" (a DC stop on the way when it pays off; needs ``dc_max_kw``)."""

    battery_kwh: float = 15.0  # usable
    ev_consumption: dict[float, float] = field(default_factory=lambda: {30: 14.0, 50: 15.0, 90: 18.5, 120: 24.0,
                                                                         140: 29.0})
    ev_max_kmh: float = 135.0  # above this the engine runs anyway
    ac_max_kw: float = 3.7
    dc_max_kw: float = 0.0  # 0 = no DC socket
    start_soc_pct: float = 100.0
    heat_pump: bool = False
    home_tariff: EnergyTariff | DynamicTariff = field(default_factory=lambda: EnergyTariff(1.0))
    home_charge_efficiency: float = 0.88
    charging: list[str] = field(default_factory=lambda: ["home", "dest_ac"])
    kind: Literal["phev"] = "phev"  # type: ignore[assignment]

    def ev_view(self) -> EVProfile:
        """The car on electricity, for the EV physics, charging and stay code."""
        dc = self.dc_max_kw or 1.0
        return EVProfile(
            name=self.name, battery_kwh=self.battery_kwh, consumption=self.ev_consumption,
            charge_curve=[(0, dc), (70, dc), (85, dc * 0.6), (100, dc * 0.25)], ac_max_kw=self.ac_max_kw,
            mass_kg=self.mass_kg, heat_pump=self.heat_pump, standby_w=0.0, sentry_w=0.0,
            start_soc_pct=self.start_soc_pct, min_soc_pct=0.0, arrival_soc_pct=0.0, dc_max_pct=100.0,
            preconditioning=False, home_tariff=self.home_tariff, home_charge_efficiency=self.home_charge_efficiency,
            extra_cda_m2=self.extra_cda_m2, extra_kg=self.extra_kg,
        )


Vehicle = EVProfile | ICEProfile  # PHEVProfile is an ICEProfile


@dataclass
class Stay:
    parking: Literal["garage", "outdoor"] = "outdoor"
    garage_temp_c: float = 8.0
    sentry: bool = False
    chargers: list[Charger] = field(default_factory=list)
    awake_from: time = time(7, 0)
    awake_until: time = time(23, 0)
    min_departure_soc_pct: float = 20.0
    until: datetime | None = None  # end of stay for one-way trips

    def is_awake(self, dt: datetime) -> bool:
        return TimeWindow(self.awake_from, self.awake_until).contains(dt)


RouteVariant = Literal["fastest", "no_tolls"]

LoadKind = Literal["roof_box", "roof_bikes", "rear_bikes", "trailer", "caravan"]
# Typical extra air drag (CdA, m²) and mass (kg) of each load. Drag: a roof box ~ +20% of a car's, two bikes on
# the roof more, bikes on a tow-bar carrier ride in the car's wake; a box trailer and a caravan add their own
# frontal area (a caravan about doubles the drag). Mass: carrier and bikes, an empty box (luggage would be in the
# car anyway), a loaded trailer, a typical touring caravan.
LOAD_DEFAULTS: dict[str, tuple[float, float]] = {
    "roof_box": (0.12, 20.0), "roof_bikes": (0.25, 45.0), "rear_bikes": (0.06, 45.0),
    "trailer": (0.45, 500.0), "caravan": (1.1, 1300.0),
}


@dataclass
class Load:
    """Something the trip carries outside the car; every compared car carries the same."""

    kind: LoadKind
    mass_kg: float | None = None  # None = typical for the kind
    cda_m2: float | None = None

    @property
    def towing(self) -> bool:
        return self.kind in ("trailer", "caravan")

    @property
    def kg(self) -> float:
        return LOAD_DEFAULTS[self.kind][1] if self.mass_kg is None else self.mass_kg

    @property
    def cda(self) -> float:
        return LOAD_DEFAULTS[self.kind][0] if self.cda_m2 is None else self.cda_m2


@dataclass
class TripStop:
    """A stop between the origin and the destination: you arrive, stay (e.g. overnight) and leave at ``depart``."""

    location: Location
    depart: datetime
    chargers: list[Charger] = field(default_factory=list)  # AC chargers at the stop (hotel, friends' garage…)


@dataclass
class Trip:
    origin: Location
    destination: Location
    depart: datetime
    vehicles: list[Vehicle]
    return_depart: datetime | None = None
    routes: list[RouteVariant] = field(default_factory=lambda: ["fastest"])
    max_speed_kmh: float = 130.0
    # Chargers below this power are used en route only when they clearly save time or money; 0 = no preference.
    min_charger_kw: float = 100.0
    # What an hour of the driver's time is worth, in trip currency, when trading stop time against price.
    # None = the equivalent of 30 PLN.
    time_value_per_hour: float | None = None
    # Driver breaks: one of break_min every break_every_h hours of driving (a charging or fuel stop counts);
    # 0 = none.
    break_every_h: float = 2.0
    break_min: float = 15.0
    stay: Stay = field(default_factory=Stay)
    # Further stops before the destination: origin → stops… → destination (→ origin with return_depart).
    stops: list[TripStop] = field(default_factory=list)
    # Stops on the way back (round trips): destination → return_stops… → origin. Used for the night-on-the-way
    # variant; not in the configuration yet.
    return_stops: list[TripStop] = field(default_factory=list)
    # Suggest a night on the way when a day's leg (stops and breaks included) takes longer than this many hours
    # or ends after night_if_arrive_after; 0 / None = never.
    night_after_h: float = 9.0
    night_if_arrive_after: time | None = time(22, 0)
    currency: str = "PLN"
    lang: str = "pl"
    timezone: str = "Europe/Warsaw"
    load: Load | None = None

    def __post_init__(self) -> None:
        # every car carries the load (set, not added: dataclasses.replace(trip) runs this again)
        cda, kg = (self.load.cda, self.load.kg) if self.load else (0.0, 0.0)
        self.vehicles = [replace(v, extra_cda_m2=cda, extra_kg=kg) for v in self.vehicles]

    @property
    def round_trip(self) -> bool:
        return self.return_depart is not None

    @property
    def points(self) -> list[Location]:
        """Every place in driving order, the origin again at the end of a round trip."""
        pts = [self.origin, *(s.location for s in self.stops), self.destination]
        back = [s.location for s in self.return_stops]
        return [*pts, *back, self.origin] if self.round_trip else pts

    @property
    def departures(self) -> list[datetime]:
        """Departure of each leg (one per pair of consecutive points)."""
        out = [self.depart, *(s.depart for s in self.stops)]
        if self.return_depart is None:
            return out
        return [*out, self.return_depart, *(s.depart for s in self.return_stops)]

    def stay_chargers(self, point: int) -> list[Charger]:
        """Chargers at the stay after arriving at ``points[point]``."""
        if 1 <= point <= len(self.stops):
            return self.stops[point - 1].chargers
        back = point - len(self.stops) - 2
        if self.round_trip and 0 <= back < len(self.return_stops):
            return self.return_stops[back].chargers
        return self.stay.chargers
