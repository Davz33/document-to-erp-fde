"""Fixture invoices: post, total mismatch, unknown vendor, qty over remaining."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from document_to_erp.agent.loop import EngagementResult, run_engagement
from document_to_erp.approval_queue import hold_queue_rows, write_approval_queue
from document_to_erp.demo_report import batch_close_line, reconciliation_line
from document_to_erp.erp.store import MockErpStore
from document_to_erp.flags import live_posting_enabled
from document_to_erp.ingest.loader import load_invoice
from document_to_erp.models import ErpPosting, ExtractedInvoice, as_money


def test_matching_invoice_posts(isolated_erp, isolated_invoices) -> None:
    erp = MockErpStore(isolated_erp)
    doc = load_invoice(isolated_invoices / "inv-1001.json")
    result = run_engagement(doc, erp)

    assert result.extracted is not None
    assert result.extracted.invoice_number == "INV-1001"
    assert result.extracted.po_number == "PO-4401"
    assert result.extracted.currency == "CHF"
    assert result.posting is not None
    assert result.exception is None
    assert result.posting.po_number == "PO-4401"
    assert result.posting.amount == Decimal("1500.00")
    assert as_money(result.remaining_qty) == Decimal("10")
    assert [call.name for call in result.tool_calls] == [
        "extract_fields",
        "lookup_vendor",
        "check_vat",
        "check_payment_terms",
        "lookup_po",
        "find_duplicate",
        "find_duplicate_window",
        "match_lines",
        "post_to_erp",
    ]
    assert result.tool_calls[0].ts
    assert erp.list_exceptions() == []
    assert len(erp.list_postings()) == 1
    leftover = erp.get_po("PO-4401")
    assert leftover is not None
    assert leftover.remaining_quantity() == Decimal("0")


def test_mismatched_total_opens_exception(isolated_erp, isolated_invoices) -> None:
    erp = MockErpStore(isolated_erp)
    doc = load_invoice(isolated_invoices / "inv-1002.json")
    result = run_engagement(doc, erp)

    assert result.extracted is not None
    assert result.extracted.invoice_number == "INV-1002"
    assert result.posting is None
    assert result.exception is not None
    assert result.exception.reason == "amount_out_of_tolerance"
    assert result.exception.detail is not None
    assert "amount band" in result.exception.detail
    assert result.exception.expected_total == Decimal("2800.00")
    assert result.exception.actual_total == Decimal("3200.00")
    assert as_money(result.remaining_qty) == Decimal("4")
    assert [call.name for call in result.tool_calls] == [
        "extract_fields",
        "lookup_vendor",
        "check_vat",
        "check_payment_terms",
        "lookup_po",
        "find_duplicate",
        "find_duplicate_window",
        "match_lines",
        "open_exception",
    ]
    cases = erp.list_exceptions()
    assert len(cases) == 1
    assert cases[0].reason == "amount_out_of_tolerance"
    assert erp.list_postings() == []


def test_unknown_vendor_parks(isolated_erp, isolated_invoices) -> None:
    erp = MockErpStore(isolated_erp)
    doc = load_invoice(isolated_invoices / "inv-1003-unknown.json")
    result = run_engagement(doc, erp)
    assert result.posting is None
    assert result.exception is not None
    assert result.exception.reason == "unknown_vendor"
    assert [call.name for call in result.tool_calls] == [
        "extract_fields",
        "lookup_vendor",
        "open_exception",
    ]


def test_qty_over_remaining_parks(isolated_erp, isolated_invoices) -> None:
    erp = MockErpStore(isolated_erp)
    doc = load_invoice(isolated_invoices / "inv-1004-qty.json")
    result = run_engagement(doc, erp)
    assert result.posting is None
    assert result.exception is not None
    assert result.exception.reason == "qty_over_remaining"
    assert as_money(result.remaining_qty) == Decimal("10")


def test_duplicate_invoice_parks(isolated_erp, isolated_invoices) -> None:
    erp = MockErpStore(isolated_erp)
    first = run_engagement(load_invoice(isolated_invoices / "inv-1001.json"), erp)
    assert first.posting is not None
    second = run_engagement(load_invoice(isolated_invoices / "inv-1001.json"), erp)
    assert second.posting is None
    assert second.exception is not None
    assert second.exception.reason == "duplicate_invoice"


def test_nearby_invoice_number_is_window_duplicate(isolated_erp, isolated_invoices) -> None:
    erp = MockErpStore(isolated_erp)
    first = run_engagement(load_invoice(isolated_invoices / "inv-1001.json"), erp)
    assert first.posting is not None
    second = run_engagement(load_invoice(isolated_invoices / "inv-1008-window.json"), erp)
    assert second.posting is None
    assert second.exception is not None
    assert second.exception.reason == "duplicate_window"
    assert second.exception.detail is not None
    assert "number" in second.exception.detail


def test_date_outside_band_parks(isolated_erp, isolated_invoices) -> None:
    erp = MockErpStore(isolated_erp)
    result = run_engagement(load_invoice(isolated_invoices / "inv-1005-date.json"), erp)
    assert result.posting is None
    assert result.exception is not None
    assert result.exception.reason == "date_out_of_tolerance"
    assert result.exception.detail is not None
    assert "date band" in result.exception.detail


def test_small_variance_posts_with_warning(isolated_erp, isolated_invoices) -> None:
    erp = MockErpStore(isolated_erp)
    result = run_engagement(load_invoice(isolated_invoices / "inv-1006-warn.json"), erp)
    assert result.exception is None
    assert result.posting is not None
    assert result.posting.warning == "variance_within_hold"


def test_variance_above_hold_stays_queued(isolated_erp, isolated_invoices) -> None:
    erp = MockErpStore(isolated_erp)
    result = run_engagement(load_invoice(isolated_invoices / "inv-1007-hold.json"), erp)
    assert result.posting is None
    assert result.exception is not None
    assert result.exception.reason == "payment_hold"
    assert result.exception.detail is not None
    assert "hold above" in result.exception.detail


def test_bad_vat_opens_vat_invalid(isolated_erp, isolated_invoices) -> None:
    erp = MockErpStore(isolated_erp)
    result = run_engagement(load_invoice(isolated_invoices / "inv-1009-vat.json"), erp)
    assert result.posting is None
    assert result.exception is not None
    assert result.exception.reason == "vat_invalid"
    assert result.exception.detail is not None
    assert "CHE-123.456.789" in result.exception.detail
    assert [call.name for call in result.tool_calls] == [
        "extract_fields",
        "lookup_vendor",
        "check_vat",
        "open_exception",
    ]


def test_missing_vat_opens_vat_invalid(isolated_erp, isolated_invoices, tmp_path) -> None:
    src = isolated_invoices / "inv-1001.json"
    payload = json.loads(src.read_text(encoding="utf-8"))
    payload.pop("vat_id", None)
    missing = Path(tmp_path) / "inv-missing-vat.json"
    missing.write_text(json.dumps(payload), encoding="utf-8")
    erp = MockErpStore(isolated_erp)
    result = run_engagement(load_invoice(missing), erp)
    assert result.posting is None
    assert result.exception is not None
    assert result.exception.reason == "vat_invalid"


def test_invoice_currency_must_match_vendor(isolated_erp, isolated_invoices) -> None:
    erp = MockErpStore(isolated_erp)
    result = run_engagement(load_invoice(isolated_invoices / "inv-1010-currency.json"), erp)
    assert result.posting is None
    assert result.exception is not None
    assert result.exception.reason == "currency_mismatch"
    assert result.exception.detail is not None
    assert "EUR" in result.exception.detail
    assert "CHF" in result.exception.detail
    assert [call.name for call in result.tool_calls] == [
        "extract_fields",
        "lookup_vendor",
        "check_vat",
        "open_exception",
    ]


def test_due_date_beyond_terms_opens_exception(isolated_erp, isolated_invoices) -> None:
    erp = MockErpStore(isolated_erp)
    result = run_engagement(load_invoice(isolated_invoices / "inv-1011-due.json"), erp)
    assert result.posting is None
    assert result.exception is not None
    assert result.exception.reason == "due_date_invalid"
    assert result.exception.code == 14
    assert "net 30" in (result.exception.detail or "")


def test_hold_lands_on_approval_queue(isolated_erp, isolated_invoices, tmp_path) -> None:
    erp = MockErpStore(isolated_erp)
    held = run_engagement(load_invoice(isolated_invoices / "inv-1007-hold.json"), erp)
    posted = run_engagement(load_invoice(isolated_invoices / "inv-1001.json"), erp)
    rows = hold_queue_rows([held, posted])
    assert len(rows) == 1
    assert rows[0]["invoice_id"] == "INV-1007"
    assert rows[0]["amount_gap"] == "0.80"
    assert rows[0]["status"] == "waiting_human"
    path = write_approval_queue([held, posted], tmp_path / "approval_queue.json")
    assert path.is_file()
    assert live_posting_enabled() is False


def test_batch_close_counts_outcomes(isolated_erp, isolated_invoices) -> None:
    erp = MockErpStore(isolated_erp)
    results = [
        run_engagement(load_invoice(isolated_invoices / name), erp)
        for name in (
            "inv-1001.json",
            "inv-1007-hold.json",
            "inv-1002.json",
            "inv-1001.json",
        )
    ]
    line = batch_close_line(results)
    assert "posted 1" in line
    assert "held 1" in line
    assert "exception 1" in line
    assert "duplicate 1" in line
    assert "slowest vendor Stahlring GmbH" in line
    recon, balanced = reconciliation_line(results)
    assert balanced
    assert recon.startswith("reconcile: extracted ")


def test_reconcile_flags_a_short_posting() -> None:
    extracted = ExtractedInvoice(
        vendor_name="Stahlring GmbH",
        vendor_id="V-100",
        invoice_number="INV-9",
        po_number="PO-1",
        total=Decimal("10.00"),
    )
    posting = ErpPosting(
        posting_id="POST-1",
        invoice_number="INV-9",
        po_number="PO-1",
        vendor_id="V-100",
        amount=Decimal("4.00"),
    )
    _line, balanced = reconciliation_line(
        [EngagementResult(extracted=extracted, posting=posting, exception=None)]
    )
    assert balanced is False
