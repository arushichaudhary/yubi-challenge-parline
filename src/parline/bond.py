"""Term-sheet model."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Mapping

from .daycount import DayCount
from .dates import BusinessDayConvention
from .numeric import dec

VALID_FREQ = (0, 1, 2, 4, 12)


@dataclass(frozen=True)
class Call:
    date: date
    price: Decimal


@dataclass(frozen=True)
class Bond:
    """Fixed-income instrument. `coupon` and step-up rates are annual fractions."""

    id: str
    issue_date: date
    maturity: date
    coupon: Decimal
    frequency: int = 2
    day_count: DayCount = DayCount.THIRTY_360
    bdc: BusinessDayConvention = BusinessDayConvention.MODIFIED_FOLLOWING
    eom: bool = True
    redemption: Decimal = Decimal(100)
    step_ups: tuple = ()        # ((date, rate), ...)
    amortization: tuple = ()    # ((date, fraction_of_original_face), ...)
    calls: tuple = ()           # (Call, ...)
    holidays: frozenset = frozenset()

    def __post_init__(self) -> None:
        if self.frequency not in VALID_FREQ:
            raise ValueError(f"frequency must be one of {VALID_FREQ}")
        if self.maturity <= self.issue_date:
            raise ValueError("maturity must be after issue date")
        if self.coupon < 0:
            raise ValueError("coupon cannot be negative")
        if self.redemption <= 0:
            raise ValueError("redemption must be positive")
        if self.frequency == 0:
            if self.coupon != 0 or self.step_ups or self.amortization:
                raise ValueError("zero-coupon bonds carry no coupon, step-ups or amortization")
            if self.day_count == DayCount.ACT_ACT_ICMA:
                raise ValueError("ACT/ACT ICMA needs a coupon frequency")
        total = Decimal(0)
        for d, frac in self.amortization:
            if not (self.issue_date < d < self.maturity):
                raise ValueError("amortization dates must fall between issue and maturity")
            if frac <= 0:
                raise ValueError("amortization fractions must be positive")
            total += frac
        if total >= 1:
            raise ValueError("amortization fractions must sum to less than 1")
        for c in self.calls:
            if not (self.issue_date < c.date < self.maturity):
                raise ValueError("call dates must fall between issue and maturity")
            if c.price <= 0:
                raise ValueError("call price must be positive")
        for _, r in self.step_ups:
            if r < 0:
                raise ValueError("step-up rate cannot be negative")

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Bond":
        """Build from JSON-style input. Coupons and rates are in percent."""
        try:
            pct = lambda v: dec(v) / 100
            return cls(
                id=str(d.get("id", "BOND")),
                issue_date=date.fromisoformat(d["issue_date"]),
                maturity=date.fromisoformat(d["maturity"]),
                coupon=pct(d["coupon"]),
                frequency=int(d.get("frequency", 2)),
                day_count=DayCount(d.get("day_count", "30/360")),
                bdc=BusinessDayConvention(d.get("bdc", "modified_following")),
                eom=bool(d.get("eom", True)),
                redemption=dec(d.get("redemption", 100)),
                step_ups=tuple(
                    sorted((date.fromisoformat(s["date"]), pct(s["rate"])) for s in d.get("step_ups", []))
                ),
                amortization=tuple(
                    sorted((date.fromisoformat(a["date"]), dec(a["fraction"])) for a in d.get("amortization", []))
                ),
                calls=tuple(
                    sorted(
                        (Call(date.fromisoformat(c["date"]), dec(c["price"])) for c in d.get("calls", [])),
                        key=lambda c: c.date,
                    )
                ),
                holidays=frozenset(date.fromisoformat(h) for h in d.get("holidays", [])),
            )
        except KeyError as exc:
            raise ValueError(f"missing field: {exc.args[0]}") from None
        except (TypeError, ArithmeticError) as exc:
            raise ValueError(f"invalid term sheet: {exc}") from None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "issue_date": self.issue_date.isoformat(),
            "maturity": self.maturity.isoformat(),
            "coupon": float(self.coupon * 100),
            "frequency": self.frequency,
            "day_count": self.day_count.value,
            "bdc": self.bdc.value,
            "eom": self.eom,
            "redemption": float(self.redemption),
            "step_ups": [{"date": d.isoformat(), "rate": float(r * 100)} for d, r in self.step_ups],
            "amortization": [{"date": d.isoformat(), "fraction": float(f)} for d, f in self.amortization],
            "calls": [{"date": c.date.isoformat(), "price": float(c.price)} for c in self.calls],
            "holidays": sorted(h.isoformat() for h in self.holidays),
        }
