# Benchmark results

## Scalar dirty-price latency (µs)

| calls | p50 | p95 | p99 |
|---|---|---|---|
| 100,000 | 4.98 | 28.55 | 35.50 |

## Batch pricing throughput (NumPy) vs scalar loop

| N bonds | batch mean ± sd (ms) | bonds/sec | scalar loop (ms) | speed-up |
|---|---|---|---|---|
| 1,000 | 2.40 ± 1.52 | 416,441 | 8.5 | 3.5× |
| 10,000 | 20.54 ± 6.04 | 486,886 | 87.6 | 4.3× |
| 100,000 | 272.15 ± 21.74 | 367,447 | 903.4 | 3.3× |

## Yield solver (safeguarded Newton + bisection)

| bonds | mean iters | max iters | bisection steps | failures | max abs yield error | scalar (ms) | batch (ms) |
|---|---|---|---|---|---|---|---|
| 2,000 | 4.17 | 6 | 0 | 0 | 2.5e-15 | 80.0 | 29.25 |

## float64 vs Decimal(34 digits)

| bonds | float64 (ms) | Decimal (ms) | slowdown | max diff after 2-dp rounding |
|---|---|---|---|---|
| 200 | 0.94 | 416.4 | 445× | 0.00 |

## Environment

- CPU: x86_64, logical cores: 2
- OS: Linux-6.18.44-fc-v1252-x86_64-with-glibc2.39
- Python 3.13.18, NumPy 2.1.3
- Seed 42; settlement 2026-12-07; yields U(0%, 15%); coupons U(0%, 14%); 1-12 coupons/yr; maturities 2028-2049; mode=full
