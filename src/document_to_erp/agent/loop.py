"""run_engagement: extract, look up, match, post or park.

No model is called. Each step is a ToolCall on the result.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter
from typing import Any

from document_to_erp.agent.payment_terms import check_due_date, load_payment_terms
from document_to_erp.agent.tolerances import load_match_tolerances, load_payment_hold
from document_to_erp.agent.tools import execute_tool
from document_to_erp.erp.adapter import ErpAdapter
from document_to_erp.ingest.loader import load_invoice
from document_to_erp.models import (
    ErpPosting,
    ExceptionCase,
    ExtractedInvoice,
    InvoiceDocument,
    PurchaseOrder,
    ToolCall,
    as_money,
    exception_from_dict,
    extracted_from_dict,
    po_from_dict,
    posting_from_dict,
)


@dataclass
class EngagementResult:
    extracted: ExtractedInvoice | None
    posting: ErpPosting | None
    exception: ExceptionCase | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    remaining_qty: str | None = None

    @property
    def posted(self) -> bool:
        return self.posting is not None

    @property
    def invoice(self) -> ExtractedInvoice | None:
        return self.extracted

    @property
    def outcome(self) -> str:
        if self.posting is not None:
            return "posted"
        if self.exception is not None:
            return "exception"
        return "unknown"

    @property
    def total_latency_ms(self) -> float:
        return round(sum(call.latency_ms for call in self.tool_calls), 3)


def _utc_now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _record(calls: list[ToolCall], name: str, arguments: dict[str, Any], result: dict[str, Any], latency_ms: float) -> dict[str, Any]:
    calls.append(
        ToolCall(
            name=name,
            arguments=arguments,
            result=result,
            latency_ms=round(latency_ms, 3),
            ts=_utc_now_iso(),
        )
    )
    return result


def _call(calls: list[ToolCall], name: str, arguments: dict[str, Any], erp: ErpAdapter) -> dict[str, Any]:
    started = perf_counter()
    result = execute_tool(name, arguments, erp)
    elapsed = (perf_counter() - started) * 1000
    return _record(calls, name, arguments, result, elapsed)


def _as_document(doc: InvoiceDocument | Path) -> InvoiceDocument:
    if isinstance(doc, InvoiceDocument):
        return doc
    return load_invoice(doc)


def _queue(
    calls: list[ToolCall],
    erp: ErpAdapter,
    extracted: ExtractedInvoice,
    reason: str,
    *,
    expected_total: object | None = None,
    actual_total: object | None = None,
    remaining_qty: str | None = None,
    detail: str | None = None,
) -> EngagementResult:
    exception_args: dict[str, Any] = {
        "extracted": extracted.to_dict(),
        "reason": reason,
        "expected_total": str(as_money(expected_total)) if expected_total not in (None, "") else None,
        "actual_total": str(as_money(actual_total)) if actual_total not in (None, "") else None,
        "detail": detail,
    }
    logged_args = {"invoice_number": extracted.invoice_number, "reason": reason}
    exception_result = _call(calls, "open_exception", {**exception_args, **logged_args}, erp)
    # execute_tool uses the full args; logged ToolCall should stay redacted
    calls[-1].arguments = logged_args
    case = exception_from_dict(exception_result["exception"])
    return EngagementResult(
        extracted=extracted,
        posting=None,
        exception=case,
        tool_calls=calls,
        remaining_qty=remaining_qty,
    )


def run_engagement(doc: InvoiceDocument | Path, erp: ErpAdapter) -> EngagementResult:
    """Extract, look up vendor and PO, match remaining qty, post or park."""
    document = _as_document(doc)
    calls: list[ToolCall] = []

    extract_result = _call(
        calls,
        "extract_fields",
        {"source": str(document.source), "document": document},
        erp,
    )
    calls[-1].arguments = {"source": str(document.source)}
    extracted = extracted_from_dict(extract_result["extracted"])

    if not extracted.vendor_name or not extracted.invoice_number:
        return _queue(calls, erp, extracted, "extract_incomplete")

    vendor_args = {
        "vendor_id": extracted.vendor_id or "",
        "vendor_name": extracted.vendor_name,
    }
    vendor_result = _call(calls, "lookup_vendor", vendor_args, erp)
    vendor_found = bool(vendor_result.get("found"))
    if vendor_found and vendor_result.get("vendor"):
        extracted.vendor_id = str(vendor_result["vendor"]["vendor_id"])
    if not vendor_found:
        return _queue(calls, erp, extracted, "unknown_vendor")

    vendor = vendor_result.get("vendor") or {}
    vat_result = _call(
        calls,
        "check_vat",
        {
            "invoice_vat": extracted.vat_id or "",
            "vendor_vat": str(vendor.get("vat_id") or ""),
        },
        erp,
    )
    if not vat_result.get("ok"):
        return _queue(
            calls,
            erp,
            extracted,
            "vat_invalid",
            detail=str(vat_result.get("detail") or "vat_invalid"),
        )

    vendor_currency = str(vendor.get("currency") or "CHF")
    if extracted.currency != vendor_currency:
        return _queue(
            calls,
            erp,
            extracted,
            "currency_mismatch",
            detail=f"invoice {extracted.currency} vs vendor {vendor_currency}",
        )

    terms = load_payment_terms(getattr(erp, "data_dir", Path(".")))
    terms_result = _call(
        calls,
        "check_payment_terms",
        {
            "issue_date": extracted.issue_date or "",
            "due_date": extracted.due_date or "",
            "net_days": terms.default_net_days,
        },
        erp,
    )
    if not terms_result.get("ok"):
        return _queue(
            calls,
            erp,
            extracted,
            "due_date_invalid",
            detail=str(terms_result.get("detail") or "due_date_invalid"),
        )

    if not extracted.po_number:
        return _queue(calls, erp, extracted, "missing_po")

    po_args = {"po_number": extracted.po_number}
    po_result = _call(calls, "lookup_po", po_args, erp)
    po: PurchaseOrder | None = (
        po_from_dict(po_result["po"]) if po_result.get("found") and po_result.get("po") else None
    )
    if po is None:
        return _queue(calls, erp, extracted, "missing_po")

    remaining = str(po.remaining_quantity())
    dup_result = _call(
        calls,
        "find_duplicate",
        {"vendor_id": extracted.vendor_id or "", "invoice_number": extracted.invoice_number},
        erp,
    )
    if dup_result.get("duplicate"):
        dup = dup_result.get("duplicate") or {}
        detail = (
            f"matched posting {dup.get('posting_id')} "
            f"({dup.get('invoice_number')}, {dup.get('issue_date')})"
        )
        return _queue(
            calls,
            erp,
            extracted,
            "duplicate_invoice",
            remaining_qty=remaining,
            detail=detail,
        )

    window_result = _call(
        calls,
        "find_duplicate_window",
        {
            "vendor_id": extracted.vendor_id or "",
            "invoice_number": extracted.invoice_number,
            "issue_date": extracted.issue_date or "",
            "amount": str(extracted.total),
        },
        erp,
    )
    if window_result.get("duplicate"):
        detail = str(window_result.get("reason_detail") or "duplicate_window")
        dup = window_result.get("duplicate") or {}
        if isinstance(dup, dict) and dup:
            detail = (
                f"matched posting {dup.get('posting_id')} "
                f"({dup.get('invoice_number')}, {dup.get('issue_date')}). {detail}"
            )
        return _queue(
            calls,
            erp,
            extracted,
            "duplicate_window",
            remaining_qty=remaining,
            detail=detail,
        )

    bands = load_match_tolerances(getattr(erp, "data_dir", Path(".")))
    match_result = _call(
        calls,
        "match_lines",
        {
            "extracted": extracted.to_dict(),
            "po": po.to_dict(),
            "tolerances": bands.to_dict(),
        },
        erp,
    )
    remaining = str(match_result.get("remaining_qty") or remaining)
    if not match_result.get("ok"):
        reason = str(match_result.get("reason") or "blocked")
        return _queue(
            calls,
            erp,
            extracted,
            reason,
            expected_total=po.total,
            actual_total=extracted.total,
            remaining_qty=remaining,
            detail=str(match_result.get("detail") or "") or None,
        )

    amount_delta = int(match_result.get("amount_delta_cents") or 0)
    hold = load_payment_hold(getattr(erp, "data_dir", Path(".")))
    band_detail = str(match_result.get("detail") or "")
    if amount_delta > hold.hold_above_cents:
        return _queue(
            calls,
            erp,
            extracted,
            "payment_hold",
            expected_total=po.total,
            actual_total=extracted.total,
            remaining_qty=remaining,
            detail=f"hold above {hold.hold_above_cents} cents. {band_detail}".strip(),
        )
    if amount_delta > 0:
        extracted.warning = "variance_within_hold"

    post_result = _call(
        calls,
        "post_to_erp",
        {"extracted": extracted.to_dict(), "invoice_number": extracted.invoice_number},
        erp,
    )
    calls[-1].arguments = {
        "invoice_number": extracted.invoice_number,
        "po_number": extracted.po_number,
    }
    posting = posting_from_dict(post_result["posting"])
    return EngagementResult(
        extracted=extracted,
        posting=posting,
        exception=None,
        tool_calls=calls,
        remaining_qty=remaining,
    )
