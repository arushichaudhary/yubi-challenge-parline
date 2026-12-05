"""Shared decimal context and rounding helpers."""
from __future__ import annotations

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Context, Decimal
from fractions import Fraction

CTX = Context(prec=50, rounding=ROUND_HALF_EVEN)


def dec(x) -> Decimal:
    """Exact Decimal from int/str/float/Decimal (floats go through repr)."""
    if isinstance(x, Decimal):
        return x
    return Decimal(str(x))


def frac_to_dec(f: Fraction) -> Decimal:
    return CTX.divide(Decimal(f.numerator), Decimal(f.denominator))


def round_half_up(x: Decimal, places: int) -> Decimal:
    q = Decimal(1).scaleb(-places)
    return x.quantize(q, rounding=ROUND_HALF_UP)
