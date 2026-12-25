"""Open PO remaining quantity rollup on the clerk desk and demo JSON."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from document_to_erp.agent.loop import run_engagement
from document_to_erp.demo_json import demo_reconcile_payload
from document_to_erp.demo_report import clerk_summary, render_inbox_html
from document_to_erp.erp.store import MockErpStore
from document_to_erp.evals.harness import seed_erp_dir
from document_to_erp.ingest.loader import load_invoice
from document_to_erp.paths import ERP_DIR, FIXTURES_DIR, GOLDEN_PATH
from document_to_erp.approval_queue_aging import (
    approval_queue_aging_rows,
    approval_queue_bucket_counts,
)
from document_to_erp.po_remaining_rollup import (
    batch_remaining_qty_total,
    format_qty,
    po_remaining_rows,
)


def _golden_results():
    raw = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    paths = []
    for case in raw:
        rel = Path(str(case["invoice"]))
        path = rel if rel.is_absolute() else FIXTURES_DIR / rel
        if path.exists():
            paths.append(path)
    with TemporaryDirectory() as tmp:
        erp = MockErpStore(seed_erp_dir(ERP_DIR, Path(tmp) / "erp"))
        return [run_engagement(load_invoice(path), erp) for path in paths]


def test_format_qty_avoids_scientific_notation() -> None:
    assert format_qty(Decimal("10.00")) == "10"
    assert format_qty(Decimal("4.50")) == "4.5"


def test_po_remaining_puts_tightest_qty_first() -> None:
    rows = po_remaining_rows(_golden_results())
    assert rows
    qtys = [
        Decimal(row.remaining_qty) for row in rows if row.remaining_qty is not None
    ]
    assert qtys
    assert qtys[0] <= qtys[-1]
    assert sum(row.invoices for row in rows) == 7


def test_clerk_html_and_json_include_po_remaining() -> None:
    results = _golden_results()
    text = clerk_summary(results)
    html = render_inbox_html(results)
    payload = demo_reconcile_payload(results)
    total = format_qty(batch_remaining_qty_total(results))
    assert "PO remaining qty rollup:" in text
    assert f"batch remaining qty total: {total}" in text
    assert 'class="po-remaining"' in html
    assert "Remaining by PO" in html
    assert "PO remaining qty" in html
    assert payload["po_remaining_rollup"]
    assert payload["po_remaining_qty_total"] == total
    assert payload["po_remaining_rollup"][0]["po_number"] == po_remaining_rows(results)[0].po_number


def test_approval_queue_aging_on_inbox() -> None:
    results = _golden_results()
    assert len(approval_queue_aging_rows(results)) == 1
    assert sum(approval_queue_bucket_counts(results).values()) == 1
    payload = demo_reconcile_payload(results)
    assert payload["approval_queue_aging"]
    assert 'class="approval-queue-aging"' in render_inbox_html(results)
