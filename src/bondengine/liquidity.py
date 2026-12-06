"""Size-aware executable prices: the "price elasticity of demand" reading of the brief.

A mid price is not executable for every ticket size in an illiquid bond market.
We use the square-root market-impact law (widely documented empirically):

    impact(Q) = half_spread + lam * sigma * sqrt(Q / ADV)     [price points per 100]
    ask = mid + impact,  bid = mid - impact

Inverting gives demand as a function of price, so the price elasticity of demand at
size Q is closed-form:  e_d = (dQ/dP)(P/Q) = 2 * P / (lam * sigma * sqrt(Q / ADV)).
Parameters are inputs (per bond / per market regime), never fitted inside the engine.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .errors import ValidationError


@dataclass(frozen=True)
class LiquidityParams:
    half_spread: float = 0.05   # price points per 100 face
    lam: float = 0.8            # impact coefficient (dimensionless)
    sigma: float = 0.40         # daily price volatility, points per 100
    adv: float = 50_000_000.0   # average daily traded face value

    def __post_init__(self) -> None:
        for k, v in vars(self).items():
            if not math.isfinite(v) or v < 0 or (k == "adv" and v == 0):
                raise ValidationError(f"liquidity param {k} invalid: {v!r}")


@dataclass(frozen=True)
class Quote:
    size: float
    bid: float
    ask: float
    impact: float
    demand_elasticity: float


def executable_quote(mid_per_100: float, size: float, lp: LiquidityParams) -> Quote:
    if not math.isfinite(size) or size < 0:
        raise ValidationError(f"size must be >= 0, got {size!r}")
    var_impact = lp.lam * lp.sigma * math.sqrt(size / lp.adv)
    impact = lp.half_spread + var_impact
    ask = mid_per_100 + impact
    elasticity = math.inf if var_impact == 0 else 2.0 * ask / var_impact
    return Quote(size, mid_per_100 - impact, ask, impact, elasticity)
