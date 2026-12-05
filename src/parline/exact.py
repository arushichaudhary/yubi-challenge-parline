"""50-digit Decimal reference engine used to audit the float64 engine."""
from __future__ import annotations

from decimal import Decimal, localcontext

from .engine import Compiled, yield_from_clean
from .numeric import CTX, frac_to_dec, round_half_up


def _disc(base: Decimal, t) -> Decimal:
    return (-frac_to_dec(t) * base.ln()).exp()


def dirty_exact(c: Compiled, y: Decimal) -> Decimal:
    with localcontext(CTX):
        base = 1 + y / c.freq
        return sum((cf * _disc(base, t) for cf, t in zip(c.cf_exact, c.t_exact)), Decimal(0))


def clean_exact(c: Compiled, y: Decimal) -> Decimal:
    return dirty_exact(c, y) - c.accrued_exact


def yield_exact(c: Compiled, clean: Decimal) -> Decimal:
    """Newton refinement in Decimal, seeded by the float solution."""
    with localcontext(CTX):
        target = clean + c.accrued_exact
        y = Decimal(repr(yield_from_clean(c, float(clean))))
        for _ in range(8):
            base = 1 + y / c.freq
            p = Decimal(0)
            slope = Decimal(0)
            for cf, t in zip(c.cf_exact, c.t_exact):
                td = frac_to_dec(t)
                d = _disc(base, t)
                p += cf * d
                slope -= cf * td / c.freq * d / base
            step = (p - target) / slope
            y -= step
            if abs(step) < Decimal("1e-40"):
                break
        return y


def quote_price(x: Decimal, places: int = 4) -> Decimal:
    return round_half_up(x, places)


def quote_yield(x: Decimal, places: int = 6) -> Decimal:
    """Yield quoted in percent."""
    return round_half_up(x * 100, places)
