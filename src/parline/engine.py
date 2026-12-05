"""Float64 pricing engine: compile term sheets once, price/solve many times."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Optional, Sequence

import numpy as np

from .bond import Bond
from .daycount import basis_days, year_fraction
from .numeric import CTX, frac_to_dec
from .schedule import build_periods
from .solver import rtsafe


@dataclass(frozen=True)
class Compiled:
    """Remaining cash flows of one bond for one settlement date (per 100 face)."""

    bond_id: str
    settle: date
    freq: int                      # compounding frequency used for discounting
    cf: np.ndarray
    t: np.ndarray                  # time to each cash flow, in compounding periods
    accrued: float
    pay_dates: tuple
    period_ends: tuple
    coupons: tuple
    principals: tuple
    cf_exact: tuple
    t_exact: tuple
    accrued_exact: Decimal
    coupon_rate: float


def compile_bond(bond: Bond, settle: date, exercise: Optional[tuple] = None) -> Compiled:
    """Build the remaining cash flows. `exercise=(date, price)` truncates at a call."""
    if settle < bond.issue_date:
        raise ValueError("settlement is before the issue date")
    last = exercise[0] if exercise else bond.maturity
    if settle >= last:
        raise ValueError("settlement is on or after the final cash-flow date")
    periods = build_periods(bond)
    if exercise and exercise[0] not in {p.end for p in periods}:
        raise ValueError("call date is not a coupon date")
    rem = [p for p in periods if p.end > settle and p.end <= last]
    first = rem[0]
    with localcontext(CTX):
        cfs, coupons, principals = [], [], []
        for p in rem:
            principal = p.principal
            if exercise and p.end == last:
                principal = p.notional * exercise[1] / 100
            coupons.append(p.coupon)
            principals.append(principal)
            cfs.append(p.coupon + principal)
        if bond.frequency == 0:
            freq = 1
            ts = [year_fraction(bond.day_count, settle, bond.maturity)]
            accrued = Decimal(0)
        else:
            freq = bond.frequency
            w = Fraction(
                basis_days(bond.day_count, settle, first.end),
                basis_days(bond.day_count, first.ref_start, first.end),
            )
            ts = [w + i for i in range(len(rem))]
            yf = year_fraction(bond.day_count, first.start, settle, first.ref_start, first.end, freq)
            accrued = first.notional * first.rate * frac_to_dec(yf)
    return Compiled(
        bond_id=bond.id,
        settle=settle,
        freq=freq,
        cf=np.array([float(c) for c in cfs]),
        t=np.array([float(t) for t in ts]),
        accrued=float(accrued),
        pay_dates=tuple(p.pay_date for p in rem),
        period_ends=tuple(p.end for p in rem),
        coupons=tuple(float(c) for c in coupons),
        principals=tuple(float(c) for c in principals),
        cf_exact=tuple(cfs),
        t_exact=tuple(ts),
        accrued_exact=accrued,
        coupon_rate=float(first.rate),
    )


def dirty_price(c: Compiled, y: float) -> float:
    base = 1.0 + y / c.freq
    with np.errstate(over="ignore"):
        return float(np.dot(c.cf, base ** (-c.t)))


def clean_price(c: Compiled, y: float) -> float:
    return dirty_price(c, y) - c.accrued


def _d1(c: Compiled, y: float) -> float:
    base = 1.0 + y / c.freq
    return float(-np.dot(c.cf * c.t / c.freq, base ** (-c.t - 1.0)))


def _d2(c: Compiled, y: float) -> float:
    base = 1.0 + y / c.freq
    return float(np.dot(c.cf * c.t * (c.t + 1.0) / c.freq**2, base ** (-c.t - 2.0)))


def yield_from_clean(c: Compiled, clean: float) -> float:
    """Annualised yield compounded at the bond's coupon frequency."""
    target = clean + c.accrued
    if target <= 0:
        raise ValueError("price must be positive")
    lo = -0.99 * c.freq
    return rtsafe(
        lambda y: dirty_price(c, y) - target,
        lambda y: _d1(c, y),
        lo,
        1.0,
        max(c.coupon_rate, 0.01),
    )


@dataclass(frozen=True)
class Risk:
    dirty: float
    modified_duration: float
    macaulay_duration: float
    convexity: float
    dv01: float


def risk_measures(c: Compiled, y: float) -> Risk:
    p = dirty_price(c, y)
    mod = -_d1(c, y) / p
    return Risk(
        dirty=p,
        modified_duration=mod,
        macaulay_duration=mod * (1.0 + y / c.freq),
        convexity=_d2(c, y) / p,
        dv01=-_d1(c, y) * 1e-4,
    )


def yield_to_worst(bond: Bond, settle: date, clean: float) -> dict:
    """Yield to maturity and to each future call date; the minimum is the worst."""
    items = [("maturity", bond.maturity, None)]
    for call in bond.calls:
        if call.date > settle:
            items.append(("call", call.date, (call.date, call.price)))
    out = []
    for kind, d, ex in items:
        c = compile_bond(bond, settle, ex)
        out.append({"kind": kind, "date": d, "yield": yield_from_clean(c, clean)})
    worst = min(out, key=lambda r: r["yield"])
    return {"worst": worst, "all": out}


class Batch:
    """Vectorised pricer/solver over many compiled bonds (zero-padded matrices)."""

    def __init__(self, items: Sequence[Compiled]):
        n = len(items)
        width = max(len(c.cf) for c in items)
        self.cf = np.zeros((n, width))
        self.t = np.zeros((n, width))
        for i, c in enumerate(items):
            self.cf[i, : len(c.cf)] = c.cf
            self.t[i, : len(c.t)] = c.t
        self.f = np.array([c.freq for c in items], dtype=float)
        self.accrued = np.array([c.accrued for c in items])
        self.guess = np.array([c.coupon_rate if c.coupon_rate > 0 else 0.05 for c in items])
        self.n = n

    @staticmethod
    def _dirty(cf, t, f, y):
        base = 1.0 + y / f
        with np.errstate(over="ignore"):
            return (cf * base[:, None] ** (-t)).sum(axis=1)

    @staticmethod
    def _slope(cf, t, f, y):
        base = 1.0 + y / f
        with np.errstate(over="ignore"):
            return -(cf * t / f[:, None] * base[:, None] ** (-t - 1.0)).sum(axis=1)

    def dirty(self, y: np.ndarray) -> np.ndarray:
        return self._dirty(self.cf, self.t, self.f, np.asarray(y, dtype=float))

    def clean(self, y: np.ndarray) -> np.ndarray:
        return self.dirty(y) - self.accrued

    def solve_yield(self, clean: np.ndarray, tol: float = 1e-14, max_iter: int = 100):
        """Vectorised safeguarded Newton on the still-active rows. Returns (yields, converged_mask)."""
        target = np.asarray(clean, dtype=float) + self.accrued
        lo = -0.99 * self.f
        hi = np.ones(self.n)
        for _ in range(60):
            above = self.dirty(hi) > target
            if not above.any():
                break
            hi = np.where(above, hi * 2.0, hi)
        y = np.clip(self.guess, lo + 1e-9, hi - 1e-9)
        done = np.zeros(self.n, dtype=bool)
        active = np.arange(self.n)
        for _ in range(max_iter):
            if active.size == 0:
                break
            cf, t, f = self.cf[active], self.t[active], self.f[active]
            ya = y[active]
            fx = self._dirty(cf, t, f, ya) - target[active]
            lo[active] = np.where(fx > 0, ya, lo[active])
            hi[active] = np.where(fx <= 0, ya, hi[active])
            with np.errstate(divide="ignore", invalid="ignore"):
                yn = ya - fx / self._slope(cf, t, f, ya)
            bad = ~np.isfinite(yn) | (yn <= lo[active]) | (yn >= hi[active])
            yn = np.where(bad, 0.5 * (lo[active] + hi[active]), yn)
            ok = np.abs(yn - ya) <= tol * (1.0 + np.abs(ya))
            y[active] = yn
            done[active[ok]] = True
            active = active[~ok]
        return y, done


def make_batches(items: Sequence[Compiled], chunk: int = 10_000):
    """Group by cash-flow count so padding stays small. Returns [(batch, original_indices)]."""
    order = sorted(range(len(items)), key=lambda i: len(items[i].cf))
    out = []
    for i in range(0, len(order), chunk):
        idx = order[i : i + chunk]
        out.append((Batch([items[j] for j in idx]), np.array(idx)))
    return out
