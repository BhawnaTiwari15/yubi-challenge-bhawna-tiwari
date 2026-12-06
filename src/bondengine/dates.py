"""Date arithmetic helpers (no third-party dependency)."""
from __future__ import annotations

import calendar as _cal
from datetime import date


def is_month_end(d: date) -> bool:
    return d.day == _cal.monthrange(d.year, d.month)[1]


def add_months(d: date, months: int, eom: bool = False) -> date:
    """Shift by whole months, clamping to month end (31 Jan + 1M = 28/29 Feb).

    If eom is True and d is a month end, the result is forced to month end too
    (28 Feb + 1M = 31 Mar), which is the standard end-of-month schedule rule.
    """
    total = d.year * 12 + (d.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    last = _cal.monthrange(year, month)[1]
    if eom and is_month_end(d):
        return date(year, month, last)
    return date(year, month, min(d.day, last))


def contains_feb29(start: date, end: date) -> bool:
    """True if 29 Feb lies in the half-open interval (start, end]."""
    for y in range(start.year, end.year + 1):
        if _cal.isleap(y):
            f = date(y, 2, 29)
            if start < f <= end:
                return True
    return False
