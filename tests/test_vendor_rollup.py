"""Vendor latency rollup on the clerk summary, inbox, and demo JSON."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from document_to_erp.agent.loop import run_engagement
from document_to_erp.demo_json import demo_reconcile_payload
from document_to_erp.demo_report import clerk_summary, render_inbox_html, vendor_rollups
from document_to_erp.erp.store import MockErpStore
from document_to_erp.evals.harness import seed_erp_dir
from document_to_erp.ingest.loader import load_invoice
from document_to_erp.paths import ERP_DIR, FIXTURES_DIR, GOLDEN_PATH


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


def test_vendor_rollups_put_slowest_first() -> None:
    rows = vendor_rollups(_golden_results())
    assert rows
    assert rows[0]["vendor"] == "Stahlring GmbH"
    assert int(rows[0]["invoices"]) >= 2
    assert float(rows[0]["latency_ms"]) >= float(rows[-1]["latency_ms"])


def test_clerk_summary_and_html_include_vendor_rollup() -> None:
    results = _golden_results()
    text = clerk_summary(results)
    html = render_inbox_html(results)
    assert "Vendor rollup:" in text
    assert "Stahlring GmbH:" in text
    assert 'class="vendor-rollup"' in html
    assert "Latency by vendor" in html
    assert "Slowest vendor on this batch: Stahlring GmbH" in html


def test_demo_json_vendor_rollup_key() -> None:
    payload = demo_reconcile_payload(_golden_results())
    rows = payload["vendor_rollup"]
    assert isinstance(rows, list)
    assert rows[0]["vendor"] == "Stahlring GmbH"
