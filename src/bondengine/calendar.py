"""Business-day calendar and adjustment rules.

SEBI (Oct 2013): coupon on a holiday -> next working day (FOLLOWING);
redemption on a holiday -> previous working day (PRECEDING).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Iterable


class BusinessCalendar:
    def __init__(self, holidays: Iterable[date] = (), weekend: tuple[int, ...] = (5, 6)) -> None:
        self._holidays = frozenset(holidays)
        self._weekend = weekend

    def is_business_day(self, d: date) -> bool:
        return d.weekday() not in self._weekend and d not in self._holidays

    def _roll(self, d: date, step: int) -> date:
        while not self.is_business_day(d):
            d += timedelta(days=step)
        return d

    def adjust(self, d: date, rule: str) -> date:
        if rule == "UNADJUSTED":
            return d
        if rule == "FOLLOWING":
            return self._roll(d, 1)
        if rule == "PRECEDING":
            return self._roll(d, -1)
        if rule == "MODIFIED_FOLLOWING":
            f = self._roll(d, 1)
            return f if f.month == d.month else self._roll(d, -1)
        raise ValueError(f"unknown business-day rule {rule!r}")


BDC_RULES = ("UNADJUSTED", "FOLLOWING", "PRECEDING", "MODIFIED_FOLLOWING")
