"""Would a charging subscription pay off for this trip? Advice only – the plan itself uses ad hoc prices.

Operators sell monthly plans (a fee + a lower price per kWh). Without one their chargers are often the
expensive choice, so the planner avoids them. For each plan the trip is planned again as if you had it (that
network's chargers at the plan's price) and compared with the recommended plan, one month's fee included –
most plans can be cancelled after a month, so for a holiday trip that is the whole question.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from ..models import Charger, EnergyTariff, EVProfile, in_network
from .context import Ctx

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

    @property
    def saving(self) -> float:
        return self.cost_without - self.cost_with


def subscription_advice(ctx: Ctx, ev: EVProfile, chargers: list[list[Charger]],
                        countries: list[Callable[[float], str | None]], main: Any,
                        data: dict[str, Any] | None, replan: Callable[[list[list[Charger]]], Any]
                        ) -> list[SubscriptionOffer]:
    """The best plan per network along the route, best saving first. ``countries[i](km)`` gives the country of
    leg i at a route km; ``replan(chargers)`` plans the trip again with the given chargers per leg."""
    best: dict[str, SubscriptionOffer] = {}
    for spec in (data or {}).get("plans", []):
        if ev.brand and ev.brand in spec.get("not_for_brands", []):
            continue
        network, cur, country = spec["network"], spec.get("currency", "PLN"), spec.get("country", "PL")
        owner = spec.get("member_price") == "owner"
        price = None if owner else EnergyTariff(float(spec["dc_price"]), cur)
        sub_chargers = [[_with_plan(c, network, owner, price, country, countries[i]) for c in cs]
                        for i, cs in enumerate(chargers)]
        if all(a is b for cs, ss in zip(chargers, sub_chargers, strict=True) for a, b in zip(cs, ss, strict=True)):
            continue
        plan = replan(sub_chargers)
        stops = [s for leg in plan.legs for s in leg.stops
                 if s.kind == "charge" and in_network(s.name, s.operator, [network])]
        kwh = sum(s.amount for s in stops)
        if kwh < MIN_SHOW_KWH or not plan.feasible:
            continue
        fee = ctx.money(float(spec["monthly_fee"]), cur)
        ad_hoc = {(c.name, round(c.route_km or 0, 1)): c for cs in chargers for c in cs}
        discount = 0.0
        for s in stops:
            c = ad_hoc.get((s.name, round(s.route_km, 1)))
            if c is not None:
                discount += s.amount * (ctx.money(c.for_brand(ev.brand).tariff.price_at(s.arrive), c.currency)
                                        - s.unit_price)
        per_kwh = discount / kwh
        offer = SubscriptionOffer(spec["name"], network, fee, len(stops), kwh, main.total_cost,
                                  plan.total_cost + fee, plan.total_min - main.total_min,
                                  fee / per_kwh if per_kwh > 0.01 else None, [s.name for s in stops])
        if network not in best or offer.saving > best[network].saving:
            best[network] = offer
    return sorted(best.values(), key=lambda o: -o.saving)


def _with_plan(c: Charger, network: str, owner: bool, price: EnergyTariff | None, country: str,
               at: Callable[[float], str | None]) -> Charger:
    """The charger as priced with the subscription (the same object when the plan does not apply to it)."""
    if c.kind != "DC" or not c.in_network([network]):
        return c
    if owner:
        if c.owner_tariff is None:
            return c
        return replace(c, tariff=c.owner_tariff, owner_tariff=None, owner_brands=(), price_confidence="community")
    if price is None or c.route_km is None or at(c.route_km) != country:
        return c
    return replace(c, tariff=price, owner_tariff=None, owner_brands=(), price_confidence="community")
