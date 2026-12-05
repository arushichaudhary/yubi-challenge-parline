"""End-to-end demonstration on the sample data (what `make run` executes)."""
from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path

from . import api
from .bench import run_benchmarks


def _line(char: str = "-", n: int = 100) -> str:
    return char * n


def main() -> int:
    t0 = time.perf_counter()
    data = api.sample()
    print("Parline: bond pricing on sample term sheets, settlement", data["settle"])
    print(_line("="))
    print(f"{'bond':<14}{'clean':>11}{'accrued':>10}{'yield %':>10}{'mod dur':>9}{'convex':>9}{'DV01':>9}  quote check")
    print(_line())
    results = []
    for item in data["bonds"]:
        res = api.analyze({"bond": item["bond"], "settle": data["settle"], "mode": item["mode"], "value": item["value"]})
        results.append(res)
        print(
            f"{res['id']:<14}{res['clean']:>11.4f}{res['accrued']:>10.4f}{res['yield_pct']:>10.4f}"
            f"{res['modified_duration']:>9.3f}{res['convexity']:>9.2f}{res['dv01']:>9.4f}  "
            f"{res['quote']['price_4dp']} / {res['quote']['yield_pct_6dp']}%"
        )
        if res["ytw"]:
            w = res["ytw"]["worst"]
            print(f"{'':<14}yield to worst {w['yield_pct']:.4f}% ({w['kind']} {w['date']})")
    print(_line())

    book = data["order_book"]
    gov = data["bonds"][0]["bond"]
    new_issue = dict(gov, id=book["bond"], issue_date=data["settle"])
    res = api.order_book({"bond": new_issue, "settle": data["settle"], "issue_size": book["issue_size"], "orders": book["orders"]})
    print("Order book for a new 10-year issue")
    if res["cleared"]:
        print(
            f"  clears at {res['clearing_yield_pct']:.2f}% (price {res['clearing_price']:.4f}), "
            f"coverage {res['coverage']:.2f}x, last concession {res['concession_bp']:.0f} bp, "
            f"marginal elasticity {res['marginal_elasticity']:.1f}"
        )
    else:
        print(f"  undersubscribed, coverage {res['coverage']:.2f}x")
    if res["fit"]:
        print(f"  constant-elasticity fit: {res['fit']['elasticity']:.1f} (R^2 {res['fit']['r2']:.3f})")
    print(_line())

    v = api.verify({"n": 150})
    print(f"Self-audit over {v['bonds_checked']} generated bonds: {'PASS' if v['all_pass'] else 'FAIL'}")
    for ch in v["checks"]:
        print(f"  {'ok ' if ch['pass'] else 'BAD'} {ch['name']:<46} max error {ch['max_abs_error']:.2e} (limit {ch['limit']:.0e})")
    print(_line())

    bench = run_benchmarks(quick=True)
    print("Quick benchmark (run `make bench` for the full report)")
    for k, val in bench["summary"].items():
        print(f"  {k:<44}{val}")

    out = Path("out")
    out.mkdir(exist_ok=True)
    (out / "demo_results.json").write_text(json.dumps({"results": results, "audit": v}, indent=2, default=str))
    print(_line("="))
    print(f"Done in {time.perf_counter() - t0:.1f}s. Detailed output written to out/demo_results.json")
    return 0 if v["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
