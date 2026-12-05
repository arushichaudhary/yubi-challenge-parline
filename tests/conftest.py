from datetime import date

import pytest

SETTLE = date(2026, 12, 7)


@pytest.fixture
def settle():
    return SETTLE


def make(**kw):
    from parline.bond import Bond

    d = {"id": "T", "issue_date": "2024-01-15", "maturity": "2029-01-15", "coupon": 6, "frequency": 2, "day_count": "30/360"}
    d.update(kw)
    return Bond.from_dict(d)
