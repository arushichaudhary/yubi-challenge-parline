"""Seeded generators for test, benchmark and demo data."""
from __future__ import annotations

import random
from datetime import date, timedelta
from decimal import Decimal

from .bond import Bond
from .daycount import DayCount
from .dates import BusinessDayConvention, add_months
from .demand import Order


def random_bond(rng: random.Random, settle: date, idx: int = 0) -> Bond:
    freq = rng.choice([1, 2, 2, 4, 12, 0])
    dc_choices = list(DayCount)
    if freq == 0:
        dc_choices.remove(DayCount.ACT_ACT_ICMA)
    dc = rng.choice(dc_choices)
    years = rng.randint(2, 30)
    maturity = settle + timedelta(days=int(years * 365.25) + rng.randint(30, 330))
    issue = settle - timedelta(days=rng.randint(0, 5 * 365))
    if maturity <= issue:
        maturity = issue + timedelta(days=720)
    coupon = Decimal(0) if freq == 0 else Decimal(rng.randint(0, 1400)) / 10000
    step_ups = ()
    if freq and rng.random() < 0.2:
        step_ups = ((add_months(maturity, -24, True), coupon + Decimal("0.01")),)
    return Bond(
        id=f"SYN-{idx:05d}",
        issue_date=issue,
        maturity=maturity,
        coupon=coupon,
        frequency=freq,
        day_count=dc,
        bdc=rng.choice(list(BusinessDayConvention)),
        eom=rng.random() < 0.7,
        step_ups=step_ups,
    )


def random_bonds(n: int, settle: date, seed: int = 7) -> list:
    rng = random.Random(seed)
    return [random_bond(rng, settle, i) for i in range(n)]


def synthetic_book(seed: int, n: int, centre: float, spread: float, size_mean: float = 5e6) -> list:
    """Orders whose limit yields are normally spread around `centre`."""
    rng = random.Random(seed)
    return [
        Order(round(max(rng.gauss(centre, spread), 0.0001), 5), round(rng.uniform(0.2, 1.8) * size_mean, -4))
        for _ in range(n)
    ]
