"""Order-book demand curve, clearing price and price elasticity of demand."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Sequence

from .engine import Compiled, clean_price


@dataclass(frozen=True)
class Order:
    limit_yield: float   # lowest yield (fraction) at which the investor will buy
    size: float          # face amount


def demand_curve(orders: Sequence[Order], c: Compiled) -> list:
    """Demand is cumulative size of orders whose limit yield is at or below the offered yield."""
    if not orders:
        raise ValueError("order book is empty")
    cum, rows = 0.0, []
    by_yield: dict = {}
    for o in orders:
        if o.size <= 0:
            raise ValueError("order sizes must be positive")
        by_yield[o.limit_yield] = by_yield.get(o.limit_yield, 0.0) + o.size
    for y in sorted(by_yield):
        cum += by_yield[y]
        rows.append({"yield": y, "price": clean_price(c, y), "demand": cum})
    return rows


def arc_elasticity(q1: float, p1: float, q2: float, p2: float) -> Optional[float]:
    """Midpoint (arc) price elasticity of demand between two book levels."""
    dq = (q2 - q1) / ((q1 + q2) / 2.0)
    dp = (p2 - p1) / ((p1 + p2) / 2.0)
    return None if dp == 0 else dq / dp


def fit_constant_elasticity(curve: Sequence[dict]) -> Optional[dict]:
    """OLS of ln(demand) on ln(price); the slope is the constant-elasticity estimate."""
    pts = [(math.log(r["price"]), math.log(r["demand"])) for r in curve if r["price"] > 0 and r["demand"] > 0]
    if len(pts) < 3:
        return None
    n = len(pts)
    mx = sum(x for x, _ in pts) / n
    my = sum(y for _, y in pts) / n
    sxx = sum((x - mx) ** 2 for x, _ in pts)
    if sxx == 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in pts)
    syy = sum((y - my) ** 2 for _, y in pts)
    slope = sxy / sxx
    r2 = 1.0 if syy == 0 else (sxy * sxy) / (sxx * syy)
    return {"elasticity": slope, "r2": r2}


def analyse_book(orders: Sequence[Order], c: Compiled, issue_size: float) -> dict:
    curve = demand_curve(orders, c)
    total = curve[-1]["demand"]
    for i, r in enumerate(curve):
        r["elasticity"] = (
            None if i == 0 else arc_elasticity(curve[i - 1]["demand"], curve[i - 1]["price"], r["demand"], r["price"])
        )
    out = {"curve": curve, "total_demand": total, "issue_size": issue_size, "fit": fit_constant_elasticity(curve)}
    k = next((i for i, r in enumerate(curve) if r["demand"] >= issue_size), None)
    if k is None:
        out.update(cleared=False, coverage=total / issue_size)
        return out
    r = curve[k]
    out.update(
        cleared=True,
        clearing_yield=r["yield"],
        clearing_price=r["price"],
        coverage=r["demand"] / issue_size,
        proceeds=issue_size * r["price"] / 100.0,
        marginal_elasticity=r["elasticity"],
        concession_bp=None if k == 0 else (r["yield"] - curve[k - 1]["yield"]) * 1e4,
    )
    return out
