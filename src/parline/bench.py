"""Throughput and latency benchmarks."""
from __future__ import annotations

import argparse
import platform
import statistics
import time
from datetime import date
from pathlib import Path

import numpy as np

from .engine import clean_price, compile_bond, make_batches, yield_from_clean
from .synth import random_bonds

SETTLE = date(2026, 12, 7)


def _pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def run_benchmarks(quick: bool = False) -> dict:
    n_unique = 400 if quick else 3000
    n_total = 20_000 if quick else 100_000
    reps = 3 if quick else 7
    bonds = random_bonds(n_unique, SETTLE, seed=21)

    t0 = time.perf_counter()
    compiled = [compile_bond(b, SETTLE) for b in bonds]
    compile_s = time.perf_counter() - t0

    # Tile to the target universe so the batch holds n_total pricing rows.
    reps_tile = -(-n_total // n_unique)
    universe = (compiled * reps_tile)[:n_total]
    batches = [b for b, _ in make_batches(universe, 10_000)]
    rng = np.random.default_rng(5)
    ys = [rng.uniform(0.01, 0.15, size=b.n) for b in batches]

    price_times = []
    for _ in range(reps):
        t = time.perf_counter()
        for b, y in zip(batches, ys):
            b.clean(y)
        price_times.append(time.perf_counter() - t)
    prices = [b.clean(y) for b, y in zip(batches, ys)]

    solve_times, unconverged = [], 0
    for _ in range(max(2, reps // 2)):
        t = time.perf_counter()
        unconverged = 0
        for b, p in zip(batches, prices):
            _, ok = b.solve_yield(p)
            unconverged += int((~ok).sum())
        solve_times.append(time.perf_counter() - t)

    # Single-instrument latency (scalar path).
    sample = compiled[:200]
    lat_price, lat_solve = [], []
    for c in sample:
        for _ in range(5):
            t = time.perf_counter()
            p = clean_price(c, 0.07)
            lat_price.append((time.perf_counter() - t) * 1e6)
        t = time.perf_counter()
        yield_from_clean(c, p)
        lat_solve.append((time.perf_counter() - t) * 1e6)

    best_price = min(price_times)
    best_solve = min(solve_times)
    summary = {
        "term-sheet compile rate": f"{n_unique / compile_s:,.0f} bonds/s (one-off per bond and settlement date)",
        f"batch pricing, {n_total:,} bonds": f"{best_price * 1000:,.0f} ms  ({n_total / best_price:,.0f} bonds/s)",
        f"batch yield solve, {n_total:,} bonds": f"{best_solve * 1000:,.0f} ms  ({n_total / best_solve:,.0f} bonds/s)",
        "batch solve non-converged": str(unconverged),
        "scalar price latency p50 / p99": f"{_pct(lat_price, .5):.1f} us / {_pct(lat_price, .99):.1f} us",
        "scalar yield solve latency p50 / p99": f"{_pct(lat_solve, .5):.1f} us / {_pct(lat_solve, .99):.1f} us",
    }
    env = {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "machine": platform.machine(),
        "processor": platform.processor() or "n/a",
        "unique term sheets": n_unique,
        "pricing rows": n_total,
        "timing repetitions": reps,
        "settlement": SETTLE.isoformat(),
    }
    return {"summary": summary, "env": env}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default="benchmarks/RESULTS.md")
    args = ap.parse_args()
    res = run_benchmarks(args.quick)
    lines = ["# Benchmark results", "", "## Environment", ""]
    lines += [f"- {k}: {v}" for k, v in res["env"].items()]
    lines += ["", "## Results", "", "| metric | value |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in res["summary"].items()]
    text = "\n".join(lines) + "\n"
    print(text)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)


if __name__ == "__main__":
    main()
