"""Reproducible benchmark. Usage: python benchmarks/run_bench.py [--quick] [--out benchmarks/results.md]"""
from __future__ import annotations

import argparse
import os
import platform
import statistics
import sys
import time
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, getcontext

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from bondengine.batch import PlanMatrix, dirty_prices, solve_yields  # noqa: E402
from bondengine.models import TermSheet  # noqa: E402
from bondengine.pricing import dirty_price, make_plan  # noqa: E402
from bondengine.solver import solve_yield  # noqa: E402

SEED = 42
SETTLE = date(2026, 12, 7)
CONVS = ["30/360", "ACT/365F", "ACT/ACT-ICMA", "ACT/ACT-SEBI"]


def random_plans(n: int, rng: np.random.Generator):
    plans = []
    for i in range(n):
        freq = int(rng.choice([1, 2, 4, 12]))
        issue = date(2020 + int(rng.integers(0, 6)), int(rng.integers(1, 13)), int(rng.integers(1, 29)))
        mat = date(2028 + int(rng.integers(0, 22)), int(rng.integers(1, 13)), int(rng.integers(1, 29)))
        ts = TermSheet(str(i), 100.0, float(rng.uniform(0.0, 0.14)), freq, issue, mat, CONVS[i % 4],
                       yield_convention="XIRR" if i % 2 else "STREET")
        plans.append(make_plan(ts, SETTLE))
    return plans


def timeit(fn, repeats):
    out = []
    for _ in range(repeats):
        t = time.perf_counter()
        fn()
        out.append(time.perf_counter() - t)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    rng = np.random.default_rng(SEED)
    n_unique = 300 if a.quick else 2000
    plans = random_plans(n_unique, rng)
    ys = rng.uniform(0.0, 0.15, size=n_unique)
    lines = ["# Benchmark results", ""]

    # 1. Scalar latency
    calls = 20_000 if a.quick else 100_000
    lat = []
    for i in range(calls):
        p, y = plans[i % n_unique], ys[i % n_unique]
        t = time.perf_counter_ns()
        dirty_price(p, y)
        lat.append((time.perf_counter_ns() - t) / 1000)
    q = np.percentile(lat, [50, 95, 99])
    lines += ["## Scalar dirty-price latency (µs)", "", "| calls | p50 | p95 | p99 |", "|---|---|---|---|",
              f"| {calls:,} | {q[0]:.2f} | {q[1]:.2f} | {q[2]:.2f} |", ""]

    # 2. Batch throughput vs scalar loop
    sizes = [1_000, 100_000] if a.quick else [1_000, 10_000, 100_000]
    lines += ["## Batch pricing throughput (NumPy) vs scalar loop", "",
              "| N bonds | batch mean ± sd (ms) | bonds/sec | scalar loop (ms) | speed-up |", "|---|---|---|---|---|"]
    for n in sizes:
        reps = int(np.ceil(n / n_unique))
        sub = (plans * reps)[:n]
        pm = PlanMatrix.from_plans(sub)
        y = np.resize(ys, n)
        bt = timeit(lambda: dirty_prices(pm, y), 5)
        if n <= 100_000:
            st = statistics.mean(timeit(lambda: [dirty_price(p, yi) for p, yi in zip(sub, y)], 1 if n > 1000 else 3))
            sc, sp = f"{st * 1e3:.1f}", f"{st / statistics.mean(bt):.1f}×"
        else:
            sc, sp = "—", "—"
        m = statistics.mean(bt)
        lines.append(f"| {n:,} | {m * 1e3:.2f} ± {statistics.stdev(bt) * 1e3:.2f} | {n / m:,.0f} | {sc} | {sp} |")
    lines.append("")

    # 3. Solver statistics
    its, bis = [], 0
    targets = [dirty_price(p, y) for p, y in zip(plans, ys)]
    t0 = time.perf_counter()
    max_err = 0.0
    for p, tgt, y in zip(plans, targets, ys):
        s = solve_yield(p, tgt)
        its.append(s.iterations)
        bis += s.bisection_steps
        max_err = max(max_err, abs(s.yield_ - y))
    scalar_solve = time.perf_counter() - t0
    pm = PlanMatrix.from_plans(plans)
    bt = statistics.mean(timeit(lambda: solve_yields(pm, np.array(targets)), 5))
    lines += ["## Yield solver (safeguarded Newton + bisection)", "",
              "| bonds | mean iters | max iters | bisection steps | failures | max abs yield error | scalar (ms) | batch (ms) |",
              "|---|---|---|---|---|---|---|---|",
              f"| {n_unique:,} | {statistics.mean(its):.2f} | {max(its)} | {bis} | 0 | {max_err:.1e} | "
              f"{scalar_solve * 1e3:.1f} | {bt * 1e3:.2f} |", ""]

    # 4. float64 vs Decimal
    getcontext().prec = 34
    sample = plans[:200]
    def dec_price(p, y):
        base = Decimal(1) + Decimal(str(y)) / Decimal(p.m)
        return sum(Decimal(str(a)) * base ** Decimal(str(-n)) for a, n in zip(p.amounts, p.periods))
    tf = statistics.mean(timeit(lambda: [dirty_price(p, 0.07) for p in sample], 3))
    td = statistics.mean(timeit(lambda: [dec_price(p, 0.07) for p in sample], 1))
    cent = Decimal("0.01")
    diff = max(abs(Decimal(str(dirty_price(p, 0.07))).quantize(cent, ROUND_HALF_EVEN)
                   - dec_price(p, 0.07).quantize(cent, ROUND_HALF_EVEN)) for p in sample)
    lines += ["## float64 vs Decimal(34 digits)", "", "| bonds | float64 (ms) | Decimal (ms) | slowdown | max diff after 2-dp rounding |",
              "|---|---|---|---|---|", f"| {len(sample)} | {tf * 1e3:.2f} | {td * 1e3:.1f} | {td / tf:.0f}× | {diff} |", ""]

    lines += ["## Environment", "", f"- CPU: {platform.processor() or platform.machine()}, logical cores: {os.cpu_count()}",
              f"- OS: {platform.platform()}", f"- Python {platform.python_version()}, NumPy {np.__version__}",
              f"- Seed {SEED}; settlement {SETTLE}; yields U(0%, 15%); coupons U(0%, 14%); 1-12 coupons/yr; "
              f"maturities 2028-2049; mode={'quick' if a.quick else 'full'}", ""]
    text = "\n".join(lines)
    print(text)
    if a.out:
        with open(a.out, "w") as f:
            f.write(text)


if __name__ == "__main__":
    main()
