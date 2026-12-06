"""Adversarial inputs and boundary conditions: the engine must fail loudly, never return garbage."""
from __future__ import annotations

import json
import math
from datetime import date

import numpy as np
import pytest

from bondengine.batch import PlanMatrix, solve_yields
from bondengine.errors import NoSolutionError, ValidationError
from bondengine.io import load_book
from bondengine.liquidity import LiquidityParams, executable_quote
from bondengine.models import TermSheet
from bondengine.pricing import dirty_price, make_plan
from bondengine.solver import price_from_clean, solve_yield


def ts(**kw):
    base = dict(bond_id="E", face=100.0, coupon_rate=0.05, frequency=2, issue_date=date(2020, 1, 1),
                maturity_date=date(2030, 1, 1), day_count="ACT/ACT-ICMA")
    base.update(kw)
    return TermSheet(**base)


@pytest.mark.parametrize("bad", [
    dict(face=-1), dict(face=float("nan")), dict(coupon_rate=float("inf")), dict(coupon_rate=-0.01),
    dict(frequency=3), dict(day_count="ACT/999"), dict(maturity_date=date(2019, 1, 1)),
    dict(coupon_bdc="NEAREST"), dict(frequency=0, coupon_rate=0.05), dict(first_stub="MIDDLE"),
])
def test_invalid_term_sheets_rejected(bad):
    with pytest.raises(ValidationError):
        ts(**bad)


@pytest.mark.parametrize("settle", [date(2019, 12, 31), date(2030, 1, 1), date(2031, 1, 1)])
def test_settlement_outside_bond_life_rejected(settle):
    with pytest.raises(ValidationError):
        make_plan(ts(), settle)


@pytest.mark.parametrize("y", [float("nan"), float("inf"), -2.0, -5.0])
def test_invalid_yields_rejected(y):
    with pytest.raises(ValidationError):
        dirty_price(make_plan(ts(), date(2024, 1, 1)), y)


@pytest.mark.parametrize("p", [0.0, -5.0, float("nan"), float("inf")])
def test_unreachable_prices_raise_typed_error(p):
    with pytest.raises(NoSolutionError):
        solve_yield(make_plan(ts(), date(2024, 1, 1)), p)


@pytest.mark.parametrize("clean", [1.0, 5.0, 22.5, 250.0, 400.0])
def test_extreme_prices_converge(clean):
    # Deep discount (~40%+ yields) and deep premium (negative yields): Newton alone overshoots here.
    r = price_from_clean(ts(maturity_date=date(2049, 1, 1), coupon_rate=0.005), date(2024, 3, 7), clean)
    assert r.clean_per_100 == pytest.approx(clean, rel=1e-10)


def test_one_day_to_maturity():
    r = price_from_clean(ts(), date(2029, 12, 31), 100.0)
    assert math.isfinite(r.yield_)


def test_settlement_on_issue_date_and_feb29_maturity():
    b = ts(issue_date=date(2020, 2, 29), maturity_date=date(2028, 2, 29), day_count="ACT/ACT-SEBI")
    r = price_from_clean(b, date(2020, 2, 29), 99.0)
    assert r.accrued == 0.0


def test_negative_size_liquidity_rejected():
    with pytest.raises(ValidationError):
        executable_quote(100, -1, LiquidityParams())
    with pytest.raises(ValidationError):
        LiquidityParams(adv=0)


def test_io_rejects_unknown_fields_and_ambiguous_quotes(tmp_path):
    good = {"bond_id": "X", "face": 100, "coupon_rate": 0.05, "frequency": 2, "issue_date": "2020-01-01",
            "maturity_date": "2030-01-01", "day_count": "30/360"}
    for bond in ({**good, "quote": {"clean": 99, "yield": 0.05}}, {**good, "typo_field": 1, "quote": {"clean": 99}},
                 {**good, "issue_date": "2025-02-29", "quote": {"clean": 99}}):
        f = tmp_path / "b.json"
        f.write_text(json.dumps({"settlement": "2024-01-01", "bonds": [bond]}))
        with pytest.raises(ValidationError):
            load_book(f)


def test_stress_batch_100k_bonds_no_failures():
    rng = np.random.default_rng(7)
    plans = []
    for i in range(400):
        freq = int(rng.choice([1, 2, 4, 12]))
        plans.append(make_plan(ts(bond_id=str(i), frequency=freq, coupon_rate=float(rng.uniform(0, 0.15)),
                                  maturity_date=date(2030 + int(rng.integers(0, 30)), 1, 1)), date(2024, 5, 17)))
    pm = PlanMatrix.from_plans(plans * 250)  # 100,000 bonds
    targets = np.array([sum(p.amounts) * 0.8 for p in plans * 250])
    y = solve_yields(pm, targets)
    assert np.isfinite(y).all()


def test_regression_exact_initial_guess_does_not_stall():
    """Found by Hypothesis: a perfect initial guess (f == 0) used to trigger bisection
    towards the -m pole and exhaust MAX_ITER. Zero-coupon-rate monthly bond reproduces it."""
    b = ts(coupon_rate=0.0, frequency=12, issue_date=date(2000, 1, 2), maturity_date=date(2021, 9, 30),
           day_count="30/360", eom=False)
    plan = make_plan(b, date(2005, 6, 1))
    for y in (0.0, 0.03, 0.12):
        assert solve_yield(plan, dirty_price(plan, y)).yield_ == pytest.approx(y, abs=1e-10)
