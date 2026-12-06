# Yubi Engineering Campus Challenge · Problem 1
## High-Precision Bond Pricing Engine

Deterministic, SEBI-aware, vectorised fixed-income pricing: **term sheet + market quote → cash flows → clean/dirty price ↔ yield → risk → size-aware executable quote.**

| | |
|---|---|
| **Run everything** | `make run` (Docker build → 63 tests → sample book priced → benchmark, ≈ 1 min) |
| **Day counts** | 30/360 · 30E/360 · ACT/360 · ACT/365F · ACT/ACT ISDA · ACT/ACT ICMA · **ACT/ACT SEBI** |
| **Yield conventions** | STREET (periodic, ICMA periods) · **XIRR** (annual, days/365 — Indian RFQ) |
| **Business days** | Following · Modified Following · Preceding · Unadjusted, custom holiday calendar |
| **Schedules** | backward from maturity, short/long first stub, end-of-month rule, zero-coupon |
| **Risk** | Macaulay & modified duration, convexity, DV01, yield elasticity |
| **Liquidity** | square-root impact bid/ask by ticket size + price elasticity of demand |
| **Guarantees** | 14 invariants property-tested on random bonds; typed errors, never silent garbage |

<p align="center"><img src="docs/demo.svg" alt="bondengine demo output: priced bond book and SEBI cash-flow schedule" width="100%"></p>

<sub>Actual output of the demo step of <code>make run</code> (regenerate: <code>python -m bondengine demo --svg docs/demo.svg</code>). Note row 3 of the schedule: 13 Nov 2027 is a Saturday, so the coupon is paid Monday 15 Nov while accrual and discounting stay on the due date (SEBI).</sub>

---

## 1. Quick start

```bash
make run          # one command: docker build + tests + demo + benchmark (needs Docker)
```

Without Docker (Python ≥ 3.12):

```bash
make install      # pip install -r requirements.lock  (all versions pinned with ==)
make local        # tests + demo + quick benchmark
make bench        # full benchmark -> benchmarks/results.md
python -m bondengine schedule --bond INE-NBFC-2029     # (with PYTHONPATH=src)
```

Output of `make run`: test summary, a priced-book table, the cash-flow schedule of the first bond (holiday-shifted pay dates highlighted), `out/report.json`, and a benchmark table.

---

## 2. Architectural execution flow

```
 data/sample_book.json
        │  io.py ─ strict parsing: unknown fields, bad ISO dates, ambiguous quotes → ValidationError
        ▼
 TermSheet (models.py, frozen + validated)
        │
        ▼
 schedule.py ── build_periods: backward from maturity, stubs, EOM
        │         └─ daycount.py (registry)   calendar.py (BDC rules, holidays)
        ▼
 CashFlow[ due_date (accrual & discounting) | pay_date (adjusted) | coupon | principal ]
        │
        ▼
 pricing.make_plan ─► DiscountPlan(amounts, n_i, m, accrued)     ◄── built ONCE per bond/settlement
        │
        ├── quote = yield  ─► pricing.analyse ──────────────┐
        ├── quote = clean  ─► solver.solve_yield (Newton+bisection) ─┤
        └── N bonds        ─► batch.PlanMatrix (NumPy N×K) ─┤
                                                             ▼
                          PricingResult: clean, dirty, accrued, yield, durations, convexity, DV01
                                                             │
                                          liquidity.executable_quote(size) ─► bid / ask / demand elasticity
                                                             │
                                                  cli.py ─► rich table + out/report.json
```

**Key idea:** the schedule (dates, day counts, holidays) is the expensive and rarely-changing part; market data changes every tick. Separating the two into a `DiscountPlan` makes repricing a tight loop over two small arrays and lets the batch path vectorise the whole book.

---

## 3. Pricing model

```
Dirty = Σ CF_i · (1 + y/m)^(−n_i)          Clean = Dirty − Accrued
STREET : m = coupon frequency, n_i = remaining ICMA fraction of current period + i  (stub-aware)
XIRR   : m = 1, n_i = days(settlement, due_i) / 365                                  (Indian RFQ)
Macaulay = Σ (n_i/m)·PV_i / Dirty    ModDur = Macaulay / (1 + y/m)
Convexity = Σ n_i(n_i+1)/m² · PV_i / (Dirty·(1 + y/m)²)    DV01 = ModDur · Dirty · 1bp
```

### SEBI conventions (Indian corporate bonds)

| Rule | Source | Where |
|---|---|---|
| Interest day count is Actual/Actual | SEBI 2007, reiterated Oct 2013 | `daycount.act_act_sebi` |
| 366-day denominator for the **whole bond year** containing 29 Feb, any coupon frequency | SEBI Nov 2016 | `daycount.sebi_anniversary_year` |
| Coupon on holiday → next working day; redemption on holiday → previous working day | SEBI Oct 2013 | `calendar.py`, `coupon_bdc` / `redemption_bdc` |
| Yield↔price uses the scheduled **due date**, not the actual payment date | SEBI May 2025 (RFQ) | `pricing.make_plan` |

Both SEBI worked examples are reproduced as unit tests (`tests/unit/test_conventions.py`).

### "Price elasticity of demand"
The brief's term is ambiguous for bonds, so both readings are delivered and reported:
1. **Yield elasticity of price** `−(dP/dy)·(y/P)` alongside duration/convexity/DV01.
2. **Size-dependent price**: `ask = mid + half_spread + λσ√(Q/ADV)`; demand elasticity at size Q is `2·ask / (λσ√(Q/ADV))` (closed form, verified numerically). Parameters are inputs, not fitted.

---

## 4. Repository layout

```
src/bondengine/
  models.py      frozen TermSheet / CashFlow / PricingResult with validation
  errors.py      ValidationError, NoSolutionError
  dates.py       month arithmetic with EOM clamping, leap-day detection
  daycount.py    7 conventions behind one registry
  calendar.py    business-day rules + holiday calendar
  schedule.py    periods, cash flows, accrued interest
  pricing.py     DiscountPlan, price, analytic derivative, risk
  solver.py      safeguarded Newton yield solver
  batch.py       vectorised pricing + vectorised solver
  liquidity.py   size-aware bid/ask, demand elasticity
  io.py, cli.py  strict JSON I/O, rich terminal UI
tests/
  unit/          known answers: SEBI examples, day counts, par, pull-to-par, finite differences
  invariants/    Hypothesis property tests on random out-of-sample bonds
  edge/          adversarial inputs, extreme prices, 100k-bond stress
  test_repo_contract.py   SUBMISSION ≤ 800 words, sections, pinned deps
benchmarks/run_bench.py, results.md
data/sample_book.json     8 bonds: NBFC/HFC/PSU (SEBI), G-Sec, T-bill, US long-stub, EUR ICMA, deep discount
```

---

## 5. Invariants (all automated)

| # | Invariant | Test |
|---|---|---|
| 1 | Price strictly decreasing in yield | `test_inv01_*` |
| 2 | Convexity > 0 | `test_inv02_*` |
| 3 | Dirty = Clean + Accrued | `test_inv03_*` |
| 4 | Yield → price → yield round trip < 1e-9 | `test_inv04_*` |
| 5 | Dirty = Σ discounted cash flows | `test_inv03_*` |
| 6 | Par bond prices at 100 on coupon date | `test_par_bond_*` |
| 7 | Pull to par near maturity | `test_pull_to_par` |
| 8 | 0 ≤ accrued ≤ current coupon, 0 on coupon date | `test_inv08_*` |
| 9 | Schedule strictly increasing, ends at maturity, principal = face | `test_inv09_*` |
| 10 | SEBI 366 rule anchored on bond year | `test_sebi_*` |
| 11 | 0 < Macaulay ≤ final cash-flow time; zero-coupon Macaulay = maturity | `test_inv02_*`, `test_zero_coupon_*` |
| 12 | Bid falls / ask rises with size | `test_liquidity_*` |
| 13 | Deterministic; batch = scalar to 1e-11 | `test_inv13_*` |
| 14 | Analytic duration/convexity = finite differences | `test_clean_price_round_trip_and_risk_consistency` |

Hypothesis runs with a fixed seed (`derandomize=True`) so CI is reproducible; every run still covers 150 generated bonds per property across all conventions, frequencies, stubs and yields from −2% to 40%.

---

## 6. Benchmarks

See [`benchmarks/results.md`](benchmarks/results.md) (2 vCPU Linux, Python 3.13, NumPy 2.1.3, seed 42).

| Metric | Result |
|---|---|
| Scalar price latency p50 / p99 | 5.0 µs / 35.5 µs |
| Batch throughput (10k bonds) | ≈ 487,000 bonds/s (4.3× scalar loop) |
| Yield solver (2,000 random bonds) | 4.2 mean / 6 max iterations, 0 bisections, 0 failures, max error 2.5e-15 |
| Batch yield solver | 2.7× faster than scalar loop |
| float64 vs Decimal | ~440× faster, identical after rounding to 2 dp |
