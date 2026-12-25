"""Synthetic Alpenwerk-shaped match rows. Fictional vendors only."""

from __future__ import annotations

from pathlib import Path
from random import Random

# Mix: most should post; the rest cover exception codes.
WEIGHTS = (
    ("posted", 55),
    ("unknown_vendor", 8),
    ("missing_po", 6),
    ("po_closed", 5),
    ("vendor_mismatch", 5),
    ("currency_mismatch", 4),
    ("qty_over_remaining", 7),
    ("total_mismatch", 7),
    ("duplicate_invoice", 3),
    ("duplicate_window", 3),
    ("amount_out_of_tolerance", 4),
    ("date_out_of_tolerance", 3),
    ("payment_hold", 3),
    ("posted_variance", 3),
)


def _pick(rng: Random) -> str:
    total = sum(w for _, w in WEIGHTS)
    roll = rng.randrange(total)
    acc = 0
    for name, weight in WEIGHTS:
        acc += weight
        if roll < acc:
            return name
    return "posted"


def row_for(kind: str, rng: Random) -> tuple[str, list[int]]:
    remaining = rng.randint(1, 40)
    inv_qty = remaining
    po_total = rng.randint(100, 50_000) * 100
    inv_total = po_total
    vendor_found, po_found, po_open, currency_ok, vendor_po_ok, duplicate = 1, 1, 1, 1, 1, 0
    dup_window = 0
    date_delta = 0
    amount_tol = 0
    date_tol = 0
    hold_above = 0
    if kind == "unknown_vendor":
        vendor_found = 0
    elif kind == "missing_po":
        po_found = 0
    elif kind == "po_closed":
        po_open = 0
    elif kind == "vendor_mismatch":
        vendor_po_ok = 0
    elif kind == "currency_mismatch":
        currency_ok = 0
    elif kind == "qty_over_remaining":
        inv_qty = remaining + rng.randint(1, 12)
    elif kind == "total_mismatch":
        inv_total = po_total + rng.randint(1, 500) * 100
    elif kind == "duplicate_invoice":
        duplicate = 1
    elif kind == "duplicate_window":
        dup_window = 1
    elif kind == "amount_out_of_tolerance":
        inv_total = po_total + rng.randint(2, 40) * 100
        amount_tol = 50
    elif kind == "date_out_of_tolerance":
        date_delta = rng.randint(8, 40)
        date_tol = 7
        amount_tol = 50
    elif kind == "payment_hold":
        amount_tol = 500
        inv_total = po_total + rng.randint(2, 4) * 100
        hold_above = 50
    elif kind == "posted_variance":
        amount_tol = 500
        inv_total = po_total + 40
        hold_above = 80
    fields = [
        vendor_found,
        po_found,
        po_open,
        currency_ok,
        vendor_po_ok,
        remaining,
        inv_qty,
        po_total,
        inv_total,
        duplicate,
        dup_window,
        abs(po_total - inv_total),
        date_delta,
        amount_tol,
        date_tol,
        hold_above,
        rng.randint(100, 104),
        rng.randint(1, 400),
    ]
    return kind, fields


def write_dataset(path: Path, n: int, seed: int = 20261220) -> dict[str, int]:
    rng = Random(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    expected: dict[str, int] = {}
    lines: list[str] = []
    for _ in range(n):
        kind = _pick(rng)
        expected[kind] = expected.get(kind, 0) + 1
        _, fields = row_for(kind, rng)
        lines.append("\t".join(str(x) for x in fields))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return expected
