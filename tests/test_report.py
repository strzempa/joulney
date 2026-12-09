

def test_headline_compares_cars_on_the_same_route():
    """Review case: the headline must not pit an EV on the toll-free route against an ICE on the motorway."""
    from types import SimpleNamespace as NS

    from joulney.report import Fmt, route_verdicts, verdict

    def plan(name, variant, cost, minutes):
        return NS(vehicle=NS(name=name), variant=variant, total_cost=cost, total_min=minutes)

    plans = [plan("EV", "no_tolls", 339.35, 769), plan("ICE", "no_tolls", 345.65, 616),
             plan("ICE", "fastest", 386.99, 564), plan("EV", "fastest", 389.88, 710)]
    res = NS(plans=plans, routes=["fastest", "no_tolls"], cheapest=plans[0], fastest=plans[2])
    f = Fmt("en", "PLN")
    head = verdict(res, f)  # type: ignore[arg-type]
    assert "same route" in head and "no tolls" in head and "6.30" in head
    lines = route_verdicts(res, f)  # type: ignore[arg-type]
    assert any("fastest" in x and "2.89" in x for x in lines)
    assert any(x.startswith("Across routes") for x in lines)
