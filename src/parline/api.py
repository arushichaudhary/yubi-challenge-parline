"""JSON-in / JSON-out service layer shared by the HTTP server, CLI demo and tests."""
from __future__ import annotations

import hashlib
import json
import random
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from . import __version__
from .bond import Bond
from .curve import ZeroCurve, dirty_from_curve, z_spread
from .demand import Order, analyse_book
from .engine import (
    Batch,
    clean_price,
    compile_bond,
    dirty_price,
    risk_measures,
    yield_from_clean,
    yield_to_worst,
)
from .exact import clean_exact, quote_price, quote_yield, yield_exact
from .risk import ladder, price_yield_curve
from .synth import random_bonds

SAMPLE_PATH = Path(__file__).resolve().parents[2] / "data" / "sample_bonds.json"
SHIFTS_BP = [-300, -200, -100, -50, -25, 25, 50, 100, 200, 300]


class InputError(ValueError):
    """The request was well-formed JSON but not a valid pricing request."""


def _num(payload: Mapping, key: str) -> float:
    try:
        v = float(payload[key])
    except (KeyError, TypeError, ValueError):
        raise InputError(f"'{key}' must be a number") from None
    if not np.isfinite(v):
        raise InputError(f"'{key}' must be finite")
    return v


def _settle(payload: Mapping) -> date:
    try:
        return date.fromisoformat(payload["settle"])
    except (KeyError, TypeError, ValueError):
        raise InputError("'settle' must be an ISO date (YYYY-MM-DD)") from None


def _bond(payload: Mapping) -> Bond:
    if not isinstance(payload.get("bond"), Mapping):
        raise InputError("'bond' term sheet is required")
    try:
        return Bond.from_dict(payload["bond"])
    except ValueError as exc:
        raise InputError(str(exc)) from None


def _fingerprint(obj: Any) -> str:
    blob = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def analyze(payload: Mapping) -> dict:
    bond, settle = _bond(payload), _settle(payload)
    mode = payload.get("mode", "yield")
    value = _num(payload, "value")
    try:
        c = compile_bond(bond, settle)
        if mode == "yield":
            y = value / 100.0
            if y <= -c.freq:
                raise InputError("yield must exceed -100% per compounding period")
            clean = clean_price(c, y)
        elif mode == "price":
            clean = value
            y = yield_from_clean(c, clean)
        else:
            raise InputError("'mode' must be 'yield' or 'price'")
        r = risk_measures(c, y)
        ytw = yield_to_worst(bond, settle, clean) if bond.calls and any(k.date > settle for k in bond.calls) else None
    except InputError:
        raise
    except Exception as exc:  # solver / schedule problems are caller-facing
        raise InputError(str(exc)) from None

    ye = yield_exact(c, Decimal(repr(clean)))
    parity = float(abs(Decimal(repr(y)) - ye))
    cashflows = []
    for i, d in enumerate(c.pay_dates):
        t = float(c.t[i])
        cashflows.append(
            {
                "pay_date": d.isoformat(),
                "period_end": c.period_ends[i].isoformat(),
                "coupon": c.coupons[i],
                "principal": c.principals[i],
                "total": float(c.cf[i]),
                "periods": t,
                "pv": float(c.cf[i] * (1.0 + y / c.freq) ** (-t)),
            }
        )
    out = {
        "id": bond.id,
        "settle": settle.isoformat(),
        "clean": clean,
        "dirty": r.dirty,
        "accrued": c.accrued,
        "yield_pct": y * 100.0,
        "current_yield_pct": (c.coupon_rate * 100.0 / clean * 100.0) if clean else None,
        "modified_duration": r.modified_duration,
        "macaulay_duration": r.macaulay_duration,
        "convexity": r.convexity,
        "dv01": r.dv01,
        "quote": {
            "price_4dp": str(quote_price(Decimal(repr(clean)), 4)),
            "yield_pct_6dp": str(quote_yield(ye, 6)),
        },
        "float_vs_decimal_yield_gap": parity,
        "cashflows": cashflows,
        "ladder": ladder(c, y, SHIFTS_BP),
        "price_yield": price_yield_curve(c, y - 0.03, y + 0.03),
        "ytw": None
        if ytw is None
        else {
            "worst": {"kind": ytw["worst"]["kind"], "date": ytw["worst"]["date"].isoformat(), "yield_pct": ytw["worst"]["yield"] * 100},
            "all": [{"kind": a["kind"], "date": a["date"].isoformat(), "yield_pct": a["yield"] * 100} for a in ytw["all"]],
        },
    }
    out["audit_hash"] = _fingerprint({"bond": bond.to_dict(), "settle": settle, "in": [mode, value], "clean": round(clean, 10), "y": round(y, 12)})
    return out


def order_book(payload: Mapping) -> dict:
    bond, settle = _bond(payload), _settle(payload)
    size = _num(payload, "issue_size")
    raw = payload.get("orders")
    if not isinstance(raw, list) or not raw:
        raise InputError("'orders' must be a non-empty list")
    try:
        orders = [Order(float(o["yield"]) / 100.0, float(o["size"])) for o in raw]
        c = compile_bond(bond, settle)
        res = analyse_book(orders, c, size)
    except (KeyError, TypeError) as exc:
        raise InputError(f"each order needs 'yield' and 'size': {exc}") from None
    except ValueError as exc:
        raise InputError(str(exc)) from None
    for row in res["curve"]:
        row["yield_pct"] = row.pop("yield") * 100.0
    if res.get("cleared"):
        res["clearing_yield_pct"] = res.pop("clearing_yield") * 100.0
    return res


def curve_spread(payload: Mapping) -> dict:
    bond, settle = _bond(payload), _settle(payload)
    try:
        curve = ZeroCurve(
            settle,
            payload["tenors"],
            [float(z) / 100.0 for z in payload["zeros_pct"]],
            payload.get("interpolation", "linear"),
        )
        c = compile_bond(bond, settle)
        clean = _num(payload, "clean")
        spread = z_spread(c, curve, clean)
        model = dirty_from_curve(c, curve, 0.0) - c.accrued
    except (KeyError, TypeError) as exc:
        raise InputError(f"missing or malformed curve input: {exc}") from None
    except ValueError as exc:
        raise InputError(str(exc)) from None
    return {"z_spread_bp": spread * 1e4, "curve_clean_price": model, "market_clean_price": clean}


def verify(payload: Mapping | None = None) -> dict:
    """Self-audit: float64 vs Decimal parity, round-trip and batch-vs-scalar agreement."""
    payload = payload or {}
    n = int(min(max(payload.get("n", 150), 10), 1000))
    seed = int(payload.get("seed", 11))
    settle = date.fromisoformat(payload.get("settle", "2026-12-07"))
    bonds = random_bonds(n, settle, seed)
    rng = random.Random(seed)
    worst_price = worst_yield = worst_rt = worst_batch = 0.0
    compiled, ys = [], []
    for b in bonds:
        c = compile_bond(b, settle)
        y = rng.uniform(-0.01, 0.20)
        p = clean_price(c, y)
        worst_price = max(worst_price, abs(p - float(clean_exact(c, Decimal(repr(y))))))
        y2 = yield_from_clean(c, p)
        worst_rt = max(worst_rt, abs(y2 - y))
        if len(compiled) < 60:
            worst_yield = max(worst_yield, float(abs(Decimal(repr(y2)) - yield_exact(c, Decimal(repr(p))))))
        compiled.append(c)
        ys.append(y)
    batch = Batch(compiled)
    ys = np.array(ys)
    bp = batch.clean(ys)
    sp = np.array([clean_price(c, y) for c, y in zip(compiled, ys)])
    worst_batch = float(np.max(np.abs(bp - sp)))
    by, ok = batch.solve_yield(bp)
    worst_rt_batch = float(np.max(np.abs(by - ys)))
    checks = [
        {"name": "Float64 price vs 50-digit Decimal price", "max_abs_error": worst_price, "limit": 1e-9},
        {"name": "Float64 yield vs Decimal yield", "max_abs_error": worst_yield, "limit": 1e-10},
        {"name": "Price to yield to price round trip", "max_abs_error": worst_rt, "limit": 1e-10},
        {"name": "Vectorised batch vs scalar pricing", "max_abs_error": worst_batch, "limit": 1e-9},
        {"name": "Vectorised batch yield solve round trip", "max_abs_error": worst_rt_batch, "limit": 1e-9},
    ]
    for ch in checks:
        ch["pass"] = bool(ch["max_abs_error"] <= ch["limit"])
    return {"bonds_checked": n, "seed": seed, "all_pass": all(ch["pass"] for ch in checks), "checks": checks}


def sample() -> dict:
    return json.loads(SAMPLE_PATH.read_text())


def health() -> dict:
    return {"status": "ok", "version": __version__}
