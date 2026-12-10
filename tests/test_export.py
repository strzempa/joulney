import asyncio
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from joulney.config import trip_from_dict
from joulney.export import LegExport, Waypoint, exports, google_links, hop_links, plan_legs, slug
from joulney.models import Location
from joulney.report import render_text, to_dict

from .offline import fake_plan


def _res():
    trip = trip_from_dict({"lang": "pl", "trip": {"origin": "A", "destination": "B", "depart": "2026-12-12T08:00",
                                                  "return_depart": "2026-12-13T10:00"},
                           "vehicles": [{"preset": "vw-id4-77"}, {"preset": "generic-diesel"}]})
    return asyncio.run(fake_plan(None, trip))


def test_plan_legs_and_links():
    res = _res()
    ev = res.plans[0]
    legs = plan_legs(res, ev)
    assert len(legs) == 2 and not legs[0].back and legs[1].back
    pts = legs[0].points
    assert pts[0].kind == "start" and pts[-1].kind == "end" and any(p.kind == "charge" for p in pts)
    links = google_links(legs[0])
    assert len(links) == 1 and links[0].startswith("https://www.google.com/maps/dir/?api=1&origin=")
    assert "waypoints=52.000000,17.000000" in links[0] and "travelmode=driving" in links[0]
    hops = hop_links(legs[0], "waze")
    assert len(hops) == len(legs[0].nav) - 1 and hops[0][1].startswith("https://waze.com/ul?ll=")
    assert hop_links(legs[0], "apple")[0][1].startswith("https://maps.apple.com/?saddr=")
    assert slug(ev) == "volkswagen-id-4-pro-77-kwh-fastest" and slug(ev, True).endswith("-night")
    # the JSON report carries the links, the text report the Google ones
    assert to_dict(res)["plans"][0]["navigation"][0]["google"] == links
    assert links[0] in render_text(res)


def test_google_links_split_long_legs():
    t0 = datetime(2026, 12, 12, 8, tzinfo=ZoneInfo("Europe/Warsaw"))
    pts = [Waypoint("start", "A", 52.0, 17.0)] + [Waypoint("charge", f"C{i}", 52.0, 17.0 + i / 10)
                                                  for i in range(1, 13)] + [Waypoint("end", "B", 52.0, 18.5)]
    leg = LegExport(0, Location(lat=52.0, lon=17.0, name="A"), Location(lat=52.0, lon=18.5, name="B"), t0,
                    t0 + timedelta(hours=9), pts)
    links = google_links(leg)
    assert len(links) == 2  # 12 stops: 9 waypoints, then the rest from the 10th stop
    assert links[0].count("|") == 8 and "destination=52.000000,18.000000" in links[0]
    assert "origin=52.000000,18.000000" in links[1] and "destination=52.000000,18.500000" in links[1]


def test_gpx_calendar_and_text():
    res = _res()
    ex = exports(res, res.plans[0], plan_url="https://example.org/#trip=x")
    root = ET.fromstring(ex["gpx"])
    ns = {"g": "http://www.topografix.com/GPX/1/1"}
    assert len(root.findall("g:rte", ns)) == 2 and root.findall("g:wpt", ns) and root.findall(".//g:trkpt", ns)
    cal = ex["ics"]
    assert cal.startswith("BEGIN:VCALENDAR\r\n") and cal.endswith("END:VCALENDAR\r\n")
    assert cal.count("BEGIN:VEVENT") >= 3 and all(len(x.encode()) <= 75 for x in cal.split("\r\n"))
    assert "DTSTART:20261212T070000Z" in cal  # 08:00 in Warsaw
    text = ex["text"]
    assert "08:00 wyjazd: A" in text and "ładowanie:" in text and "Powrót · B → A" in text
    assert "Nawigacja: https://www.google.com/maps/dir/" in text and text.rstrip().endswith("#trip=x")
