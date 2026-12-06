"""Yield-from-price solver: safeguarded Newton-Raphson with bisection fallback.

Price is strictly decreasing in yield for positive cash flows, so a valid bracket
[lo, hi] with f(lo) > 0 > f(hi) always exists for any positive target price.
Newton gives quadratic convergence; whenever a Newton step would leave the bracket
(deep discount / far-from-root starts) we bisect instead. Never returns an
unconverged value: raises NoSolutionError.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .errors import NoSolutionError
from .models import PricingResult, TermSheet
from .pricing import DiscountPlan, analyse, dirty_and_derivative, make_plan

TOL = 1e-13
MAX_ITER = 200


@dataclass(frozen=True)
class SolveStats:
    yield_: float
    iterations: int
    bisection_steps: int


def initial_guess(plan: DiscountPlan, target_dirty: float) -> float:
    """Treat the bond as one zero-coupon flow of sum(CF) at the cash-weighted average time.

    Exact for zero-coupon bonds; within a few bp for typical coupon bonds, so Newton
    usually converges in 3-5 steps instead of starting from an arbitrary rate.
    """
    total = sum(plan.amounts)
    t_bar = sum(a * n for a, n in zip(plan.amounts, plan.periods)) / total  # in compounding periods
    if t_bar <= 0:
        return 0.0
    return plan.m * ((total / target_dirty) ** (1.0 / t_bar) - 1.0)


def solve_yield(plan: DiscountPlan, target_dirty: float, guess: float | None = None) -> SolveStats:
    if not (target_dirty > 0.0) or target_dirty == float("inf"):
        raise NoSolutionError(f"{plan.bond_id}: target price must be positive and finite")
    m = plan.m
    lo = -m * (1 - 1e-9)          # 1 + y/m -> 0+, price -> +inf
    hi = 1.0
    while dirty_and_derivative(plan, hi)[0] > target_dirty:
        hi *= 2.0
        if hi > 1e6:
            raise NoSolutionError(f"{plan.bond_id}: price {target_dirty} unreachable (too low)")
    if guess is None:
        guess = initial_guess(plan, target_dirty)
    y = min(max(guess, lo + 1e-6), hi)
    bis = 0
    for it in range(1, MAX_ITER + 1):
        try:
            p, dp = dirty_and_derivative(plan, y)
        except OverflowError:  # y hugging the -m pole: price is effectively +inf
            p, dp = float("inf"), float("-inf")
        f = p - target_dirty
        if abs(f) <= 1e-15 * target_dirty:
            # Exact root (e.g. a perfect initial guess). Without this, f == 0 sets hi = y,
            # the Newton step y - 0 lands ON the bracket edge, is rejected, and we bisect
            # away from the root towards the pole and crawl back. Found by Hypothesis.
            return SolveStats(y, it, bis)
        if f > 0:
            lo = y
        else:
            hi = y
        y_new = y - f / dp if (dp < 0 and dp != float("-inf")) else None
        if y_new is None or not (lo < y_new < hi):
            y_new = 0.5 * (lo + hi)
            bis += 1
        if abs(y_new - y) < TOL * max(1.0, abs(y)) or hi - lo < TOL:
            return SolveStats(y_new, it, bis)
        y = y_new
    raise NoSolutionError(f"{plan.bond_id}: no convergence in {MAX_ITER} iterations")


def price_from_clean(ts: TermSheet, settlement: date, clean_per_100: float) -> PricingResult:
    plan = make_plan(ts, settlement)
    target = clean_per_100 / 100.0 * ts.face + plan.accrued
    stats = solve_yield(plan, target)
    return analyse(plan, stats.yield_, stats.iterations)
