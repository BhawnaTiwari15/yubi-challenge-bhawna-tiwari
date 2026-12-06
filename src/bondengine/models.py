"""Immutable domain objects. Validation lives here so every downstream module can trust its inputs."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

from .errors import ValidationError

VALID_FREQUENCIES = (0, 1, 2, 4, 12)  # 0 = zero-coupon


@dataclass(frozen=True)
class TermSheet:
    """Static contract terms of a fixed-rate bullet bond."""

    bond_id: str
    face: float
    coupon_rate: float          # annual, decimal (0.0895 = 8.95%)
    frequency: int              # coupons per year; 0 = zero-coupon
    issue_date: date
    maturity_date: date
    day_count: str              # key in daycount.REGISTRY
    yield_convention: str = "STREET"     # STREET (periodic) | XIRR (annual, ACT/365)
    coupon_bdc: str = "FOLLOWING"         # business-day rule for coupon payment dates
    redemption_bdc: str = "FOLLOWING"     # business-day rule for redemption date
    eom: bool = True                      # end-of-month rule for schedule generation
    first_stub: str = "SHORT"             # SHORT | LONG
    redemption: float = 1.0               # redemption as fraction of face
    currency: str = "INR"
    holidays: tuple[date, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        for name in ("face", "coupon_rate", "redemption"):
            v = getattr(self, name)
            if not isinstance(v, (int, float)) or not math.isfinite(v):
                raise ValidationError(f"{self.bond_id}: {name} must be a finite number, got {v!r}")
        if self.face <= 0:
            raise ValidationError(f"{self.bond_id}: face must be > 0")
        if self.coupon_rate < 0:
            raise ValidationError(f"{self.bond_id}: coupon_rate must be >= 0")
        if self.redemption <= 0:
            raise ValidationError(f"{self.bond_id}: redemption must be > 0")
        if self.frequency not in VALID_FREQUENCIES:
            raise ValidationError(f"{self.bond_id}: frequency must be one of {VALID_FREQUENCIES}")
        if self.frequency == 0 and self.coupon_rate != 0:
            raise ValidationError(f"{self.bond_id}: zero-coupon bond must have coupon_rate 0")
        if self.maturity_date <= self.issue_date:
            raise ValidationError(f"{self.bond_id}: maturity must be after issue")
        if self.first_stub not in ("SHORT", "LONG"):
            raise ValidationError(f"{self.bond_id}: first_stub must be SHORT or LONG")
        if self.yield_convention not in ("STREET", "XIRR"):
            raise ValidationError(f"{self.bond_id}: yield_convention must be STREET or XIRR")
        # Import lazily to avoid cycles; unknown conventions fail fast at construction.
        from .calendar import BDC_RULES
        from .daycount import REGISTRY

        if self.day_count not in REGISTRY:
            raise ValidationError(f"{self.bond_id}: unknown day_count {self.day_count!r}")
        for rule in (self.coupon_bdc, self.redemption_bdc):
            if rule not in BDC_RULES:
                raise ValidationError(f"{self.bond_id}: unknown business-day rule {rule!r}")


@dataclass(frozen=True)
class Period:
    """One accrual period [start, end). is_stub marks an irregular first period."""

    start: date
    end: date
    is_stub: bool


@dataclass(frozen=True)
class CashFlow:
    due_date: date          # unadjusted: used for accrual and discounting (SEBI RFQ rule)
    pay_date: date          # business-day adjusted: when cash actually moves
    coupon: float
    principal: float

    @property
    def amount(self) -> float:
        return self.coupon + self.principal


@dataclass(frozen=True)
class PricingResult:
    bond_id: str
    settlement: date
    yield_: float
    dirty: float
    accrued: float
    clean: float
    clean_per_100: float
    dirty_per_100: float
    macaulay_years: float
    modified_duration: float
    convexity: float
    dv01: float
    yield_elasticity: float
    solver_iterations: int = 0
