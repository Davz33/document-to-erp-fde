"""Parked-invoice aging by vendor."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from document_to_erp.agent.loop import run_engagement
from document_to_erp.demo_json import demo_reconcile_payload
from document_to_erp.demo_report import clerk_summary, render_inbox_html
from document_to_erp.erp.store import MockErpStore
from document_to_erp.evals.harness import seed_erp_dir
from document_to_erp.ingest.loader import load_invoice
from document_to_erp.paths import ERP_DIR, FIXTURES_DIR, GOLDEN_PATH
from document_to_erp.vendor_aging import parked_bucket_counts, vendor_aging_rows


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


def test_aging_skips_posted_and_sorts_oldest_vendor_first() -> None:
    rows = vendor_aging_rows(_golden_results())
    assert rows
    assert rows[0].oldest_days >= rows[-1].oldest_days
    parked = sum(row.parked_count for row in rows)
    assert parked == 6


def test_clerk_html_and_json_include_aging() -> None:
    results = _golden_results()
    text = clerk_summary(results)
    html = render_inbox_html(results)
    payload = demo_reconcile_payload(results)
    assert "Vendor aging as of 2026-12-24:" in text
    assert 'class="vendor-aging"' in html
    assert "Parked by age" in html
    assert payload["vendor_aging"]
    assert payload["aging_buckets"] == parked_bucket_counts(results)
