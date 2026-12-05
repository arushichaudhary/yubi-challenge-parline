"""Cash-flow schedule generation (backward from maturity, short first stub)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from functools import lru_cache

from .bond import Bond
from .dates import Calendar, add_months
from .daycount import year_fraction
from .numeric import CTX, frac_to_dec


@dataclass(frozen=True)
class Period:
    start: date          # unadjusted accrual start
    end: date            # unadjusted accrual end (scheduled coupon date)
    ref_start: date      # start of the regular reference period (differs from start in a stub)
    pay_date: date       # business-day adjusted payment date
    rate: Decimal        # annual coupon rate in force
    notional: Decimal    # outstanding per 100 of original face at period start
    coupon: Decimal      # coupon amount per 100 original face
    principal: Decimal   # principal repaid at period end per 100 original face


@lru_cache(maxsize=8192)
def build_periods(bond: Bond) -> tuple:
    cal = Calendar(holidays=bond.holidays)
    with localcontext(CTX):
        if bond.frequency == 0:
            ends = [bond.maturity]
            ref0 = bond.issue_date
        else:
            step = 12 // bond.frequency
            ends, k = [], 0
            while True:
                d = add_months(bond.maturity, -k * step, bond.eom)
                if d <= bond.issue_date:
                    break
                ends.append(d)
                k += 1
            ref0 = d
            ends.reverse()
        starts = [bond.issue_date] + ends[:-1]
        refs = [ref0] + ends[:-1]

        amort = dict(bond.amortization)
        unknown = set(amort) - set(ends[:-1])
        if unknown:
            raise ValueError(f"amortization date {min(unknown)} is not a coupon date")

        cal_bdc = bond.bdc
        outstanding = Decimal(100)
        periods = []
        for i, (s, e, r) in enumerate(zip(starts, ends, refs)):
            rate = bond.coupon
            for sd, sr in bond.step_ups:
                if sd <= s:
                    rate = sr
            if bond.frequency == 0:
                coupon = Decimal(0)
            else:
                yf = year_fraction(bond.day_count, s, e, r, e, bond.frequency)
                coupon = outstanding * rate * frac_to_dec(yf)
            if i < len(ends) - 1:
                principal = amort.get(e, Decimal(0)) * 100
            else:
                principal = outstanding * bond.redemption / 100
            periods.append(
                Period(s, e, r, cal.adjust(e, cal_bdc), rate, outstanding, coupon, principal)
            )
            if i < len(ends) - 1:
                outstanding -= principal
        return tuple(periods)
