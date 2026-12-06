"""JSON input/output. Parsing is strict: unknown fields are rejected, not ignored."""
from __future__ import annotations

import json
import math
from dataclasses import asdict, fields
from datetime import date
from pathlib import Path
from typing import Any

from .errors import ValidationError
from .liquidity import LiquidityParams
from .models import TermSheet

_TS_FIELDS = {f.name for f in fields(TermSheet)}


def _d(s: str) -> date:
    try:
        return date.fromisoformat(s)
    except (TypeError, ValueError) as e:
        raise ValidationError(f"invalid ISO date {s!r}") from e


def parse_bond(raw: dict[str, Any], holidays: tuple[date, ...]) -> tuple[TermSheet, dict[str, float]]:
    raw = dict(raw)
    quote = raw.pop("quote", None)
    if not isinstance(quote, dict) or len(quote) != 1 or not ({"clean", "yield"} & quote.keys()):
        raise ValidationError(f"{raw.get('bond_id')}: quote must be exactly one of clean|yield")
    unknown = set(raw) - _TS_FIELDS
    if unknown:
        raise ValidationError(f"{raw.get('bond_id')}: unknown fields {sorted(unknown)}")
    raw["issue_date"] = _d(raw["issue_date"])
    raw["maturity_date"] = _d(raw["maturity_date"])
    raw["holidays"] = holidays
    return TermSheet(**raw), quote


def load_book(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text())
    holidays = tuple(_d(h) for h in data.get("holidays", []))
    return {
        "settlement": _d(data["settlement"]),
        "liquidity": LiquidityParams(**data.get("liquidity", {})),
        "ticket_size": float(data.get("ticket_size", 0)),
        "bonds": [parse_bond(b, holidays) for b in data["bonds"]],
    }


def to_jsonable(obj: Any) -> Any:
    if hasattr(obj, "__dataclass_fields__"):
        return {k: to_jsonable(v) for k, v in asdict(obj).items()}
    if isinstance(obj, date):
        return obj.isoformat()
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(x) for x in obj]
    if isinstance(obj, dict):
        return {k: to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, float) and not math.isfinite(obj):
        return None  # RFC 8259 JSON has no Infinity/NaN
    return obj
