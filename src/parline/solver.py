"""Safeguarded Newton-bisection root finder for monotone decreasing functions."""
from __future__ import annotations

import math
from typing import Callable


class SolverError(RuntimeError):
    pass


def rtsafe(
    f: Callable[[float], float],
    df: Callable[[float], float],
    lo: float,
    hi: float,
    x0: float,
    xtol: float = 1e-14,
    max_iter: int = 200,
) -> float:
    """Root of a decreasing f on [lo, hi]. Newton steps, bisection when Newton leaves the bracket."""
    for _ in range(80):
        if f(hi) < 0:
            break
        hi = hi * 2 if hi > 0 else 1.0
    else:
        raise SolverError("could not bracket the root from above")
    if f(lo) < 0:
        raise SolverError("target price exceeds the price at the lower yield bound")
    x = min(max(x0, lo), hi)
    for _ in range(max_iter):
        fx = f(x)
        if fx == 0.0:
            return x
        if fx > 0:
            lo = x
        else:
            hi = x
        d = df(x)
        xn = x - fx / d if d != 0.0 else math.nan
        if not (lo < xn < hi):
            xn = 0.5 * (lo + hi)
        if abs(xn - x) <= xtol * (1.0 + abs(x)):
            return xn
        x = xn
    raise SolverError("root finder did not converge")
