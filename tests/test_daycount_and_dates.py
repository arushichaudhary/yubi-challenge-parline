from datetime import date
from fractions import Fraction

import pytest

from parline.dates import BusinessDayConvention as B, Calendar, add_months
from parline.daycount import DayCount as D, basis_days, year_fraction


def test_isda_actact_spans_leap_year():
    # Classic ISDA example: 2003-11-01 to 2004-05-01 = 61/365 + 121/366
    yf = year_fraction(D.ACT_ACT_ISDA, date(2003, 11, 1), date(2004, 5, 1))
    assert yf == Fraction(61, 365) + Fraction(121, 366)
    assert float(yf) == pytest.approx(0.497724, abs=1e-6)


def test_isda_whole_years():
    assert year_fraction(D.ACT_ACT_ISDA, date(2020, 1, 1), date(2023, 1, 1)) == 3


def test_30_360_bond_basis_end_of_month_rules():
    assert basis_days(D.THIRTY_360, date(2007, 1, 31), date(2007, 2, 28)) == 28
    assert basis_days(D.THIRTY_360, date(2007, 1, 30), date(2007, 3, 31)) == 60   # d2 31 -> 30 because d1 is 30
    assert basis_days(D.THIRTY_360, date(2007, 1, 15), date(2007, 3, 31)) == 76   # d2 stays 31
    assert basis_days(D.THIRTY_E_360, date(2007, 1, 15), date(2007, 3, 31)) == 75  # European: always 30


def test_simple_actual_conventions():
    s, e = date(2024, 1, 1), date(2024, 7, 1)
    assert year_fraction(D.ACT_360, s, e) == Fraction(182, 360)
    assert year_fraction(D.ACT_365F, s, e) == Fraction(182, 365)


def test_icma_regular_period_is_exactly_one_over_frequency():
    for f in (1, 2, 4, 12):
        yf = year_fraction(D.ACT_ACT_ICMA, date(2025, 3, 31), date(2025, 9, 30), date(2025, 3, 31), date(2025, 9, 30), f)
        assert yf == Fraction(1, f)


def test_icma_requires_reference_period():
    with pytest.raises(ValueError):
        year_fraction(D.ACT_ACT_ICMA, date(2025, 1, 1), date(2025, 6, 1))


def test_reversed_dates_rejected():
    with pytest.raises(ValueError):
        year_fraction(D.ACT_365F, date(2025, 2, 1), date(2025, 1, 1))


def test_add_months_month_end_handling():
    assert add_months(date(2024, 2, 29), 12, eom=True) == date(2025, 2, 28)
    assert add_months(date(2025, 2, 28), 6, eom=True) == date(2025, 8, 31)
    assert add_months(date(2025, 2, 28), 6, eom=False) == date(2025, 8, 28)
    assert add_months(date(2025, 8, 31), -6, eom=False) == date(2025, 2, 28)   # clamps
    assert add_months(date(2025, 1, 31), -2) == date(2024, 11, 30)


def test_business_day_conventions():
    cal = Calendar(holidays=frozenset({date(2026, 12, 31)}))
    sat = date(2026, 5, 30)    # Saturday, month end
    assert cal.adjust(sat, B.UNADJUSTED) == sat
    assert cal.adjust(sat, B.FOLLOWING) == date(2026, 6, 1)
    assert cal.adjust(sat, B.MODIFIED_FOLLOWING) == date(2026, 5, 29)   # would cross the month
    assert cal.adjust(sat, B.PRECEDING) == date(2026, 5, 29)
    assert cal.adjust(date(2026, 12, 31), B.FOLLOWING) == date(2027, 1, 1)   # holiday Thursday, next day is Friday
    assert cal.add_business_days(date(2026, 12, 4), 1) == date(2026, 12, 7)
    assert cal.add_business_days(date(2026, 12, 7), -1) == date(2026, 12, 4)
