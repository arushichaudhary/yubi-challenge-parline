"""Day-count conventions returning exact rational year fractions."""
from __future__ import annotations

from datetime import date
from enum import Enum
from fractions import Fraction
from typing import Optional


class DayCount(str, Enum):
    THIRTY_360 = "30/360"          # bond basis
    THIRTY_E_360 = "30E/360"       # Eurobond basis
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    ACT_ACT_ISDA = "ACT/ACT ISDA"
    ACT_ACT_ICMA = "ACT/ACT ICMA"


def _days_360(d1: date, d2: date, euro: bool) -> int:
    a, b = min(d1.day, 30), d2.day
    if euro:
        b = min(b, 30)
    elif b == 31 and a == 30:
        b = 30
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (b - a)


def basis_days(dc: DayCount, d1: date, d2: date) -> int:
    """Day count between two dates on the convention's own basis."""
    dc = DayCount(dc)
    if dc == DayCount.THIRTY_360:
        return _days_360(d1, d2, False)
    if dc == DayCount.THIRTY_E_360:
        return _days_360(d1, d2, True)
    return (d2 - d1).days


def _year_days(y: int) -> int:
    return 366 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 365


def year_fraction(
    dc: DayCount,
    start: date,
    end: date,
    ref_start: Optional[date] = None,
    ref_end: Optional[date] = None,
    frequency: Optional[int] = None,
) -> Fraction:
    dc = DayCount(dc)
    if end < start:
        raise ValueError("end date precedes start date")
    if end == start:
        return Fraction(0)
    if dc in (DayCount.THIRTY_360, DayCount.THIRTY_E_360):
        return Fraction(basis_days(dc, start, end), 360)
    if dc == DayCount.ACT_360:
        return Fraction((end - start).days, 360)
    if dc == DayCount.ACT_365F:
        return Fraction((end - start).days, 365)
    if dc == DayCount.ACT_ACT_ISDA:
        y1, y2 = start.year, end.year
        if y1 == y2:
            return Fraction((end - start).days, _year_days(y1))
        head = Fraction((date(y1 + 1, 1, 1) - start).days, _year_days(y1))
        tail = Fraction((end - date(y2, 1, 1)).days, _year_days(y2))
        return head + (y2 - y1 - 1) + tail
    if ref_start is None or ref_end is None or not frequency:
        raise ValueError("ACT/ACT ICMA needs a reference period and frequency")
    return Fraction((end - start).days, (ref_end - ref_start).days * frequency)
