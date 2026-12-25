"""Tool specs and a small dispatcher.

Names stay stable so a later LLM can call the same functions.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from document_to_erp.agent.match import match_invoice_to_po
from document_to_erp.agent.tolerances import MatchTolerances
from document_to_erp.agent.payment_terms import check_due_date
from document_to_erp.agent.vat import check_vat_ids
from document_to_erp.erp.adapter import ErpAdapter
from document_to_erp.ingest.extract import extract_invoice
from document_to_erp.agent.duplicates import load_duplicate_window
from document_to_erp.models import (
    ExtractedInvoice,
    InvoiceDocument,
    PurchaseOrder,
    extracted_from_dict,
    po_from_dict,
)

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "extract_fields",
        "description": "Pull vendor, PO, lines, and totals from a loaded invoice.",
        "parameters": {
            "document": "InvoiceDocument or omit and pass payload/source",
            "payload": "object",
            "source": "string",
        },
    },
    {
        "name": "lookup_vendor",
        "description": "Find a vendor in the ERP by id, then by name.",
        "parameters": {"vendor_id": "string", "vendor_name": "string"},
    },
    {
        "name": "check_payment_terms",
        "description": "Check invoice due date against net payment terms.",
        "parameters": {"issue_date": "string", "due_date": "string", "net_days": "integer"},
    },
    {
        "name": "check_vat",
        "description": "Check invoice VAT against the vendor master and CHE-123.456.789.",
        "parameters": {"invoice_vat": "string", "vendor_vat": "string"},
    },
    {
        "name": "lookup_po",
        "description": "Find a purchase order by number.",
        "parameters": {"po_number": "string"},
    },
    {
        "name": "match_lines",
        "description": "Compare invoice qty and total to remaining PO qty and PO total.",
        "parameters": {"extracted": "object", "po": "object"},
    },
    {
        "name": "find_duplicate",
        "description": "Find an existing posting with the same vendor and invoice number.",
        "parameters": {"vendor_id": "string", "invoice_number": "string"},
    },
    {
        "name": "find_duplicate_window",
        "description": "Find a nearby invoice number for the same vendor inside the day span.",
        "parameters": {
            "vendor_id": "string",
            "invoice_number": "string",
            "issue_date": "string",
            "amount": "string",
        },
    },
    {
        "name": "post_to_erp",
        "description": "Book the invoice against the matched PO.",
        "parameters": {"extracted": "object"},
    },
    {
        "name": "open_exception",
        "description": "Park the invoice for a human instead of posting.",
        "parameters": {
            "extracted": "object",
            "reason": "string",
            "expected_total": "string",
            "actual_total": "string",
        },
    },
]


def execute_tool(name: str, args: dict[str, Any], erp: ErpAdapter) -> dict[str, Any]:
    """Run one named tool. Unknown names raise ValueError."""
    if name == "extract_fields":
        return _extract_fields(args)
    if name == "lookup_vendor":
        return _lookup_vendor(args, erp)
    if name == "check_payment_terms":
        return _check_payment_terms(args)
    if name == "check_vat":
        return _check_vat(args)
    if name == "lookup_po":
        return _lookup_po(args, erp)
    if name == "match_lines":
        return _match_lines(args)
    if name == "find_duplicate":
        return _find_duplicate(args, erp)
    if name == "find_duplicate_window":
        return _find_duplicate_window(args, erp)
    if name == "post_to_erp":
        return _post_to_erp(args, erp)
    if name == "open_exception":
        return _open_exception(args, erp)
    raise ValueError(f"unknown tool: {name}")


def _document_from_args(args: dict[str, Any]) -> InvoiceDocument:
    document = args.get("document")
    if isinstance(document, InvoiceDocument):
        return document
    payload = args.get("payload")
    if not isinstance(payload, dict):
        raise TypeError("extract_fields needs a document or a payload object")
    source_raw = args.get("source") or "memory.json"
    return InvoiceDocument(source=Path(str(source_raw)), payload=payload)


def _extracted_from_args(args: dict[str, Any]) -> ExtractedInvoice:
    extracted = args.get("extracted")
    if isinstance(extracted, ExtractedInvoice):
        return extracted
    if isinstance(extracted, dict):
        return extracted_from_dict(extracted)
    return extracted_from_dict(args)


def _extract_fields(args: dict[str, Any]) -> dict[str, Any]:
    doc = _document_from_args(args)
    extracted = extract_invoice(doc, use_llm=False)
    return {"ok": True, "extracted": extracted.to_dict()}


def _lookup_vendor(args: dict[str, Any], erp: ErpAdapter) -> dict[str, Any]:
    vendor_id = str(args.get("vendor_id") or "")
    vendor_name = str(args.get("vendor_name") or "")
    vendor = erp.get_vendor(vendor_id) if vendor_id else None
    if vendor is None and vendor_name:
        by_name = getattr(erp, "get_vendor_by_name", None)
        if callable(by_name):
            vendor = by_name(vendor_name)
    if vendor is None:
        return {"ok": True, "found": False, "vendor": None}
    return {"ok": True, "found": True, "vendor": vendor.to_dict()}


def _check_payment_terms(args: dict[str, Any]) -> dict[str, Any]:
    net_days = int(args.get("net_days") or 30)
    ok, detail = check_due_date(
        str(args.get("issue_date") or "") or None,
        str(args.get("due_date") or "") or None,
        net_days=net_days,
    )
    return {"ok": ok, "detail": detail}


def _check_vat(args: dict[str, Any]) -> dict[str, Any]:
    checked = check_vat_ids(args.get("invoice_vat"), args.get("vendor_vat"))
    return {"ok": bool(checked["ok"]), **checked}


def _lookup_po(args: dict[str, Any], erp: ErpAdapter) -> dict[str, Any]:
    po_number = str(args.get("po_number") or "")
    po = erp.get_po(po_number) if po_number else None
    if po is None:
        return {"ok": True, "found": False, "po": None}
    return {"ok": True, "found": True, "po": po.to_dict()}


def _po_from_args(args: dict[str, Any]) -> PurchaseOrder:
    po = args.get("po")
    if isinstance(po, PurchaseOrder):
        return po
    if isinstance(po, dict):
        return po_from_dict(po)
    raise TypeError("match_lines needs a po object")


def _tolerances_from_args(args: dict[str, Any]) -> MatchTolerances:
    raw = args.get("tolerances")
    if isinstance(raw, MatchTolerances):
        return raw
    if isinstance(raw, dict):
        return MatchTolerances(
            amount_cents=int(raw.get("amount_cents") or 0),
            date_days=int(raw.get("date_days") or 0),
        )
    return MatchTolerances()


def _match_lines(args: dict[str, Any]) -> dict[str, Any]:
    invoice = _extracted_from_args(args)
    po = _po_from_args(args)
    matched = match_invoice_to_po(invoice, po, _tolerances_from_args(args))
    return {"ok": bool(matched["ok"]), **matched}


def _find_duplicate(args: dict[str, Any], erp: ErpAdapter) -> dict[str, Any]:
    vendor_id = str(args.get("vendor_id") or "")
    invoice_number = str(args.get("invoice_number") or "")
    finder = getattr(erp, "find_duplicate", None)
    found = finder(vendor_id, invoice_number) if callable(finder) else None
    return {
        "ok": True,
        "duplicate": found.to_dict() if found is not None else None,
    }


def _find_duplicate_window(args: dict[str, Any], erp: ErpAdapter) -> dict[str, Any]:
    from document_to_erp.models import as_money

    vendor_id = str(args.get("vendor_id") or "")
    invoice_number = str(args.get("invoice_number") or "")
    issue_date = str(args.get("issue_date") or "") or None
    amount = as_money(args.get("amount") or 0)
    finder = getattr(erp, "find_window_duplicate", None)
    found = (
        finder(vendor_id, invoice_number, issue_date, amount) if callable(finder) else None
    )
    policy = load_duplicate_window(getattr(erp, "data_dir", Path(".")))
    detail = (
        f"vendor {vendor_id} invoice numbers within {policy.number_span}, "
        f"dates within {policy.day_span} days, same amount"
    )
    return {
        "ok": True,
        "duplicate": found.to_dict() if found is not None else None,
        "reason_detail": detail,
        "number_span": policy.number_span,
        "day_span": policy.day_span,
    }


def _post_to_erp(args: dict[str, Any], erp: ErpAdapter) -> dict[str, Any]:
    invoice = _extracted_from_args(args)
    posting = erp.post_invoice(invoice)
    return {
        "ok": True,
        "posted": True,
        "idempotent": posting.idempotent,
        "posting": posting.to_dict(),
    }


def _open_exception(args: dict[str, Any], erp: ErpAdapter) -> dict[str, Any]:
    invoice = _extracted_from_args(args)
    reason = str(args.get("reason") or "unspecified")
    case = erp.open_exception(
        invoice,
        reason,
        expected_total=args.get("expected_total"),
        actual_total=args.get("actual_total"),
        detail=str(args["detail"]) if args.get("detail") else None,
    )
    return {"ok": True, "posted": False, "exception": case.to_dict()}
