import asyncio
from datetime import datetime

from joulney.engine.tou import stop_note
from joulney.providers.community import CommunityData


def _budimex():
    tariff, _idle, conf = asyncio.run(CommunityData(None).charger_tariff("Budimex Mobility", "PL", "DC", 50))
    assert conf == "published" and tariff.price == 2.35
    return tariff


def same(x: float, _cur: str) -> float:
    return x * 4.25 if _cur == "EUR" else x


def test_night_tariff_from_community_data():
    t = _budimex()
    assert t.price_at(datetime(2026, 12, 10, 23, 0)) == 2.08  # Thursday night
    assert t.price_at(datetime(2026, 12, 11, 6, 30)) == 2.08  # Friday morning
    assert t.price_at(datetime(2026, 12, 11, 7, 0)) == 2.35
    assert t.price_at(datetime(2026, 12, 12, 5, 0)) == 2.35  # Saturday: not a working day
    assert t.price_at(datetime(2026, 12, 13, 23, 0)) == 2.35  # Sunday evening
    assert t.price_at(datetime(2026, 12, 14, 5, 0)) == 2.08  # Monday morning


def test_cheaper_hours_at_a_stop():
    t = _budimex()
    kwh = 40.0
    # Thursday 21:30: cheaper from 22:00 – 10.80 zł for half an hour, not worth it at 0.5 zł/min
    n = stop_note(t, datetime(2026, 12, 10, 21, 30), kwh, kwh * 2.35, same, 0.5)
    assert n is not None and n.kind == "wait" and n.at == datetime(2026, 12, 10, 22, 0)
    assert n.wait_min == 30 and round(n.saving, 2) == 10.8 and n.window == "22:00-07:00" and n.days == "mon-fri"
    assert not n.worth
    assert stop_note(t, datetime(2026, 12, 10, 21, 30), kwh, kwh * 2.35, same, 0.2).worth
    # Friday 23:00: already cheaper, until midnight (Saturday is not a working day)
    n = stop_note(t, datetime(2026, 12, 11, 23, 0), kwh, kwh * 2.08, same, 0.5)
    assert n is not None and n.kind == "cheap_now" and n.window == "22:00-00:00" and round(n.saving, 2) == 10.8
    # Saturday night: one price
    assert stop_note(t, datetime(2026, 12, 12, 23, 0), kwh, kwh * 2.35, same, 0.5) is None
    # too little to mention
    assert stop_note(t, datetime(2026, 12, 10, 21, 30), 5.0, 5 * 2.35, same, 0.5) is None


def test_tariff_lines():
    from types import SimpleNamespace

    from joulney.report import Fmt, _tou_lines

    t = _budimex()
    wait = stop_note(t, datetime(2026, 12, 10, 21, 30), 40.0, 40 * 2.35, same, 0.5)
    line = _tou_lines(SimpleNamespace(tariff_note=wait), Fmt("pl", "PLN"))[0]
    assert line == ("   ↳ od czw 22:00 tańsze godziny 22:00–07:00 (pn–pt): 2,08 zł/kWh zamiast 2,35 zł – podłączenie"
                    " wtedy (+30 min) oszczędzi ~10,80 zł – warto, jeśli i tak robisz dłuższą przerwę.")
    cheap = stop_note(t, datetime(2026, 12, 11, 23, 0), 40.0, 40 * 2.08, same, 0.5)
    assert "tańsze godziny 22:00–00:00 (pn–pt): 2,08 zł/kWh zamiast 2,35 zł" in _tou_lines(
        SimpleNamespace(tariff_note=cheap), Fmt("pl", "PLN"))[0]
