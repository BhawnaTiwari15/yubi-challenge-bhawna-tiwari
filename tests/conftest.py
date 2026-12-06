"""Shared Hypothesis strategies: random, out-of-sample term sheets (no fixtures tuned to the engine)."""
from __future__ import annotations

from datetime import date, timedelta

from hypothesis import settings, strategies as st

from bondengine.models import TermSheet

settings.register_profile("ci", max_examples=150, deadline=None, derandomize=True)
settings.load_profile("ci")

CONVENTIONS = ["30/360", "30E/360", "ACT/360", "ACT/365F", "ACT/ACT-ISDA", "ACT/ACT-ICMA", "ACT/ACT-SEBI"]


@st.composite
def bonds(draw, zero_allowed: bool = True):
    freq = draw(st.sampled_from([0, 1, 2, 4, 12] if zero_allowed else [1, 2, 4, 12]))
    issue = draw(st.dates(min_value=date(2000, 1, 1), max_value=date(2030, 12, 31)))
    tenor_days = draw(st.integers(min_value=40, max_value=40 * 365))
    maturity = issue + timedelta(days=tenor_days)
    ts = TermSheet(
        bond_id="H",
        face=draw(st.sampled_from([100.0, 1000.0, 100000.0, 1000000.0])),
        coupon_rate=0.0 if freq == 0 else draw(st.floats(min_value=0.0, max_value=0.20)),
        frequency=freq,
        issue_date=issue,
        maturity_date=maturity,
        day_count=draw(st.sampled_from(CONVENTIONS)),
        yield_convention=draw(st.sampled_from(["STREET", "XIRR"])),
        eom=draw(st.booleans()),
        first_stub=draw(st.sampled_from(["SHORT", "LONG"])),
    )
    settle = issue + timedelta(days=draw(st.integers(min_value=0, max_value=tenor_days - 1)))
    return ts, settle


yields = st.floats(min_value=-0.02, max_value=0.40, allow_nan=False)
