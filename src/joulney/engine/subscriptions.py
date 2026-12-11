"""Charging subscriptions and roaming cards: the ones you have, and whether another would pay off.

Operators and card/app providers sell monthly plans (a fee + a lower price per kWh), at their own network and
sometimes at every network they roam to, with a price per country. Plans the driver already has price the
main plan (wherever they are cheaper than paying ad hoc); for every other plan the trip is planned again as if
you had it and compared with the recommended plan, the fee for the plan's minimum term included – most can be
cancelled after a month, so for a holiday trip that is the whole question.

A plan in data/subscriptions.json::

    {"id": "ionity-power", "name": "IONITY Passport Power", "networks": ["ionity"], "monthly_fee": 11.99,
     "currency": "EUR", "min_months": 1, "prices": {"PL": {"currency": "PLN", "DC": 1.86}, "*": {"DC": 0.39}},
     "roaming": {"DE": {"DC": 0.59}},   # at every other network in these countries (cards/apps)
     "brands": ["volkswagen"], "not_for_brands": ["tesla"], "member_price": "owner"}
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from ..models import Charger, EnergyTariff, EVProfile
from .context import Ctx

_NOON = datetime(2026, 1, 7, 12, 0)  # a weekday midday: the plain price of a charger to compare with

MIN_SHOW_KWH = 5.0  # less charging at the network is not worth a line


@dataclass
class SubscriptionOffer:
    name: str
    network: str
    monthly_fee: float  # trip currency
    stops: int  # at that network in the plan with the subscription
    kwh: float  # drawn there
    cost_without: float  # the recommended plan, total
    cost_with: float  # the plan with the subscription, total, one month's fee included
    minutes_delta: float  # time with the plan minus time of the recommended plan
    breakeven_kwh: float | None  # charging at that network per month from which the fee is covered
    stop_names: list[str]
    plan_id: str = ""
    months: int = 1  # the fee counted: the plan's minimum term
    no_fee: bool = False  # an app or card without a monthly fee – only worth installing

    @property
    def saving(self) -> float:
        return self.cost_without - self.cost_with


def plan_id(spec: dict[str, Any]) -> str:
    return str(spec.get("id") or spec["name"]).lower()


def _prices(spec: dict[str, Any], key: str) -> dict[str, dict[str, Any]]:
    """{country or "*": {"currency": .., "DC": .., "AC": ..}}; the old one-country form is read too."""
    if key == "prices" and "prices" not in spec and "dc_price" in spec:
        return {spec.get("country", "PL"): {"currency": spec.get("currency", "PLN"), "DC": spec["dc_price"]}}
    return spec.get(key) or {}


def applies_to(spec: dict[str, Any], brand: str | None) -> bool:
    b = (brand or "").lower()
    if b and b in spec.get("not_for_brands", []):
        return False
    return not spec.get("brands") or b in spec["brands"]


def priced(c: Charger, spec: dict[str, Any], country: str | None, ctx: Ctx, brand: str | None = None) -> Charger:
    """The charger as paid with this plan – the same object when the plan does not cover it or is not
    cheaper there than what the charger costs now."""
    if c.route_km is None and country is None:
        return c
    networks = _networks(spec)
    own = bool(networks) and c.in_network(networks)
    if spec.get("member_price") == "owner":
        if not own or c.owner_tariff is None:
            return c
        return replace(c, tariff=_label(c.owner_tariff, spec), owner_tariff=None, owner_brands=(),
                       price_confidence="subscription")
    if own:
        table = _prices(spec, "prices")
    else:
        part = next((p for p in spec.get("partners", []) if c.in_network(p["networks"])), None)
        table = part["prices"] if part else _prices(spec, "roaming")
    row = table.get(country or "") or table.get("*")
    if not row:
        return c
    now = c.for_brand(brand or "").tariff
    base = ctx.money(now.price_at(_NOON), now.currency)  # trip currency
    kind = "HPC" if c.kind == "DC" and c.power_kw >= 150 and "HPC" in row else c.kind
    cur = row.get("currency", spec.get("currency", "EUR"))
    if row.get(kind) is not None:
        new, unit = float(row[kind]), cur
    elif row.get("off_pct") is not None:  # a discount on the charger's own price
        new, unit = base * (1 - float(row["off_pct"]) / 100), ctx.trip.currency
    elif row.get("off") is not None:
        new, unit = base - ctx.money(float(row["off"]), cur), ctx.trip.currency
    else:
        return c
    if ctx.money(new, unit) >= base - 1e-6:
        return c
    return replace(c, tariff=EnergyTariff(new, unit, label=spec["name"]), owner_tariff=None, owner_brands=(),
                   price_confidence="subscription", session_fee=0.0)


def monthly_fee(spec: dict[str, Any], home: str | None) -> tuple[float, str]:
    """The fee where the driver buys the plan (their home country), else the plan's default."""
    f = (spec.get("fees") or {}).get((home or "").upper())
    if f:
        return float(f["monthly_fee"]), f.get("currency", spec.get("currency", "EUR"))
    return float(spec.get("monthly_fee", 0.0)), spec.get("currency", "PLN")


def _networks(spec: dict[str, Any]) -> list[str]:
    return list(spec["networks"]) if "networks" in spec else [spec["network"]] if spec.get("network") else []


def _label(t: EnergyTariff, spec: dict[str, Any]) -> EnergyTariff:
    return replace(t, label=spec["name"])


def with_plans(ctx: Ctx, chargers: list[list[Charger]], specs: list[dict[str, Any]],
               countries: list[Callable[[float], str | None]], brand: str | None) -> list[list[Charger]]:
    """Every charger at the cheapest of the given plans (or as it was)."""
    out = []
    for i, cs in enumerate(chargers):
        row = []
        for c in cs:
            country = countries[i](c.route_km) if c.route_km is not None else None
            best = c
            for spec in specs:
                cand = priced(best, spec, country, ctx, brand)
                best = cand
            row.append(best)
        out.append(row)
    return out


def owned_plans(data: dict[str, Any] | None, ids: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
    """The plans the driver has (by id or name), and the ids not found."""
    plans = (data or {}).get("plans", [])
    want = [i.lower() for i in ids]
    found = [p for p in plans if plan_id(p) in want or p["name"].lower() in want]
    known = {plan_id(p) for p in found} | {p["name"].lower() for p in found}
    return found, [i for i in ids if i.lower() not in known]


def subscription_advice(ctx: Ctx, ev: EVProfile, chargers: list[list[Charger]],
                        countries: list[Callable[[float], str | None]], main: Any,
                        data: dict[str, Any] | None, replan: Callable[[list[list[Charger]]], Any],
                        owned: list[str] | None = None) -> list[SubscriptionOffer]:
    """The best plan per provider along the route, best saving first. ``countries[i](km)`` gives the country of
    leg i at a route km; ``replan(chargers)`` plans the trip again with the given chargers per leg; ``chargers``
    already carry the plans the driver has (``owned``), which are not offered again."""
    best: dict[str, SubscriptionOffer] = {}
    have = {o.lower() for o in owned or []}
    for spec in (data or {}).get("plans", []):
        if not applies_to(spec, ev.brand) or plan_id(spec) in have or spec["name"].lower() in have:
            continue
        sub_chargers = with_plans(ctx, chargers, [spec], countries, ev.brand)
        if all(a is b for cs, ss in zip(chargers, sub_chargers, strict=True) for a, b in zip(cs, ss, strict=True)):
            continue
        plan = replan(sub_chargers)
        stops = [s for leg in plan.legs for s in leg.stops if s.kind == "charge" and s.paid_with == spec["name"]]
        kwh = sum(s.amount for s in stops)
        if kwh < MIN_SHOW_KWH or not plan.feasible:
            continue
        months = max(1, int(spec.get("min_months", 1)))
        fee = ctx.money(*monthly_fee(spec, ctx.trip.origin.country_code)) * months
        ad_hoc = {(c.name, round(c.route_km or 0, 1)): c for cs in chargers for c in cs}
        discount = 0.0
        for s in stops:
            c = ad_hoc.get((s.name, round(s.route_km, 1)))
            if c is not None:
                discount += s.amount * (ctx.money(c.for_brand(ev.brand).tariff.price_at(s.arrive), c.currency)
                                        - s.unit_price)
        per_kwh = discount / kwh
        network = ",".join(_networks(spec)) or "*"
        offer = SubscriptionOffer(spec["name"], network, fee / months, len(stops), kwh, main.total_cost,
                                  plan.total_cost + fee, plan.total_min - main.total_min,
                                  fee / months / per_kwh if per_kwh > 0.01 and fee > 0 else None,
                                  [s.name for s in stops], plan_id(spec), months, fee == 0)
        key = spec.get("provider") or network
        if key not in best or offer.saving > best[key].saving:
            best[key] = offer
    return sorted(best.values(), key=lambda o: -o.saving)
