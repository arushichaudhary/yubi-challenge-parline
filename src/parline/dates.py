"""Calendar arithmetic: month rolling, holidays, business-day conventions."""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum


class BusinessDayConvention(str, Enum):
    UNADJUSTED = "unadjusted"
    FOLLOWING = "following"
    MODIFIED_FOLLOWING = "modified_following"
    PRECEDING = "preceding"


def month_end(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def is_month_end(d: date) -> bool:
    return d.day == month_end(d.year, d.month)


def add_months(d: date, n: int, eom: bool = False) -> date:
    """Add n months. Clamps to month end; with eom, a month-end stays month-end."""
    y, m0 = divmod(d.year * 12 + (d.month - 1) + n, 12)
    m = m0 + 1
    last = month_end(y, m)
    if eom and is_month_end(d):
        return date(y, m, last)
    return date(y, m, min(d.day, last))


@dataclass(frozen=True)
class Calendar:
    holidays: frozenset = frozenset()
    weekend: frozenset = frozenset({5, 6})

    def is_business_day(self, d: date) -> bool:
        return d.weekday() not in self.weekend and d not in self.holidays

    def _roll(self, d: date, step: int) -> date:
        while not self.is_business_day(d):
            d += timedelta(days=step)
        return d

    def adjust(self, d: date, bdc: BusinessDayConvention) -> date:
        if bdc == BusinessDayConvention.UNADJUSTED:
            return d
        if bdc == BusinessDayConvention.FOLLOWING:
            return self._roll(d, 1)
        if bdc == BusinessDayConvention.PRECEDING:
            return self._roll(d, -1)
        fwd = self._roll(d, 1)
        return fwd if fwd.month == d.month else self._roll(d, -1)

    def add_business_days(self, d: date, n: int) -> date:
        step = 1 if n >= 0 else -1
        left = abs(n)
        while left:
            d += timedelta(days=step)
            if self.is_business_day(d):
                left -= 1
        return d
