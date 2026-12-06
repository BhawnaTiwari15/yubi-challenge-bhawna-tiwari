"""Coupon schedule and cash-flow generation.

Dates are generated *backward from maturity* by whole months computed from maturity
(not by repeated stepping), so there is no day drift (31 -> 30 -> 28 ...).
Unadjusted (due) dates drive accrual and discounting; adjusted dates are payment dates.
"""
from __future__ import annotations

from datetime import date

from .calendar import BusinessCalendar
from .dates import add_months
from .daycount import DayCountContext, year_fraction
from .models import CashFlow, Period, TermSheet


def build_periods(ts: TermSheet) -> list[Period]:
    if ts.frequency == 0:
        return [Period(ts.issue_date, ts.maturity_date, is_stub=False)]
    step = 12 // ts.frequency
    dates = [ts.maturity_date]
    k = 1
    while True:
        d = add_months(ts.maturity_date, -step * k, ts.eom)
        if d <= ts.issue_date:
            regular_start = d == ts.issue_date
            break
        dates.append(d)
        k += 1
    dates.append(ts.issue_date)
    dates.reverse()  # issue, c1, c2, ..., maturity
    stub_first = not regular_start
    if stub_first and ts.first_stub == "LONG" and len(dates) > 2:
        del dates[1]  # merge short stub into the next period
    return [
        Period(dates[i], dates[i + 1], is_stub=(i == 0 and stub_first))
        for i in range(len(dates) - 1)
    ]


def context_for(ts: TermSheet, p: Period) -> DayCountContext:
    return DayCountContext(p.start, p.end, ts.frequency, ts.maturity_date, ts.eom)


def build_cashflows(ts: TermSheet) -> list[CashFlow]:
    cal = BusinessCalendar(ts.holidays)
    periods = build_periods(ts)
    flows: list[CashFlow] = []
    for i, p in enumerate(periods):
        last = i == len(periods) - 1
        coupon = ts.face * ts.coupon_rate * year_fraction(ts.day_count, p.start, p.end, context_for(ts, p))
        principal = ts.face * ts.redemption if last else 0.0
        rule = ts.redemption_bdc if last else ts.coupon_bdc
        flows.append(CashFlow(p.end, cal.adjust(p.end, rule), coupon, principal))
    return flows


def accrued_interest(ts: TermSheet, settlement: date, periods: list[Period] | None = None) -> float:
    """Interest accrued from the start of the current period to settlement (0 on a coupon date)."""
    periods = periods or build_periods(ts)
    for p in periods:
        if p.start <= settlement < p.end:
            return ts.face * ts.coupon_rate * year_fraction(ts.day_count, p.start, settlement, context_for(ts, p))
    return 0.0
