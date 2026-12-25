"""Parked-row CSV and inbox filter markup."""

from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from document_to_erp.agent.loop import run_engagement
from document_to_erp.demo_report import render_inbox_html
from document_to_erp.erp.store import MockErpStore
from document_to_erp.evals.harness import seed_erp_dir
from document_to_erp.exception_export import parked_rows, write_exceptions_csv
from document_to_erp.ingest.loader import load_invoice
from document_to_erp.paths import ERP_DIR, FIXTURES_DIR, GOLDEN_PATH, REPO_ROOT


def _demo_results():
    import json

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


def test_parked_csv_skips_posted_rows(tmp_path: Path) -> None:
    results = _demo_results()
    path = write_exceptions_csv(results, tmp_path / "exceptions.csv")
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    parked = parked_rows(results)
    assert rows
    assert len(rows) == len(parked)
    assert all(row["status"] != "posted" for row in rows)
    assert {row["invoice_id"] for row in rows} == {
        result.extracted.invoice_number
        for result in results
        if result.exception is not None and result.extracted is not None
    }


def test_inbox_html_has_status_filters() -> None:
    html = render_inbox_html(_demo_results())
    assert 'id="filter-held"' in html
    assert 'id="filter-exception"' in html
    assert "exceptions.csv" in html
    assert "PO remaining qty" in html


def test_demo_cli_writes_exceptions_csv(tmp_path: Path) -> None:
    out = tmp_path / "exceptions.csv"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "document_to_erp",
            "demo",
            "--export-exceptions",
            str(out),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert out.is_file()
    assert "exceptions csv:" in proc.stdout
