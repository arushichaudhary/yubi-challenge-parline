# Problem 1 – High-Precision Bond Pricing Engine

**Candidate Name:** Aarushi Chaudhary
**Institution & Roll Identifier:** VIT Bhopal University | 23BCE11152
**GitHub Repository Link:** https://github.com/arushichaudhary/yubi-challenge-parline.git
**Target Commit Hash:** 439a1185be7f6ce3a319e3a718bc89ef8a75bbaa

## 1. Problem Definition
Price fixed-income instruments deterministically and at volume: parse term sheets, build exact cash-flow schedules under day-count and business-day conventions, convert between yield and price, and model how demand responds to price. Correctness must be provable, not asserted.

## 2. Solution Approach with use case
A desk or issuer prices a bond in the UI or API:
1. Enter or load a term sheet and settlement date.
2. Give a yield or clean price; get clean, dirty, accrued, yield, duration, convexity, DV01 and every cash flow.
3. Read the shock ladder to see what duration and convexity miss.
4. Paste a new-issue order book for the clearing yield, coverage and price elasticity of demand.
5. Run the self-audit to confirm the float64 and Decimal engines agree.

Trade-offs: float64 for speed with a Decimal reference for proof, instead of Decimal everywhere. Schedule compilation is separated from tick-time pricing. The server uses only the standard library to keep the build small and fully pinned.

## 3. User Interface Design
Single page: term sheet on the left; price and price-yield chart on the right; tabs for cash flows, rate shocks, order book and self-audit. Palette: powder blue, dusty blue, sage, off-white. Errors say what to fix.

## 4. System Architecture & Technical Approach
With flows `c_i`, `f` payments a year, `w` the fraction of the current period remaining:

`P_dirty(y) = Σ c_i (1 + y/f)^-(w+i)`, `P_clean = P_dirty − AI`.

Year fractions are exact `Fraction`s; schedules and coupons use Decimal. Yield is solved by safeguarded Newton-bisection (the bracket guarantees convergence, Newton gives speed); duration and convexity are analytic. A vectorised NumPy solver works on zero-padded matrices grouped by length. Demand `Q(y)` is cumulative order size at or below yield `y`; elasticity is arc elasticity between book levels plus a log-log fit. Curve pricing interpolates zero rates or log discount factors; Z-spread reuses the solver.

## 5. Invariants, Concurrency & Edge Conditions
Tested guarantees:
- A par bond on a coupon date prices at exactly 100 in Decimal.
- Dirty = clean + accrued; price strictly decreasing in yield; convexity positive.
- Price→yield→price within 1e-12; float64 vs 50-digit Decimal within 1e-9.
- Batch equals scalar; repeated runs are identical.
- Amortization conserves principal; step-ups apply from their date.
- Inputs are immutable and the server is stateless, so concurrent requests are safe.

Edge cases: settlement on a coupon date, at issue and near maturity; short first stub with ACT/ACT ICMA; leap years; month-end rules; holidays; negative and extreme yields; zero coupons; malformed JSON and invalid dates, frequencies and prices (HTTP 400).

## 6. Empirical Benchmarks & Performance Metrics
Environment: Windows PC, AMD64 (Family 23, Model 96), Python 3.11.9, NumPy 2.1.3, one process. 3,000 random term sheets (annual to monthly, six day counts, 2–30 years) tiled to 100,000 rows, settlement 2026-12-07, best of 7 runs. Reproduce with `python -m parline.bench` or `make bench`.

| Metric | Result |
|---|---|
| Batch pricing, 100,000 bonds | 251 ms (about 398,000 bonds/s) |
| Batch yield solve, 100,000 bonds | 10.3 s (about 9,700 bonds/s), 0 non-converged |
| Scalar price p50 / p99 | 10.0 µs / 24.2 µs |
| Scalar yield solve p50 / p99 | 155.1 µs / 388.7 µs |
| Term-sheet compile | about 750 bonds/s |

## 7. Trade-Off Analysis & Scalability Limits
- Float64 is fast but accurate to about 1e-12; Decimal is the audit path, not the hot path.
- Compilation is the bottleneck. At 10x volume (1 million instruments) it takes about 22 minutes on one core. Remedy: cache `Compiled` by (bond, settlement) and compile in a process pool.
- Padded matrices waste memory on mixed tenors; at 10x a CSR layout or a Rust/C++ kernel removes it.
- Yield solving scales with iterations x flows; warm-starting from the previous yield cuts iterations.
- Elasticity from a finite book is a step function; the fit is an estimate.

## 8. AI Assistance Audit Log

### AI Tools Used

- **Claude (Anthropic):** Used as an AI development assistant during the implementation of the project. It helped with understanding the problem requirements, generating and refining Python code, debugging errors, reviewing the bond pricing logic, and suggesting improvements to the overall system architecture.
- **Claude:** Also assisted in identifying potential edge cases, improving code readability, and suggesting test scenarios to validate the correctness and reliability of the pricing engine.

### AI-Generated Errors and Corrections

During development, AI-generated code suggestions were not accepted without verification. The suggested logic was reviewed and tested against the expected financial calculations and bond pricing conventions.

One issue considered during validation involved the handling of day-count conventions in bond calculations. A generalised calculation approach may produce incorrect accrued interest or coupon-period fractions when different day-count conventions are applied.

**Technical Diagnosis:** The calculation of accrued interest and time fractions must follow the selected day-count convention. Using a single generalised calculation without considering the convention can lead to inaccurate bond pricing results.

**Correction:** The calculation logic was reviewed to ensure that the selected day-count convention was applied consistently. The implementation was then checked using test cases covering different dates and calculation scenarios.

All AI-generated suggestions were treated as development assistance. Final implementation decisions were made after reviewing the code and validating the results through testing.
