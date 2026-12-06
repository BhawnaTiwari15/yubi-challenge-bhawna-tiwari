"""Core system invariants, checked on randomly generated (out-of-sample) bonds."""
from __future__ import annotations

import math

import numpy as np
from hypothesis import assume, given, strategies as st

from bondengine.batch import PlanMatrix, dirty_prices, solve_yields
from bondengine.pricing import analyse, dirty_price, make_plan
from bondengine.schedule import build_cashflows, build_periods
from bondengine.solver import solve_yield
from tests.conftest import bonds, yields


@given(bonds(), yields, yields)
def test_inv01_price_strictly_decreasing_in_yield(b, y1, y2):
    ts, s = b
    assume(abs(y1 - y2) > 1e-6)
    plan = make_plan(ts, s)
    lo, hi = sorted((y1, y2))
    assert dirty_price(plan, lo) > dirty_price(plan, hi)


@given(bonds(), yields)
def test_inv02_convexity_positive_and_inv11_duration_bounds(b, y):
    ts, s = b
    plan = make_plan(ts, s)
    r = analyse(plan, y)
    assert r.convexity > 0
    assert 0 < r.macaulay_years <= max(plan.periods) / plan.m + 1e-12


@given(bonds(), yields)
def test_inv03_dirty_equals_clean_plus_accrued_and_inv05_pv_identity(b, y):
    ts, s = b
    plan = make_plan(ts, s)
    r = analyse(plan, y)
    assert math.isclose(r.dirty, r.clean + r.accrued, rel_tol=1e-12, abs_tol=1e-9)
    pv = math.fsum(a * (1 + y / plan.m) ** (-n) for a, n in zip(plan.amounts, plan.periods))
    assert math.isclose(r.dirty, pv, rel_tol=1e-12)


@given(bonds(), yields)
def test_inv04_yield_price_round_trip(b, y):
    ts, s = b
    plan = make_plan(ts, s)
    p = dirty_price(plan, y)
    assume(1e-6 < p < 1e12)
    got = solve_yield(plan, p).yield_
    assert abs(got - y) < 1e-9


@given(bonds(zero_allowed=False))
def test_inv08_accrued_bounds(b):
    ts, s = b
    periods = build_periods(ts)
    flows = build_cashflows(ts)
    plan = make_plan(ts, s)
    current = next(cf for p, cf in zip(periods, flows) if p.start <= s < p.end)
    assert 0 <= plan.accrued <= current.coupon + 1e-9
    if any(p.start == s for p in periods):
        assert plan.accrued == 0.0


@given(bonds())
def test_inv09_schedule_integrity(b):
    ts, _ = b
    flows = build_cashflows(ts)
    dues = [cf.due_date for cf in flows]
    assert dues == sorted(set(dues)), "due dates strictly increasing"
    assert dues[-1] == ts.maturity_date
    assert math.isclose(sum(cf.principal for cf in flows), ts.face * ts.redemption)
    assert all(cf.coupon >= 0 for cf in flows)


@given(st.lists(bonds(), min_size=2, max_size=25), st.lists(yields, min_size=25, max_size=25))
def test_inv13_batch_matches_scalar(bs, ys):
    plans = [make_plan(ts, s) for ts, s in bs]
    y = np.array(ys[: len(plans)])
    scalar = np.array([dirty_price(p, yi) for p, yi in zip(plans, y)])
    batch = dirty_prices(PlanMatrix.from_plans(plans), y)
    np.testing.assert_allclose(batch, scalar, rtol=1e-11)
    solved = solve_yields(PlanMatrix.from_plans(plans), scalar)
    np.testing.assert_allclose(solved, y, atol=1e-9)


@given(bonds(), yields)
def test_inv13_determinism(b, y):
    ts, s = b
    assert analyse(make_plan(ts, s), y) == analyse(make_plan(ts, s), y)
