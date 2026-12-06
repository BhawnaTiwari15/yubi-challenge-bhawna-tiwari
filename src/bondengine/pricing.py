"""Yield <-> price, accrued interest and risk measures.

Model: dirty = sum_i CF_i * (1 + y/m)^(-n_i)
  STREET : m = coupon frequency, n_i = w + i, w = remaining fraction of the current
           coupon period measured ACT/ACT ICMA (handles stubs). Market standard.
  XIRR   : m = 1, n_i = days(settlement, due_i) / 365. Indian retail / RFQ convention.
  Zero-coupon bonds use m = 1, n = days/365 under both conventions.
Discounting uses *due* (unadjusted) dates, per SEBI RFQ circular (May 2025).
The schedule-dependent part is precomputed once into a DiscountPlan, so repricing on
new market data is a tight loop over two small arrays (and vectorises in batch.py).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

from .daycount import act_act_icma
from .errors import ValidationError
from .models import PricingResult, TermSheet
from .schedule import accrued_interest, build_cashflows, build_periods, context_for


@dataclass(frozen=True)
class DiscountPlan:
    bond_id: str
    settlement: date
    amounts: tuple[float, ...]
    periods: tuple[float, ...]    # n_i, in compounding periods
    m: int                        # compounding frequency per year
    accrued: float
    face: float


def make_plan(ts: TermSheet, settlement: date) -> DiscountPlan:
    if not (ts.issue_date <= settlement < ts.maturity_date):
        raise ValidationError(f"{ts.bond_id}: settlement {settlement} outside [issue, maturity)")
    periods = build_periods(ts)
    flows = build_cashflows(ts)
    live = [(p, cf) for p, cf in zip(periods, flows) if cf.due_date > settlement]
    use_periodic = ts.yield_convention == "STREET" and ts.frequency > 0
    if use_periodic:
        m = ts.frequency
        p0 = live[0][0]
        w = m * act_act_icma(max(settlement, p0.start), p0.end, context_for(ts, p0))
        n = []
        acc = w
        for j, (p, _) in enumerate(live):
            if j > 0:
                acc += m * act_act_icma(p.start, p.end, context_for(ts, p))
            n.append(acc)
    else:
        m = 1
        n = [(cf.due_date - settlement).days / 365.0 for _, cf in live]
    return DiscountPlan(
        bond_id=ts.bond_id,
        settlement=settlement,
        amounts=tuple(cf.amount for _, cf in live),
        periods=tuple(n),
        m=m,
        accrued=accrued_interest(ts, settlement, periods),
        face=ts.face,
    )


def _check_yield(y: float, m: int) -> None:
    if not math.isfinite(y) or 1.0 + y / m <= 0.0:
        raise ValidationError(f"yield {y!r} invalid: need finite y > -{m}")


def dirty_price(plan: DiscountPlan, y: float) -> float:
    _check_yield(y, plan.m)
    base = 1.0 + y / plan.m
    return math.fsum(a * base ** (-n) for a, n in zip(plan.amounts, plan.periods))


def dirty_and_derivative(plan: DiscountPlan, y: float) -> tuple[float, float]:
    """Price and analytic dP/dy in one pass (used by the Newton solver)."""
    base = 1.0 + y / plan.m
    p, dp = 0.0, 0.0
    for a, n in zip(plan.amounts, plan.periods):
        df = base ** (-n)
        p += a * df
        dp -= a * n / plan.m * df / base
    return p, dp


def analyse(plan: DiscountPlan, y: float, iterations: int = 0) -> PricingResult:
    _check_yield(y, plan.m)
    m, base = plan.m, 1.0 + y / plan.m
    dfs = [base ** (-n) for n in plan.periods]
    pv = [a * d for a, d in zip(plan.amounts, dfs)]
    dirty = math.fsum(pv)
    mac = math.fsum(n / m * v for n, v in zip(plan.periods, pv)) / dirty
    mod = mac / base
    conv = math.fsum(n * (n + 1) / m**2 * v for n, v in zip(plan.periods, pv)) / (dirty * base**2)
    clean = dirty - plan.accrued
    return PricingResult(
        bond_id=plan.bond_id,
        settlement=plan.settlement,
        yield_=y,
        dirty=dirty,
        accrued=plan.accrued,
        clean=clean,
        clean_per_100=100.0 * clean / plan.face,
        dirty_per_100=100.0 * dirty / plan.face,
        macaulay_years=mac,
        modified_duration=mod,
        convexity=conv,
        dv01=mod * dirty * 1e-4,
        yield_elasticity=mod * y,   # -(dP/dy)(y/P)
        solver_iterations=iterations,
    )


def price_from_yield(ts: TermSheet, settlement: date, y: float) -> PricingResult:
    return analyse(make_plan(ts, settlement), y)
