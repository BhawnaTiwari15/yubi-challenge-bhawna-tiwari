"""Day-count conventions (strategy pattern + registry).

Every convention answers one question: what fraction of a year lies between start and end?
Conventions that depend on the coupon schedule (ICMA, SEBI) receive a DayCountContext.
Adding a convention live = one function + one REGISTRY line.
"""
from __future__ import annotations

import calendar as _cal
from dataclasses import dataclass
from datetime import date
from typing import Callable

from .dates import add_months, contains_feb29


@dataclass(frozen=True)
class DayCountContext:
    period_start: date       # actual accrual period containing [start, end]
    period_end: date
    frequency: int           # coupons per year (0 => treat as annual)
    maturity: date           # anchor for SEBI anniversary years and ICMA notional periods
    eom: bool = True


def _days(a: date, b: date) -> int:
    return (b - a).days


def thirty_360_bond(start: date, end: date, ctx: DayCountContext | None = None) -> float:
    """30/360 Bond Basis (ISDA 2006 s4.16(f)). Used for Indian G-Secs."""
    d1, d2 = start.day, end.day
    if d1 == 31:
        d1 = 30
    if d2 == 31 and d1 == 30:
        d2 = 30
    return (360 * (end.year - start.year) + 30 * (end.month - start.month) + (d2 - d1)) / 360.0


def thirty_e_360(start: date, end: date, ctx: DayCountContext | None = None) -> float:
    """30E/360 (Eurobond basis)."""
    d1, d2 = min(start.day, 30), min(end.day, 30)
    return (360 * (end.year - start.year) + 30 * (end.month - start.month) + (d2 - d1)) / 360.0


def act_360(start: date, end: date, ctx: DayCountContext | None = None) -> float:
    return _days(start, end) / 360.0


def act_365f(start: date, end: date, ctx: DayCountContext | None = None) -> float:
    return _days(start, end) / 365.0


def act_act_isda(start: date, end: date, ctx: DayCountContext | None = None) -> float:
    """Split the interval by calendar year; each piece over 365 or 366."""
    if end <= start:
        return 0.0
    total, cur = 0.0, start
    while cur.year < end.year:
        nxt = date(cur.year + 1, 1, 1)
        total += _days(cur, nxt) / (366.0 if _cal.isleap(cur.year) else 365.0)
        cur = nxt
    return total + _days(cur, end) / (366.0 if _cal.isleap(end.year) else 365.0)


def act_act_icma(start: date, end: date, ctx: DayCountContext | None = None) -> float:
    """ACT/ACT ICMA (ISMA-99). Regular period: days / (freq * days_in_period).

    Stub periods are measured against notional regular periods rolled back from
    the period end, so a long first stub correctly counts as > 1/freq.
    """
    if ctx is None:
        raise ValueError("ACT/ACT ICMA requires a DayCountContext")
    if end <= start:
        return 0.0
    freq = ctx.frequency or 1
    step = 12 // freq
    total = 0.0
    n_end = ctx.period_end
    n_start = add_months(n_end, -step, ctx.eom)
    k = 1
    # Walk notional periods backwards until they cover the accrual start.
    while True:
        lo, hi = max(start, n_start), min(end, n_end)
        if hi > lo:
            total += _days(lo, hi) / (freq * _days(n_start, n_end))
        if n_start <= start:
            break
        k += 1
        n_end = n_start
        n_start = add_months(ctx.period_end, -step * k, ctx.eom)
    return total


def sebi_anniversary_year(d: date, maturity: date) -> tuple[date, date]:
    """Return the bond's anniversary year (A-1y, A] that contains date d.

    SEBI (Nov 2016) applies the 366 denominator to the *whole one-year period* of the
    bond, so years are anchored on maturity anniversaries, not calendar years or the
    coupon period end.
    """
    k = 0
    anniv = maturity
    while True:
        prev = add_months(maturity, -12 * (k + 1))
        if prev < d <= anniv:
            return prev, anniv
        if d > anniv:  # d after maturity: roll forward (only for robustness)
            k -= 1
        else:
            k += 1
        anniv = add_months(maturity, -12 * k)


def act_act_sebi(start: date, end: date, ctx: DayCountContext | None = None) -> float:
    """ACT/ACT per SEBI circulars (2007, Oct 2013, Nov 2016) for Indian corporate bonds.

    fraction = actual days / D, where D = 366 if 29 Feb falls inside the bond's
    anniversary year containing the accrual period, else 365.
    """
    if ctx is None:
        raise ValueError("ACT/ACT SEBI requires a DayCountContext")
    if end <= start:
        return 0.0
    y0, y1 = sebi_anniversary_year(ctx.period_end, ctx.maturity)
    denom = 366.0 if contains_feb29(y0, y1) else 365.0
    return _days(start, end) / denom


DayCounter = Callable[[date, date, "DayCountContext | None"], float]

REGISTRY: dict[str, DayCounter] = {
    "30/360": thirty_360_bond,
    "30E/360": thirty_e_360,
    "ACT/360": act_360,
    "ACT/365F": act_365f,
    "ACT/ACT-ISDA": act_act_isda,
    "ACT/ACT-ICMA": act_act_icma,
    "ACT/ACT-SEBI": act_act_sebi,
}


def year_fraction(convention: str, start: date, end: date, ctx: DayCountContext | None = None) -> float:
    return REGISTRY[convention](start, end, ctx)
