# Benchmark results

## Environment

- python: 3.11.9
- numpy: 2.1.3
- machine: AMD64
- processor: AMD64 Family 23 Model 96 Stepping 1, AuthenticAMD
- unique term sheets: 3000
- pricing rows: 100000
- timing repetitions: 7
- settlement: 2026-12-07

## Results

| metric | value |
|---|---|
| term-sheet compile rate | 751 bonds/s (one-off per bond and settlement date) |
| batch pricing, 100,000 bonds | 251 ms  (398,004 bonds/s) |
| batch yield solve, 100,000 bonds | 10,259 ms  (9,747 bonds/s) |
| batch solve non-converged | 0 |
| scalar price latency p50 / p99 | 10.0 us / 24.2 us |
| scalar yield solve latency p50 / p99 | 155.1 us / 388.7 us |
