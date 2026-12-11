"""Pricing a charger with a plan: own network per country, partners, discounts, the fee at home."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from joulney.config import trip_from_dict
from joulney.engine.context import Ctx
from joulney.engine.subscriptions import applies_to, monthly_fee, owned_plans, priced
from joulney.models import Charger, EnergyTariff
from joulney.providers.community import bundled
from joulney.providers.fx import Rates

from .offline import flat_weather


def _ctx(currency="EUR"):
    trip = trip_from_dict({"currency": currency, "trip": {"origin": "A", "destination": "B",
                                                          "depart": "2026-12-12T08:00"},
                           "vehicles": [{"preset": "vw-id4-77"}]})
    trip.origin.country_code = "PL"
    return Ctx(trip, flat_weather(0, datetime(2026, 12, 12, 8, tzinfo=ZoneInfo("Europe/Warsaw"))),
               Rates({"PLN": 1.0, "EUR": 4.25, "CHF": 4.6}))


def _c(name, price, cur="EUR", kw=300):
    return Charger(name, "DC", kw, EnergyTariff(price, cur), operator=name.split()[0], route_km=10)


def test_own_network_partner_and_discounts():
    ctx = _ctx()
    plans = {p["id"]: p for p in bundled("subscriptions.json")["plans"]}
    ion = _c("IONITY Lipsk", 0.72)
    assert priced(ion, plans["ionity-power"], "DE", ctx).tariff.price == 0.41
    assert priced(ion, plans["ionity-power"], "DE", ctx).tariff.label == "IONITY Power"
    assert priced(_c("Other X", 0.50), plans["ionity-power"], "DE", ctx).tariff.price == 0.50  # not its network
    # a partner price (VW's plan at IONITY), a percentage off (Polestar), an amount off (Hyundai)
    assert priced(ion, plans["we-charge-plus"], "AT", ctx).tariff.price == 0.41
    assert abs(priced(ion, plans["polestar-pro"], "DE", ctx).tariff.price - 0.72 * 0.7) < 1e-9
    assert abs(priced(ion, plans["hyundai-ionity-pro"], "DE", ctx).tariff.price - 0.37) < 1e-9
    # never dearer than paying ad hoc, and the same object when nothing changes
    cheap = _c("IONITY Promo", 0.30)
    assert priced(cheap, plans["ionity-power"], "DE", ctx) is cheap
    # a country the plan has no price for
    assert priced(ion, plans["fastned-gold"], "DE", ctx) is ion


def test_fee_brand_and_owned_ids():
    plans = {p["id"]: p for p in bundled("subscriptions.json")["plans"]}
    assert monthly_fee(plans["ionity-power"], "PL") == (51.50, "PLN")
    assert monthly_fee(plans["ionity-power"], "DE") == (11.99, "EUR")
    assert applies_to(plans["we-charge-plus"], "volkswagen") and not applies_to(plans["we-charge-plus"], "kia")
    assert not applies_to(plans["tesla-membership"], "tesla")
    mine, unknown = owned_plans(bundled("subscriptions.json"), ["ionity-power", "Fastned Gold", "nope"])
    assert [p["id"] for p in mine] == ["ionity-power", "fastned-gold"] and unknown == ["nope"]
