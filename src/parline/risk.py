"""Shock ladder and price-yield curve."""
from __future__ import annotations

from typing import Sequence

from .engine import Compiled, dirty_price, risk_measures


def ladder(c: Compiled, y: float, shifts_bp: Sequence[float]) -> list:
    r = risk_measures(c, y)
    p0 = r.dirty
    rows = []
    for bp in shifts_bp:
        dy = bp / 1e4
        full = dirty_price(c, y + dy)
        dur = p0 * (1.0 - r.modified_duration * dy)
        dur_cx = p0 * (1.0 - r.modified_duration * dy + 0.5 * r.convexity * dy * dy)
        rows.append(
            {
                "shift_bp": bp,
                "price": full,
                "pnl": full - p0,
                "pnl_duration": dur - p0,
                "pnl_duration_convexity": dur_cx - p0,
                "residual": full - dur_cx,
            }
        )
    return rows


def price_yield_curve(c: Compiled, y_lo: float, y_hi: float, n: int = 61) -> list:
    step = (y_hi - y_lo) / (n - 1)
    return [{"y": y_lo + i * step, "clean": dirty_price(c, y_lo + i * step) - c.accrued} for i in range(n)]
