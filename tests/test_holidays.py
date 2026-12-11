"""Peak times from other countries' public and school holidays (OpenHolidays snapshot)."""

from datetime import date
from datetime import datetime as dt

from joulney.engine.queues import Calendar, Holidays, bundled_holidays, peak
from joulney.providers.holidays import country_entry


def test_peaks_follow_the_country_of_the_charger():
    # Ascension Day 2026 (Thu 14 May) and its bridge Friday are a long weekend in Germany, not in Poland
    assert peak(dt(2026, 5, 13, 16), "DE", "PL") == (2, "before_long", "DE")
    assert peak(dt(2026, 5, 13, 16), "PL") is None
    # the first weekend of the French summer holidays; the last one ends on a Monday
    assert peak(dt(2026, 7, 4, 10), "FR", "PL") == (2, "summer_start", "FR")
    assert peak(dt(2026, 8, 30, 15), "FR", "PL") == (2, "summer_end", "FR")
    # Polish peaks count one level lower abroad, Friday afternoons at home not at all
    assert peak(dt(2026, 6, 3, 16), "CZ", "PL") == (1, "before_long", "PL")
    assert peak(dt(2026, 12, 9, 15), "CZ", "PL") is None


def test_years_without_data_fall_back_to_fixed_rules():
    cal = bundled_holidays().calendar("PL")
    assert 2026 in cal.school_years and 2030 not in cal.school_years
    assert cal.holiday(date(2030, 11, 11)) and cal.school_share(date(2030, 7, 15)) == 1.0
    assert Calendar("XX").holiday(date(2030, 12, 25)) and not Calendar("XX").holiday(date(2030, 11, 11))


def test_snapshot_shares_leave_out_overseas_regions():
    subs = [{"code": "FR-IF", "category": [{"text": "region"}]}, {"code": "FR-PC", "category": [{"text": "region"}]},
            {"code": "FR-RU", "category": [{"text": "overseas departmental collectivity"}]},
            {"code": "FR-ZA", "category": [{"text": "zone"}]}]
    pub = [{"startDate": "2026-07-14", "endDate": "2026-07-14", "nationwide": True}]
    sch = [{"startDate": "2026-07-04", "endDate": "2026-08-31", "subdivisions": [{"code": "FR-IF"}, {"code": "FR-RU"}]},
           {"startDate": "2026-07-11", "endDate": "2026-08-31", "subdivisions": [{"code": "FR-PC"}]}]
    e = country_entry(subs, pub, sch, range(2026, 2027))
    assert e["regions"] == 2 and e["public"] == [["2026-07-14", 1.0]]
    assert e["school"] == [["2026-07-04", "2026-07-10", 0.5], ["2026-07-11", "2026-08-31", 1.0]]
    assert e["school_years"] == [2026]
    cal = Holidays({"countries": {"FR": e}}).calendar("fr")
    assert cal.school_share(date(2026, 7, 5)) == 0.5 and cal.public[date(2026, 7, 14)] == 1.0
    assert e["public_years"] == []  # one holiday a year is too few to trust: fixed rules instead
