from datetime import date

import numpy as np
import pytest

from conftest import make
from parline.curve import ZeroCurve, dirty_from_curve, z_spread
from parline.demand import Order, analyse_book, arc_elasticity, demand_curve
from parline.engine import clean_price, compile_bond

S = date(2025, 1, 15)


def test_flat_curve_prices_as_continuous_discounting():
    c = compile_bond(make(bdc="unadjusted"), S)
    curve = ZeroCurve(S, [1, 10], [0.05, 0.05])
    want = sum(cf * np.exp(-0.05 * (d - S).days / 365) for cf, d in zip(c.cf, c.pay_dates))
    assert dirty_from_curve(c, curve) == pytest.approx(want, abs=1e-10)


@pytest.mark.parametrize("interp", ["linear", "loglinear"])
def test_z_spread_round_trip(interp):
    c = compile_bond(make(), S)
    curve = ZeroCurve(S, [0.5, 1, 2, 5, 10], [0.04, 0.042, 0.045, 0.05, 0.055], interp)
    target = dirty_from_curve(c, curve, 0.0123) - c.accrued
    assert z_spread(c, curve, target) == pytest.approx(0.0123, abs=1e-10)


def test_zero_spread_when_priced_off_the_curve():
    c = compile_bond(make(), S)
    curve = ZeroCurve(S, [1, 5], [0.03, 0.05])
    assert z_spread(c, curve, dirty_from_curve(c, curve) - c.accrued) == pytest.approx(0.0, abs=1e-10)


def test_curve_validation():
    with pytest.raises(ValueError):
        ZeroCurve(S, [2, 1], [0.01, 0.02])
    with pytest.raises(ValueError):
        ZeroCurve(S, [1, 2], [0.01])


def book():
    return [Order(0.0700, 10e6), Order(0.0705, 10e6), Order(0.0710, 10e6), Order(0.0720, 10e6), Order(0.0735, 10e6)]


def test_demand_rises_as_price_falls():
    c = compile_bond(make(issue_date="2025-01-15", maturity="2035-01-15"), S)
    rows = demand_curve(book(), c)
    assert all(a["demand"] < b["demand"] for a, b in zip(rows, rows[1:]))
    assert all(a["price"] > b["price"] for a, b in zip(rows, rows[1:]))


def test_clearing_is_lowest_yield_that_covers_the_issue():
    c = compile_bond(make(issue_date="2025-01-15", maturity="2035-01-15"), S)
    res = analyse_book(book(), c, 25e6)
    assert res["cleared"] and res["clearing_yield"] == 0.0710
    assert res["coverage"] == pytest.approx(30 / 25)
    assert res["clearing_price"] == pytest.approx(clean_price(c, 0.0710))
    assert res["proceeds"] == pytest.approx(25e6 * res["clearing_price"] / 100)


def test_undersubscribed_book_reports_coverage():
    c = compile_bond(make(issue_date="2025-01-15", maturity="2035-01-15"), S)
    res = analyse_book(book(), c, 80e6)
    assert not res["cleared"] and res["coverage"] == pytest.approx(50 / 80)


def test_elasticities_are_negative_and_arc_formula_is_exact():
    c = compile_bond(make(issue_date="2025-01-15", maturity="2035-01-15"), S)
    res = analyse_book(book(), c, 25e6)
    assert all(r["elasticity"] < 0 for r in res["curve"][1:])
    assert res["fit"]["elasticity"] < 0
    assert arc_elasticity(100, 10, 120, 9) == pytest.approx((20 / 110) / (-1 / 9.5))


def test_bad_orders_rejected():
    c = compile_bond(make(), S)
    with pytest.raises(ValueError):
        demand_curve([], c)
    with pytest.raises(ValueError):
        demand_curve([Order(0.07, -5)], c)
