"""Public award rows keep quantity on the PO when only the amount moves."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from document_to_erp.bench.engine import AMOUNT_BAND, POSTED, QTY_OVER, classify_line

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "fetch_public_data", ROOT / "scripts" / "fetch_public_data.py"
)
assert SPEC and SPEC.loader
fetch_public_data = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fetch_public_data)


def test_amount_gap_does_not_raise_invoice_qty() -> None:
    saw_amount_gap = False
    saw_qty_over = False
    saw_posted = False
    for index in range(200):
        line = fetch_public_data.row_from_award(
            {"Award ID": f"AWD-{index}", "Recipient Name": "Yard Ltd", "Award Amount": 1200},
            index,
        )
        parts = line.split("\t")
        remaining = int(parts[5])
        inv_qty = int(parts[6])
        amount_delta = int(parts[11])
        code = classify_line(line)
        if amount_delta and inv_qty == remaining:
            saw_amount_gap = True
            assert code != QTY_OVER
        if inv_qty > remaining:
            saw_qty_over = True
            assert code == QTY_OVER
        if code == POSTED:
            saw_posted = True
        if 0 < amount_delta <= 50 and inv_qty == remaining:
            assert code != QTY_OVER
        if amount_delta > 50 and inv_qty == remaining:
            assert code != QTY_OVER
    assert saw_amount_gap
    assert saw_qty_over
    assert saw_posted
