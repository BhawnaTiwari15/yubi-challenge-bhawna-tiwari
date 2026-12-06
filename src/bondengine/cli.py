"""Command-line interface.

  python -m bondengine demo  [--book data/sample_book.json] [--out out/report.json]
  python -m bondengine schedule --book ... --bond INE-NBFC-2029
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from rich import box
from rich.console import Console
from rich.table import Table

from .errors import BondEngineError
from .io import load_book, to_jsonable
from .liquidity import executable_quote
from .pricing import price_from_yield
from .schedule import build_cashflows
from .solver import price_from_clean

console = Console(width=170, record=True)


def _price(ts, settlement, quote):
    if "clean" in quote:
        return price_from_clean(ts, settlement, float(quote["clean"]))
    return price_from_yield(ts, settlement, float(quote["yield"]))


def cmd_demo(book_path: str, out: str, svg: str | None = None) -> int:
    book = load_book(book_path)
    s, lp, size = book["settlement"], book["liquidity"], book["ticket_size"]
    t = Table(title=f"Bond book priced for settlement {s}  |  ticket size {size:,.0f}", header_style="bold cyan",
              box=box.SIMPLE_HEAD, title_style="bold")
    for col in ("Bond", "Day count", "Yield conv", "Yield", "Clean/100", "Accrued (ccy)", "Dirty/100", "ModDur", "Convexity",
                "DV01/100", "Bid", "Ask", "Demand e"):
        left = col in ("Bond", "Day count", "Yield conv")
        t.add_column(col, justify="left" if left else "right", no_wrap=left)
    report = []
    for ts, quote in book["bonds"]:
        try:
            r = _price(ts, s, quote)
        except BondEngineError as e:
            t.add_row(ts.bond_id, ts.day_count, ts.yield_convention, f"[red]ERROR: {e}[/red]", *[""] * 9)
            continue
        q = executable_quote(r.clean_per_100, size, lp)
        src = "*" if "clean" in quote else ""
        t.add_row(ts.bond_id, ts.day_count, ts.yield_convention, f"{r.yield_ * 100:.4f}%{src}",
                  f"{r.clean_per_100:.4f}", f"{r.accrued:,.2f}", f"{r.dirty_per_100:.4f}",
                  f"{r.modified_duration:.3f}", f"{r.convexity:.2f}", f"{r.dv01 / ts.face * 100:.5f}",
                  f"[green]{q.bid:.4f}[/green]", f"[red]{q.ask:.4f}[/red]", f"{q.demand_elasticity:,.0f}")
        report.append({"bond": to_jsonable(ts), "quote": quote, "result": to_jsonable(r), "executable": to_jsonable(q)})
    console.print(t)
    console.print("[dim]* yield solved from quoted clean price (safeguarded Newton). Demand e = price elasticity "
                  "of demand at ticket size (square-root impact).[/dim]")
    first_ts = book["bonds"][0][0]
    console.print(schedule_table(first_ts))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps({"settlement": s.isoformat(), "results": report}, indent=2, allow_nan=False))
    console.print(f"[bold green]JSON report written to {out}[/bold green]")
    if svg:
        Path(svg).parent.mkdir(parents=True, exist_ok=True)
        console.save_svg(svg, title="bondengine demo")
    return 0


def schedule_table(ts) -> Table:
    t = Table(title=f"Cash-flow schedule: {ts.bond_id}  |  {ts.day_count}  |  coupon {ts.coupon_bdc}, "
                    f"redemption {ts.redemption_bdc}", header_style="bold magenta", box=box.SIMPLE_HEAD,
              title_style="bold")
    for col in ("#", "Due date (accrual/discount)", "Pay date (adjusted)", "Coupon", "Principal"):
        t.add_column(col, justify="right")
    for i, cf in enumerate(build_cashflows(ts), 1):
        moved = " [yellow](moved)[/yellow]" if cf.pay_date != cf.due_date else ""
        t.add_row(str(i), cf.due_date.isoformat(), cf.pay_date.isoformat() + moved,
                  f"{cf.coupon:,.2f}", f"{cf.principal:,.2f}")
    return t


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="bondengine", description="High-precision bond pricing engine")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="price the sample book end to end")
    d.add_argument("--book", default="data/sample_book.json")
    d.add_argument("--out", default="out/report.json")
    d.add_argument("--svg", default=None, help="also save the rendered terminal output as SVG")
    sc = sub.add_parser("schedule", help="print one bond's cash-flow schedule")
    sc.add_argument("--book", default="data/sample_book.json")
    sc.add_argument("--bond", required=True)
    a = p.parse_args(argv)
    if a.cmd == "demo":
        return cmd_demo(a.book, a.out, a.svg)
    book = load_book(a.book)
    for ts, _ in book["bonds"]:
        if ts.bond_id == a.bond:
            console.print(schedule_table(ts))
            return 0
    console.print(f"[red]bond {a.bond} not found[/red]")
    return 1
