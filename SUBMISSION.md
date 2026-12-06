**Submission Header:** Problem 1 – High-Precision Bond Pricing Engine
**Candidate Name:** Bhawna Tiwari
**Institution & Roll Identifier:** VIT Bhopal | 23BAI10263
**GitHub Repository Link:** https://github.com/BhawnaTiwari15/yubi-challenge-bhawna-tiwari
**Target Commit Hash:** da77566df31dcc4d42353f1d98f2b9d24ba06965

## 1. Problem Definition
Turn a term sheet plus a yield or clean-price quote into cash flows, accrued, clean/dirty price, yield and risk, deterministically and fast. Correctness lives in the conventions. Yubi sells Indian corporate bonds, so SEBI rules are first-class. "Price elasticity of demand" is ambiguous here, so both readings are implemented: price sensitivity to yield (duration, convexity, DV01, elasticity) and size-dependent executable price (market impact → demand elasticity).

## 2. Solution Approach with usecase
1. Desk loads a book: term sheets, holidays, quotes, ticket size.
2. Strict validation (unknown fields, impossible dates, NaN → typed error).
3. Schedule built backward from maturity; due dates drive accrual/discounting, adjusted dates payment.
4. Yield quote → price; clean-price quote → solved yield.
5. Risk + size-aware bid/ask → terminal table and `out/report.json`.

**Trade-offs:** float64 internally, rounding only at output (Decimal is ~445× slower with zero 2-dp difference, §6). Pure functions + frozen dataclasses: determinism over mutable caching.

## 3. User Interface Design
CLI (`python -m bondengine demo | schedule --bond ID`) renders a priced-book table and schedule (holiday-moved dates highlighted); JSON for machines.

## 4. System Architecture & Technical Approach
`models → daycount/calendar → schedule → pricing → solver | batch → liquidity → io/cli`
- **Pricing:** `Dirty = Σ CF_i (1 + y/m)^(-n_i)`. STREET: m = coupon frequency, n_i in ACT/ACT-ICMA periods (stub-correct). XIRR (Indian RFQ): m = 1, n_i = days/365. Clean = Dirty − Accrued.
- **Day counts:** 7-entry registry (30/360, 30E/360, ACT/360, ACT/365F, ACT/ACT ISDA/ICMA/SEBI); new one = function + registry line.
- **SEBI:** Actual/Actual; 366 for the whole bond-anniversary year containing 29 Feb; coupon on holiday → next working day, redemption → previous; discount on due date not pay date (May 2025 circular).
- **Solver:** safeguarded Newton (analytic dP/dy) inside a guaranteed bracket; bisection when a step leaves it. Monotone price guarantees a root for any positive price; else `NoSolutionError`.
- **Batch:** schedules change rarely, market data constantly: plans are precomputed once into padded N×K NumPy matrices for vectorised pricing/solving.
- **Liquidity:** square-root impact `half_spread + λσ√(Q/ADV)`; demand elasticity `2P/(λσ√(Q/ADV))`.

## 5. Invariants, Concurrency & Edge Conditions
Property-tested (Hypothesis, 150 random bonds each, all conventions, yields −2%…40%):
- Price strictly decreasing in yield; convexity > 0; 0 < Macaulay ≤ final cash-flow time.
- Dirty = clean + accrued; Dirty = Σ PV (1e-12).
- Yield→price→yield round trip < 1e-9; batch = scalar (1e-11).
- Schedule strictly increasing, ends at maturity, principal = face; 0 ≤ accrued ≤ coupon; bit-identical reruns.

Known answers: both SEBI circular examples, par = 100, pull-to-par, finite-difference duration/convexity.
Adversarial: NaN/inf/negative inputs, unknown conventions, settlement outside life, prices 1–400, 1-day-to-maturity, 29-Feb maturity, 100k-bond stress.
Concurrency: pure functions, immutable inputs → lock-free parallelism.

## 6. Empirical Benchmarks & Performance Metrics
| Metric | Result |
|---|---|
| Scalar price latency p50 / p95 / p99 | 5.0 / 28.6 / 35.5 µs |
| Batch throughput (10k bonds) | 487k bonds/s, 4.3× scalar |
| Solver (2,000 bonds) | 4.2 mean / 6 max iterations, 0 failures, error 2.5e-15; batch 2.7× faster |
| float64 vs Decimal | ~445× faster, 0.00 diff after 2-dp rounding |

Environment: 2 vCPU x86_64 Linux, Python 3.13, NumPy 2.1.3, seed 42, random bonds (coupon 0–14%, 1–12 pays/yr, maturity 2028–2049). Details: `benchmarks/results.md`.

## 7. Trade-Off Analysis & Scalability Limits
- Padding to the longest schedule wastes work, capping speed-up at ~4×. Fix: bucket bonds by cash-flow count.
- At 10×: memory O(N·K) is the bottleneck (1M bonds × 264 flows ≈ 2 GB per matrix). Remediation: chunking, multiprocessing/Numba, schedule cache keyed by term-sheet hash, stateless horizontally scaled workers.
- Out of scope: callables, floaters, amortisation, curves.

## 8. AI Assistance Audit Log (Mandatory)
Tools: Claude (Anthropic) for design, code and tests; all output reviewed and executed.
- **Flawed logic 1:** AI first proposed the SEBI 366-day test as "29 Feb within 12 months before the period end". Wrong for a bond year Jul-2015→Jul-2016: its Jul–Oct 2015 quarter must use 366. Diagnosis: SEBI says the bond's "whole one-year period". Fix: anchor on maturity anniversaries (`sebi_anniversary_year`), regression test `test_sebi_leap_year_is_anchored_on_bond_anniversary_not_period_end`.
- **Bug 2:** at the solver's lower bound (y → −m) Python's `base ** -n` raises `OverflowError` (NumPy returns inf). Fix: treat as +∞ price.
- **Bug 3 (found by Hypothesis):** with an exact initial guess (f = 0), the solver bisected toward the pole and exhausted 200 iterations. Fix: accept |f| ≤ 1e-15·P as converged; regression test added. Plus a zero-coupon-equivalent initial guess: iterations 8.9 → 4.2.
