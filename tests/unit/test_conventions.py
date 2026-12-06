"""Known-answer tests: SEBI circular examples, textbook day counts, par and pull-to-par."""
from __future__ import annotations

import math
from datetime import date

import pytest

from bondengine.daycount import DayCountContext, year_fraction
from bondengine.liquidity import LiquidityParams, executable_quote
from bondengine.models import TermSheet
from bondengine.pricing import price_from_yield
from bondengine.schedule import build_cashflows, build_periods
from bondengine.solver import price_from_clean


def ts(**kw):
    base = dict(bond_id="T", face=100.0, coupon_rate=0.06, frequency=2, issue_date=date(2020, 3, 15),
                maturity_date=date(2030, 3, 15), day_count="ACT/ACT-ICMA")
    base.update(kw)
    return TermSheet(**base)


# --- SEBI circular CIR/IMD/DF/18/2013 worked example -------------------------------
def test_sebi_2013_example_coupon_and_holiday_shift():
    b = ts(face=1_000_000, coupon_rate=0.0895, frequency=1, issue_date=date(2013, 11, 13),
           maturity_date=date(2018, 11, 13), day_count="ACT/ACT-SEBI", yield_convention="XIRR")
    flows = build_cashflows(b)
    assert [cf.coupon for cf in flows] == pytest.approx([89_500.0] * 5, abs=1e-6)
    # 13 Nov 2016 is a Sunday -> paid Monday 14 Nov 2016; accrual/discounting stay on the 13th.
    assert flows[2].due_date == date(2016, 11, 13) and flows[2].pay_date == date(2016, 11, 14)


# --- SEBI Nov 2016 clarification: 366 for the whole leap year, both half-years -----
def test_sebi_2016_leap_year_366_in_both_half_years():
    b = ts(coupon_rate=0.08, issue_date=date(2016, 1, 1), maturity_date=date(2018, 1, 1), day_count="ACT/ACT-SEBI")
    c = build_cashflows(b)
    assert c[0].coupon == pytest.approx(100 * 0.08 * 182 / 366)
    assert c[1].coupon == pytest.approx(100 * 0.08 * 184 / 366)
    assert c[2].coupon == pytest.approx(100 * 0.08 * 181 / 365)


def test_sebi_leap_year_is_anchored_on_bond_anniversary_not_period_end():
    # Bond year Jul-2015 -> Jul-2016 contains 29 Feb 2016, so its first quarter (Jul-Oct 2015)
    # must use 366 even though no 29 Feb lies in the 12 months ending at the period end.
    ctx = DayCountContext(date(2015, 7, 1), date(2015, 10, 1), 4, date(2020, 7, 1))
    assert year_fraction("ACT/ACT-SEBI", date(2015, 7, 1), date(2015, 10, 1), ctx) == pytest.approx(92 / 366)


def test_redemption_preceding_rule():
    b = ts(frequency=1, issue_date=date(2019, 6, 1), maturity_date=date(2024, 6, 1),  # Saturday
           day_count="ACT/ACT-SEBI", redemption_bdc="PRECEDING")
    assert build_cashflows(b)[-1].pay_date == date(2024, 5, 31)


# --- Day counts -----------------------------------------------------------------------
@pytest.mark.parametrize("conv,expected", [
    ("30/360", 0.5), ("30E/360", 0.5), ("ACT/360", 184 / 360), ("ACT/365F", 184 / 365),
    ("ACT/ACT-ISDA", 184 / 365),
])
def test_day_count_known_values(conv, expected):
    assert year_fraction(conv, date(2023, 7, 1), date(2024, 1, 1)) == pytest.approx(expected)


def test_30_360_month_end_rules():
    assert year_fraction("30/360", date(2024, 1, 31), date(2024, 3, 31)) == pytest.approx(60 / 360)
    assert year_fraction("30E/360", date(2024, 1, 30), date(2024, 3, 31)) == pytest.approx(60 / 360)


def test_isda_splits_leap_year():
    assert year_fraction("ACT/ACT-ISDA", date(2023, 12, 1), date(2024, 2, 1)) == pytest.approx(31 / 365 + 31 / 366)


def test_icma_regular_period_is_exactly_one_over_freq():
    b = ts()
    p = build_periods(b)[3]
    ctx = DayCountContext(p.start, p.end, 2, b.maturity_date)
    assert year_fraction("ACT/ACT-ICMA", p.start, p.end, ctx) == 0.5


def test_long_first_stub_coupon_exceeds_regular():
    b = ts(issue_date=date(2020, 1, 15), first_stub="LONG")
    periods = build_periods(b)
    assert periods[0].is_stub and periods[0].start == date(2020, 1, 15) and periods[0].end == date(2020, 9, 15)
    assert build_cashflows(b)[0].coupon > 3.0


def test_eom_rule_keeps_month_end():
    b = ts(issue_date=date(2024, 2, 29), maturity_date=date(2028, 8, 31), day_count="ACT/ACT-SEBI")
    ends = [p.end for p in build_periods(b)]
    assert date(2027, 2, 28) in ends and date(2025, 8, 31) in ends


# --- Pricing anchors ------------------------------------------------------------------
def test_par_bond_prices_at_100_on_coupon_date():
    r = price_from_yield(ts(), date(2022, 3, 15), 0.06)
    assert r.clean_per_100 == pytest.approx(100.0, abs=1e-10)
    assert r.accrued == 0.0


def test_pull_to_par():
    b = ts()
    near = price_from_yield(b, date(2030, 3, 14), 0.15)
    assert near.clean_per_100 == pytest.approx(100.0, abs=0.05)


def test_zero_coupon_macaulay_equals_time_to_maturity():
    b = ts(coupon_rate=0.0, frequency=0, day_count="ACT/365F", maturity_date=date(2025, 3, 15))
    r = price_from_yield(b, date(2022, 3, 15), 0.07)
    assert r.macaulay_years == pytest.approx((date(2025, 3, 15) - date(2022, 3, 15)).days / 365)


def test_clean_price_round_trip_and_risk_consistency():
    b = ts()
    r = price_from_clean(b, date(2023, 5, 2), 95.0)
    assert r.clean_per_100 == pytest.approx(95.0, abs=1e-9)
    up = price_from_yield(b, date(2023, 5, 2), r.yield_ + 1e-5)
    dn = price_from_yield(b, date(2023, 5, 2), r.yield_ - 1e-5)
    fd_dur = (dn.dirty - up.dirty) / (2e-5 * r.dirty)
    assert fd_dur == pytest.approx(r.modified_duration, rel=1e-6)
    fd_conv = (up.dirty + dn.dirty - 2 * r.dirty) / (1e-10 * r.dirty)
    assert fd_conv == pytest.approx(r.convexity, rel=1e-3)


# --- Liquidity (price elasticity of demand) -------------------------------------------
def test_liquidity_monotone_and_zero_size_is_mid_plus_spread():
    lp = LiquidityParams()
    q0 = executable_quote(100.0, 0, lp)
    assert q0.ask - 100 == pytest.approx(lp.half_spread) and math.isinf(q0.demand_elasticity)
    sizes = [1e5, 1e6, 1e7, 1e8]
    asks = [executable_quote(100.0, s, lp).ask for s in sizes]
    bids = [executable_quote(100.0, s, lp).bid for s in sizes]
    assert asks == sorted(asks) and bids == sorted(bids, reverse=True)


def test_demand_elasticity_matches_numerical_derivative():
    lp = LiquidityParams()
    q, h = 1e7, 1.0
    p0, p1 = executable_quote(100, q, lp).ask, executable_quote(100, q + h, lp).ask
    numeric = (h / (p1 - p0)) * p0 / q
    assert executable_quote(100, q, lp).demand_elasticity == pytest.approx(numeric, rel=1e-5)
