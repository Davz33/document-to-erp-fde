"""Search, scorecard, duplicate drill-down, terms visibility, and bench tracing."""

from __future__ import annotations

import csv
import json
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from document_to_erp.agent.loop import run_engagement
from document_to_erp.agent.payment_terms import (
    days_until_due,
    due_label,
    effective_due_date,
)
from document_to_erp.bench.engine import NAMES, classify_line
from document_to_erp.demo_json import demo_reconcile_payload
from document_to_erp.demo_report import clerk_summary, render_inbox_html
from document_to_erp.duplicate_pairs import duplicate_pairs, duplicate_pairs_lines
from document_to_erp.erp.store import MockErpStore
from document_to_erp.evals.harness import seed_erp_dir
from document_to_erp.exception_export import write_exceptions_csv
from document_to_erp.ingest.loader import load_invoice
from document_to_erp.paths import ERP_DIR, FIXTURES_DIR, GOLDEN_PATH, INVOICES_DIR
from document_to_erp.vendor_scorecard import vendor_scorecard_lines, vendor_scorecard_rows
from document_to_erp.workbench import (
    filter_inbox,
    inbox_rows,
    rows_to_csv,
    rows_to_json,
    run_golden_batch,
    workbench_summary,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
GOLDEN_TSV = REPO_ROOT / "fixtures" / "bench" / "golden.tsv"
CPP_BIN = REPO_ROOT / "cpp" / "ap_match"


def _golden_results():
    raw = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    paths = []
    for case in raw:
        rel = Path(str(case["invoice"]))
        path = rel if rel.is_absolute() else FIXTURES_DIR / rel
        if path.exists():
            paths.append(path)
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        erp = MockErpStore(seed_erp_dir(ERP_DIR, Path(tmp) / "erp"))
        return [run_engagement(load_invoice(path), erp) for path in paths]


def _duplicate_batch():
    """Post INV-1001, then run the window-duplicate INV-1008 against the same store."""
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        erp = MockErpStore(seed_erp_dir(ERP_DIR, Path(tmp) / "erp"))
        first = run_engagement(load_invoice(INVOICES_DIR / "inv-1001.json"), erp)
        second = run_engagement(load_invoice(INVOICES_DIR / "inv-1008-window.json"), erp)
        return [first, second]


# F1: workbench search + JSON export


def test_search_filters_invoice_vendor_po_and_reason() -> None:
    rows = inbox_rows()
    by_invoice = filter_inbox(rows, query="1007")
    assert [row["invoice"] for row in by_invoice] == ["INV-1007"]
    by_vendor = filter_inbox(rows, query="nordlicht")
    assert [row["invoice"] for row in by_vendor] == ["INV-1003"]
    by_po = filter_inbox(rows, query="po-4402")
    assert by_po and all(row["po"] == "PO-4402" for row in by_po)
    by_reason = filter_inbox(rows, query="payment_hold")
    assert [row["invoice"] for row in by_reason] == ["INV-1007"]
    combined = filter_inbox(rows, status="exception", query="unknown")
    assert [row["invoice"] for row in combined] == ["INV-1003"]
    assert len(filter_inbox(rows, query="   ")) == len(rows)
    assert filter_inbox(rows, query="no-such-thing") == []


def test_json_export_carries_filters_and_rows() -> None:
    rows = filter_inbox(inbox_rows(), status="held", query="1007")
    payload = json.loads(rows_to_json(rows, filters={"status": "held", "query": "1007"}))
    assert payload["count"] == 1
    assert payload["filters"]["status"] == "held"
    assert payload["rows"][0]["invoice"] == "INV-1007"
    assert payload["rows"][0]["due_date"]
    csv_text = rows_to_csv(rows)
    assert "INV-1007" in csv_text
    assert "due_date" in csv_text.splitlines()[0]


# F2: vendor scorecard


def test_vendor_scorecard_splits_clean_and_parked() -> None:
    results = _golden_results()
    rows = vendor_scorecard_rows(results)
    by_vendor = {row.vendor: row for row in rows}
    assert "Stahlring GmbH" in by_vendor
    stahlring = by_vendor["Stahlring GmbH"]
    assert stahlring.invoices == 6
    assert stahlring.posted == 1
    assert stahlring.parked == 5
    assert stahlring.clean_post_pct == 17
    assert stahlring.oldest_parked_days == 12
    assert stahlring.net_days == 30
    assert float(stahlring.parked_amount) > 0
    assert rows[0].vendor == "Stahlring GmbH"
    nordlicht = by_vendor["Nordlicht Papier AG"]
    assert nordlicht.posted == 0
    assert nordlicht.clean_post_pct == 0
    assert nordlicht.parked_amount == "250.00"


def test_scorecard_shows_on_inbox_summary_and_json() -> None:
    results = _golden_results()
    html = render_inbox_html(results)
    text = clerk_summary(results)
    payload = demo_reconcile_payload(results)
    assert 'class="vendor-scorecard"' in html
    assert "Vendor scorecard" in html
    assert "Parked value by vendor" in html
    assert "Vendor scorecard:" in text
    assert any("Stahlring GmbH" in line for line in vendor_scorecard_lines(results))
    assert any(row["vendor"] == "Stahlring GmbH" for row in payload["vendor_scorecard"])
    summary = workbench_summary()
    assert summary["vendor_scorecard"]


# F3: duplicate pair drill-down


def test_window_duplicate_names_matched_posting() -> None:
    first, second = _duplicate_batch()
    assert first.posting is not None
    assert second.exception is not None
    assert second.exception.reason == "duplicate_window"
    assert second.exception.detail is not None
    assert first.posting.posting_id in second.exception.detail
    assert "INV-1001" in second.exception.detail
    pairs = duplicate_pairs([first, second])
    assert len(pairs) == 1
    pair = pairs[0]
    assert pair.invoice == "INV-1008"
    assert pair.matched_invoice == "INV-1001"
    assert pair.posting_id == first.posting.posting_id
    assert pair.days_apart == 8
    assert pair.number_delta == 7
    assert pair.amount == "1500.00"


def test_duplicate_invoice_pair_and_inbox_section() -> None:
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        erp = MockErpStore(seed_erp_dir(ERP_DIR, Path(tmp) / "erp"))
        first = run_engagement(load_invoice(INVOICES_DIR / "inv-1001.json"), erp)
        second = run_engagement(load_invoice(INVOICES_DIR / "inv-1001.json"), erp)
    assert second.exception is not None
    assert second.exception.reason == "duplicate_invoice"
    assert second.exception.detail is not None
    assert first.posting.posting_id in second.exception.detail
    pairs = duplicate_pairs([first, second])
    assert pairs[0].reason == "duplicate_invoice"
    assert pairs[0].number_delta == 0
    empty = render_inbox_html(run_golden_batch())
    assert 'class="duplicate-pairs"' in empty
    assert "No duplicate rows in this fixture batch." in empty
    batch = _duplicate_batch()
    html = render_inbox_html(batch)
    payload = demo_reconcile_payload(batch)
    assert "INV-1008" in html
    assert "INV-1001" in html
    assert "Duplicate pairs:" in clerk_summary(batch)
    assert payload["duplicate_pairs"][0]["matched_invoice"] == "INV-1001"
    assert any("INV-1008" in line for line in duplicate_pairs_lines(batch))


def test_workbench_summary_carries_duplicate_pairs() -> None:
    assert workbench_summary()["duplicate_pairs"] == []


# F4: currency / payment-terms visibility


def test_effective_due_date_and_labels() -> None:
    assert effective_due_date("2026-12-10", None, net_days=30) == "2027-01-09"
    assert effective_due_date("2026-12-10", "2026-12-20", net_days=30) == "2026-12-20"
    assert effective_due_date(None, None, net_days=30) is None
    assert days_until_due("2027-01-09", as_of=date(2026, 12, 24)) == 16
    assert due_label(16) == "due in 16d"
    assert due_label(0) == "due today"
    assert due_label(-5) == "overdue 5d"
    assert due_label(None) == "no date"


def test_inbox_rows_and_csv_expose_terms_and_currency() -> None:
    rows = inbox_rows()
    by_invoice = {row["invoice"]: row for row in rows}
    assert by_invoice["INV-1001"]["due_date"] == "2027-01-09"
    assert by_invoice["INV-1001"]["terms"] == "net 30d"
    assert by_invoice["INV-1001"]["due_status"] == "due in 16d"
    assert by_invoice["INV-1010"]["currency"] == "EUR"
    assert "INV-1011" not in by_invoice
    html = render_inbox_html(_golden_results())
    assert "<th>Due date</th>" in html
    assert "<th>Terms</th>" in html
    assert "net 30d" in html
    assert "due in 16d" in html


def test_exception_csv_has_terms_columns(tmp_path: Path) -> None:
    path = write_exceptions_csv(_golden_results(), tmp_path / "exceptions.csv")
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows
    assert "due_date" in rows[0]
    assert "terms" in rows[0]
    assert all(row["terms"] == "net 30d" for row in rows)
    assert all(row["due_date"] for row in rows)


# F5: bench --outcome tracer in Python, C++, Rattle


def _expected_rows_for(outcome: str) -> list[str]:
    wanted = NAMES.index(outcome)
    return [
        line
        for line in GOLDEN_TSV.read_text(encoding="utf-8").splitlines()
        if line.strip() and classify_line(line) == wanted
    ]


def test_python_bench_tracer_prints_matching_rows() -> None:
    from document_to_erp.bench import cli as bench_cli

    expected = _expected_rows_for("duplicate_window")
    proc = subprocess.run(
        [sys.executable, "-m", "document_to_erp.bench.cli", "--outcome", "duplicate_window"],
        input=GOLDEN_TSV.read_bytes(),
        capture_output=True,
        check=False,
        cwd=REPO_ROOT,
    )
    assert proc.returncode == 0
    assert proc.stdout.decode("utf-8").strip().splitlines() == expected
    bad = subprocess.run(
        [sys.executable, "-m", "document_to_erp.bench.cli", "--outcome", "nope"],
        input=b"",
        capture_output=True,
        check=False,
        cwd=REPO_ROOT,
    )
    assert bad.returncode == 64
    assert "unknown outcome" in bad.stderr.decode("utf-8")


def test_cpp_bench_tracer_matches_python() -> None:
    make = shutil.which("make")
    if make is None or not (shutil.which("c++") or shutil.which("clang++")):
        pytest.skip("need make and C++ compiler")
    subprocess.run(["make", "-C", str(REPO_ROOT / "cpp")], check=True)
    for outcome in ("posted", "payment_hold", "duplicate_window"):
        proc = subprocess.run(
            [str(CPP_BIN), "--outcome", outcome],
            input=GOLDEN_TSV.read_bytes(),
            capture_output=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")
        assert proc.stdout.decode("utf-8").strip().splitlines() == _expected_rows_for(outcome)
    bad = subprocess.run(
        [str(CPP_BIN), "--outcome", "nope"],
        input=b"",
        capture_output=True,
        check=False,
    )
    assert bad.returncode == 64


def test_rattle_bench_tracer_matches_python(tmp_path: Path) -> None:
    rustc = shutil.which("rustc")
    if rustc is None:
        pytest.skip("rustc not installed")
    binary = tmp_path / "ap_match"
    built = subprocess.run(
        [rustc, "-C", "opt-level=1", "-o", str(binary), str(REPO_ROOT / "rattle/ap_match/src/main.rs")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert built.returncode == 0, built.stderr
    for outcome in ("posted", "payment_hold", "duplicate_window"):
        proc = subprocess.run(
            [str(binary), "--outcome", outcome],
            input=GOLDEN_TSV.read_bytes(),
            capture_output=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")
        assert proc.stdout.decode("utf-8").strip().splitlines() == _expected_rows_for(outcome)
    bad = subprocess.run(
        [str(binary), "--outcome", "nope"],
        input=b"",
        capture_output=True,
        check=False,
    )
    assert bad.returncode == 64
