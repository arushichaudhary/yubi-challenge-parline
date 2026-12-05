from datetime import date
from decimal import Decimal

import pytest

from conftest import make
from parline.dates import is_month_end
from parline.schedule import build_periods


def test_regular_schedule_dates_and_coupons():
    ps = build_periods(make())
    assert len(ps) == 10
    assert ps[0].start == date(2024, 1, 15) and ps[-1].end == date(2029, 1, 15)
    assert all(p.coupon == Decimal(3) for p in ps)
    assert ps[-1].principal == Decimal(100)
    assert all(a.end == b.start for a, b in zip(ps, ps[1:]))


def test_short_first_stub():
    b = make(issue_date="2024-03-01", maturity="2027-01-15")
    ps = build_periods(b)
    assert ps[0].start == date(2024, 3, 1) and ps[0].end == date(2024, 7, 15)
    assert ps[0].ref_start == date(2024, 1, 15)
    assert ps[0].coupon < ps[1].coupon


def test_eom_rule_keeps_month_ends():
    b = make(issue_date="2025-02-28", maturity="2030-02-28", eom=True)
    ends = [p.end for p in build_periods(b)]
    assert all(is_month_end(e) for e in ends)
    assert date(2028, 2, 29) in ends and date(2029, 8, 31) in ends
    off = [p.end for p in build_periods(make(issue_date="2025-02-28", maturity="2030-02-28", eom=False))]
    assert date(2025, 8, 28) in off and date(2025, 8, 31) not in off
    assert ends[0] == date(2025, 8, 31)


def test_step_up_applies_from_its_date():
    b = make(step_ups=[{"date": "2026-01-15", "rate": 8}])
    ps = build_periods(b)
    assert ps[3].rate == Decimal("0.06") and ps[4].rate == Decimal("0.08")
    assert ps[4].coupon == Decimal(4)


def test_amortization_reduces_notional_and_conserves_principal():
    b = make(amortization=[{"date": "2027-01-15", "fraction": 0.25}, {"date": "2028-01-15", "fraction": 0.25}])
    ps = build_periods(b)
    assert sum(p.principal for p in ps) == Decimal(100)
    assert ps[-1].notional == Decimal(50)
    assert [p for p in ps if p.end == date(2028, 1, 15)][0].principal == Decimal(25)


def test_amortization_off_schedule_rejected():
    with pytest.raises(ValueError):
        build_periods(make(amortization=[{"date": "2027-02-20", "fraction": 0.1}]))


def test_payment_dates_follow_business_day_rule():
    b = make(maturity="2029-01-15", bdc="following", holidays=["2027-07-15"])
    pay = {p.end: p.pay_date for p in build_periods(b)}
    assert pay[date(2027, 7, 15)] == date(2027, 7, 16)        # holiday, roll forward
    assert pay[date(2025, 7, 15)] == date(2025, 7, 15)        # Tuesday


@pytest.mark.parametrize(
    "bad",
    [
        {"frequency": 3},
        {"maturity": "2023-01-01"},
        {"coupon": -1},
        {"frequency": 0, "coupon": 5},
        {"calls": [{"date": "2035-01-01", "price": 100}]},
        {"amortization": [{"date": "2027-01-15", "fraction": 1.0}]},
    ],
)
def test_invalid_term_sheets_rejected(bad):
    with pytest.raises(ValueError):
        make(**bad)
