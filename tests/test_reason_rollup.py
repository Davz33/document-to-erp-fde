"""Clerk-facing exception reason rollup on demo summary and inbox HTML."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from document_to_erp.agent.loop import run_engagement
from document_to_erp.demo_json import demo_reconcile_payload
from document_to_erp.demo_report import (
    clerk_summary,
    exception_reason_counts,
    render_inbox_html,
)
from document_to_erp.erp.store import MockErpStore
from document_to_erp.evals.harness import seed_erp_dir
from document_to_erp.exception_codes import code_for_reason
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


def test_exception_reason_counts_match_fixtures() -> None:
    results = _golden_results()
    counts = exception_reason_counts(results)
    assert counts["amount_out_of_tolerance"] >= 1
    assert counts["payment_hold"] >= 1
    assert sum(counts.values()) == sum(1 for r in results if r.exception is not None)


def test_clerk_summary_includes_rollup() -> None:
    text = clerk_summary(_golden_results())
    assert "Exception reason rollup:" in text
    assert "amount_out_of_tolerance:" in text


def test_inbox_html_includes_reason_rollup_section() -> None:
    html = render_inbox_html(_golden_results())
    assert 'class="reason-rollup"' in html
    assert "Counts by reason" in html
    assert f">{code_for_reason('amount_out_of_tolerance')}<" in html


def test_demo_json_reason_rollup_key() -> None:
    payload = demo_reconcile_payload(_golden_results())
    rollup = payload["reason_rollup"]
    assert isinstance(rollup, dict)
    assert rollup.get("unknown_vendor", 0) >= 1