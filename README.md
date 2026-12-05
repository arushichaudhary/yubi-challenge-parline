<p align="center"><img src="assets/logo.svg" width="96" alt="Parline logo"></p>

# Parline

A deterministic, high-throughput bond pricing engine. It reads a term sheet, builds the exact cash-flow schedule, and prices it from a yield (or solves the yield from a price) with a float64 engine that is continuously reconciled against a 50-digit Decimal reference. A small web UI sits on top.

![Parline pricing screen](docs/ui-price.png)

## Run it (one command)

```bash
make run
```

This builds the pinned Docker image and runs the end-to-end demo on the sample term sheets in `data/sample_bonds.json`: pricing, yield to worst, a new-issue order book, a self-audit across 150 generated bonds, and a quick benchmark. It finishes in roughly 20 seconds once the image is built.

| Command | What it does |
|---|---|
| `make run` | Build and run the end-to-end demo |
| `make test` | Run the full test suite in the container |
| `make ui` | Web UI at http://localhost:8000 |
| `make bench` | Full benchmark, written to `benchmarks/RESULTS.md` |
| `make local-run`, `make local-test` | Same, without Docker (Python 3.12, `pip install -r requirements.txt`) |

## What it does

- **Term sheets**: fixed, zero-coupon, step-up and amortizing bonds; annual to monthly coupons; short first coupons; call schedules.
- **Conventions**: 30/360, 30E/360, ACT/360, ACT/365F, ACT/ACT ISDA and ACT/ACT ICMA, each returning an exact rational year fraction. Month-end rule and four business-day conventions with holiday lists.
- **Pricing**: street-convention yield to price with a fractional first period, accrued interest, clean and dirty price, Newton-bisection yield solver, yield to worst across call dates.
- **Risk**: modified and Macaulay duration, convexity, DV01, and a shock ladder showing what duration and convexity miss.
- **Market data**: zero-curve pricing (linear and log-linear discount-factor interpolation) and Z-spread.
- **Demand and elasticity**: turns an order book into a demand curve, finds the clearing yield for an issue, reports arc and fitted price elasticity of demand.
- **Self-audit**: float64 vs Decimal price and yield parity, round trips and batch vs scalar agreement, available in the UI and at `/api/verify`.
- **Audit hash**: every priced result carries a short hash of its inputs and outputs so a quote can be reproduced and compared.

## How it works

```
term sheet (JSON) -> Bond -> build_periods -> compile_bond(settle) -> Compiled
                                                   |                     |
                                      Decimal reference (exact.py)   float64 engine (engine.py)
                                                                      scalar solver | Batch (NumPy)
```

1. `schedule.py` generates periods backward from maturity (month-end rule, short first stub) and computes coupon and principal per period with Decimal arithmetic.
2. `engine.compile_bond` selects the cash flows after settlement and computes each time in coupon periods as an exact fraction (`w + i`, where `w` is the fraction of the current period left).
3. Static work (schedules, year fractions) is separated from tick-time work (a dot product), so repricing on every market move is cheap.
4. `exact.py` reprices the same compiled flows in 50-digit Decimal. Tests and `/api/verify` compare the two.

Yield convention: yields are annualised and compounded at the bond's coupon frequency (annually for zero-coupon bonds). Accrual periods are unadjusted; business-day adjustment moves payment dates only, which matter for curve discounting.

## Layout

```
README.md          this file
SUBMISSION.md      technical write-up
Dockerfile         pinned image (python 3.12.7-slim, numpy 2.1.3)
requirements.txt  pinned dependencies
src/parline/       engine, schedule, day counts, curve, demand, API, server, web UI
tests/             unit, edge-case and invariant tests
data/              sample term sheets and order book
benchmarks/        benchmark output
```

## HTTP API

`POST /api/analyze`, `/api/book`, `/api/curve`, `/api/verify`; `GET /api/sample`, `/api/health`. Coupons, rates and yields are in percent. Example:

```bash
curl -s localhost:8000/api/analyze -d '{"bond":{"id":"G","issue_date":"2024-04-08","maturity":"2034-04-08","coupon":7.1,"frequency":2,"day_count":"30/360"},"settle":"2026-12-07","mode":"yield","value":6.85}'
```

Invalid input returns HTTP 400 with a message that says what to fix.

## Tests

`make test` runs 69 tests. Highlights: closed-form annuity oracle, par bond at exactly 100, price monotonicity, analytic vs finite-difference risk, float vs Decimal parity on 300 random bonds, batch vs scalar agreement, Z-spread round trip, clearing-yield logic, and 400-level input handling over HTTP.
