"""Vectorised batch pricing and yield solving with NumPy.

Schedules change only when term sheets change; market data changes every tick.
So we build each bond's DiscountPlan once, pack all plans into padded (N x K)
matrices, and reprice / re-solve the whole book with array operations.
Padding uses amount = 0 so padded slots contribute exactly nothing.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .errors import NoSolutionError
from .pricing import DiscountPlan

TOL = 1e-13
MAX_ITER = 200


@dataclass(frozen=True)
class PlanMatrix:
    amounts: np.ndarray   # (N, K)
    periods: np.ndarray   # (N, K)
    m: np.ndarray         # (N,)
    accrued: np.ndarray   # (N,)

    @classmethod
    def from_plans(cls, plans: list[DiscountPlan]) -> "PlanMatrix":
        k = max(len(p.amounts) for p in plans)
        a = np.zeros((len(plans), k))
        n = np.zeros((len(plans), k))
        for i, p in enumerate(plans):
            a[i, : len(p.amounts)] = p.amounts
            n[i, : len(p.periods)] = p.periods
        return cls(a, n, np.array([p.m for p in plans], float), np.array([p.accrued for p in plans]))


def dirty_prices(pm: PlanMatrix, y: np.ndarray) -> np.ndarray:
    base = 1.0 + y / pm.m
    return (pm.amounts * base[:, None] ** (-pm.periods)).sum(axis=1)


def _price_and_deriv(pm: PlanMatrix, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    base = 1.0 + y / pm.m
    with np.errstate(over="ignore"):
        pv = pm.amounts * base[:, None] ** (-pm.periods)
    p = pv.sum(axis=1)
    dp = -(pv * pm.periods).sum(axis=1) / (pm.m * base)
    return p, dp


def initial_guesses(pm: PlanMatrix, target_dirty: np.ndarray) -> np.ndarray:
    """Vectorised version of solver.initial_guess."""
    total = pm.amounts.sum(axis=1)
    t_bar = (pm.amounts * pm.periods).sum(axis=1) / total
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        g = pm.m * ((total / target_dirty) ** (1.0 / t_bar) - 1.0)
    return np.where(np.isfinite(g), g, 0.0)


def solve_yields(pm: PlanMatrix, target_dirty: np.ndarray) -> np.ndarray:
    """Vectorised safeguarded Newton (same algorithm as solver.solve_yield)."""
    if np.any(~np.isfinite(target_dirty)) or np.any(target_dirty <= 0):
        raise NoSolutionError("all target prices must be positive and finite")
    n = len(target_dirty)
    lo = -pm.m * (1 - 1e-9)
    hi = np.ones(n)
    for _ in range(40):
        too_high = _price_and_deriv(pm, hi)[0] > target_dirty
        if not too_high.any():
            break
        hi = np.where(too_high, hi * 2.0, hi)
    else:
        raise NoSolutionError("some target prices unreachable")
    y = np.clip(initial_guesses(pm, target_dirty), lo + 1e-6, hi)
    done = np.zeros(n, bool)
    for _ in range(MAX_ITER):
        p, dp = _price_and_deriv(pm, y)
        f = np.where(np.isfinite(p), p - target_dirty, np.inf)
        exact = np.abs(f) <= 1e-15 * target_dirty     # see solver.solve_yield
        done |= exact
        lo = np.where(f > 0, y, lo)
        hi = np.where(f > 0, hi, y)
        with np.errstate(divide="ignore", invalid="ignore"):
            newton = y - f / dp
        ok = np.isfinite(newton) & (newton > lo) & (newton < hi)
        y_new = np.where(ok, newton, 0.5 * (lo + hi))
        conv = (np.abs(y_new - y) < TOL * np.maximum(1.0, np.abs(y))) | (hi - lo < TOL)
        y = np.where(done, y, y_new)
        done |= conv
        if done.all():
            return y
    raise NoSolutionError("batch solver did not converge for all bonds")
