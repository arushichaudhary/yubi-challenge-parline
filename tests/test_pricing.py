from datetime import date
from decimal import Decimal

import pytest

from conftest import make
from parline.engine import clean_price, compile_bond, dirty_price, risk_measures, yield_from_clean, yield_to_worst
from parline.exact import clean_exact


def annuity_oracle(coupon, y, f, n, red=100.0):
    """Closed-form price on a coupon date, independent of the engine."""
    i = y / f
    return coupon / f * (1 - (1 + i) ** -n) / i + red * (1 + i) ** -n


def test_matches_closed_form_on_coupon_date():
    c = compile_bond(make(), date(2024, 1, 15))
    for y in (0.02, 0.05, 0.06, 0.09, 0.15):
        assert clean_price(c, y) == pytest.approx(annuity_oracle(6, y, 2, 10), abs=1e-10)


def test_par_bond_prices_at_par_exactly():
    c = compile_bond(make(), date(2024, 1, 15))
    assert clean_exact(c, Decimal("0.06")) == Decimal(100)


def test_accrued_interest_30_360():
    c = compile_bond(make(), date(2024, 4, 10))     # 85 days into the period
    assert c.accrued == pytest.approx(3.0 * 85 / 180, abs=1e-12)


def test_dirty_equals_clean_plus_accrued():
    c = compile_bond(make(), date(2025, 5, 20))
    assert dirty_price(c, 0.07) == pytest.approx(clean_price(c, 0.07) + c.accrued, abs=1e-12)


def test_zero_coupon_closed_form_and_duration():
    z = make(frequency=0, coupon=0, day_count="ACT/365F", issue_date="2024-01-01", maturity="2029-01-01")
    c = compile_bond(z, date(2024, 1, 1))
    years = (date(2029, 1, 1) - date(2024, 1, 1)).days / 365
    assert clean_price(c, 0.07) == pytest.approx(100 / 1.07**years, abs=1e-10)
    r = risk_measures(c, 0.07)
    assert r.macaulay_duration == pytest.approx(years, abs=1e-10)


def test_price_decreases_with_yield_and_convexity_positive():
    c = compile_bond(make(), date(2025, 3, 3))
    prices = [clean_price(c, y / 1000) for y in range(-5, 300, 5)]
    assert all(a > b for a, b in zip(prices, prices[1:]))
    assert risk_measures(c, 0.05).convexity > 0


def test_analytic_risk_matches_finite_differences():
    c = compile_bond(make(), date(2025, 3, 3))
    y, h = 0.055, 1e-5
    p = dirty_price(c, y)
    d1 = (dirty_price(c, y + h) - dirty_price(c, y - h)) / (2 * h)
    d2 = (dirty_price(c, y + h) - 2 * p + dirty_price(c, y - h)) / h**2
    r = risk_measures(c, y)
    assert r.modified_duration == pytest.approx(-d1 / p, rel=1e-7)
    assert r.convexity == pytest.approx(d2 / p, rel=1e-5)
    assert r.dv01 == pytest.approx(-d1 * 1e-4, rel=1e-7)


def test_yield_round_trip():
    c = compile_bond(make(), date(2025, 3, 3))
    for y in (-0.01, 0.0, 0.03, 0.08, 0.35):
        assert yield_from_clean(c, clean_price(c, y)) == pytest.approx(y, abs=1e-12)


def test_negative_and_extreme_yields():
    c = compile_bond(make(), date(2025, 3, 3))
    assert yield_from_clean(c, clean_price(c, -0.02)) == pytest.approx(-0.02, abs=1e-12)
    assert yield_from_clean(c, 0.5) > 0.5          # deep-discount price needs a huge yield
    with pytest.raises(ValueError):
        yield_from_clean(c, -5.0)


def test_settlement_on_coupon_date_excludes_that_coupon():
    c = compile_bond(make(), date(2025, 7, 15))
    assert c.accrued == 0.0 and len(c.cf) == 7


def test_settlement_validation():
    b = make()
    with pytest.raises(ValueError):
        compile_bond(b, date(2023, 12, 31))
    with pytest.raises(ValueError):
        compile_bond(b, date(2029, 1, 15))


def test_callable_ytw_is_worst_of_all_exercise_dates():
    b = make(maturity="2032-03-15", issue_date="2025-03-15", coupon=8.75,
             calls=[{"date": "2029-03-15", "price": 102}, {"date": "2030-03-15", "price": 101}])
    res = yield_to_worst(b, date(2026, 12, 7), 106.0)       # premium price: call is the worst case
    assert res["worst"]["kind"] == "call"
    assert res["worst"]["yield"] == min(r["yield"] for r in res["all"])
    discount = yield_to_worst(b, date(2026, 12, 7), 92.0)   # discount price: maturity is the worst case
    assert discount["worst"]["kind"] == "maturity"


def test_amortizing_bond_has_shorter_duration_than_bullet():
    bullet = compile_bond(make(), date(2024, 1, 15))
    amort = compile_bond(make(amortization=[{"date": "2026-01-15", "fraction": 0.3}, {"date": "2027-01-15", "fraction": 0.3}]), date(2024, 1, 15))
    assert risk_measures(amort, 0.06).macaulay_duration < risk_measures(bullet, 0.06).macaulay_duration


def test_icma_stub_accrual_uses_reference_period():
    b = make(issue_date="2026-10-20", maturity="2031-12-15", day_count="ACT/ACT ICMA", coupon=7.25)
    c = compile_bond(b, date(2026, 12, 7))
    # 48 days accrued out of a 183-day reference period (2026-06-15 .. 2026-12-15), 7.25% annual
    assert c.accrued == pytest.approx(100 * 0.0725 * 48 / (183 * 2), abs=1e-12)
