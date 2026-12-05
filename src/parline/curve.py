"""Zero curve, curve-based pricing and Z-spread."""
from __future__ import annotations

from datetime import date
from typing import Sequence

import numpy as np

from .engine import Compiled
from .solver import rtsafe


class ZeroCurve:
    """Continuously compounded zero rates by tenor in years (ACT/365F from `valuation`)."""

    def __init__(self, valuation: date, tenors: Sequence[float], zeros: Sequence[float], interpolation: str = "linear"):
        t = np.asarray(tenors, dtype=float)
        z = np.asarray(zeros, dtype=float)
        if t.ndim != 1 or len(t) == 0 or len(t) != len(z):
            raise ValueError("tenors and zeros must be equal-length, non-empty lists")
        if np.any(t <= 0) or np.any(np.diff(t) <= 0):
            raise ValueError("tenors must be positive and strictly increasing")
        if interpolation not in ("linear", "loglinear"):
            raise ValueError("interpolation must be 'linear' or 'loglinear'")
        self.valuation, self.t, self.z, self.interpolation = valuation, t, z, interpolation

    def df(self, t) -> np.ndarray:
        t = np.asarray(t, dtype=float)
        if self.interpolation == "linear":
            return np.exp(-np.interp(t, self.t, self.z) * t)
        inside = np.interp(t, self.t, -self.z * self.t)
        out = np.where(t < self.t[0], -self.z[0] * t, np.where(t > self.t[-1], -self.z[-1] * t, inside))
        return np.exp(out)

    def _years(self, d: date) -> float:
        return (d - self.valuation).days / 365.0


def _times(c: Compiled, curve: ZeroCurve):
    ts = curve._years(c.settle)
    tp = np.array([max(curve._years(d), ts) for d in c.pay_dates])
    return ts, tp


def dirty_from_curve(c: Compiled, curve: ZeroCurve, spread: float = 0.0) -> float:
    ts, tp = _times(c, curve)
    ratio = curve.df(tp) / curve.df(ts)
    return float(np.dot(c.cf, ratio * np.exp(-spread * (tp - ts))))


def z_spread(c: Compiled, curve: ZeroCurve, clean: float) -> float:
    """Constant continuously-compounded spread over the curve that reprices the bond."""
    target = clean + c.accrued
    ts, tp = _times(c, curve)
    ratio = curve.df(tp) / curve.df(ts)
    dt = tp - ts

    def f(s: float) -> float:
        return float(np.dot(c.cf, ratio * np.exp(-s * dt))) - target

    def df(s: float) -> float:
        return float(-np.dot(c.cf * dt, ratio * np.exp(-s * dt)))

    return rtsafe(f, df, -0.5, 1.0, 0.0)
