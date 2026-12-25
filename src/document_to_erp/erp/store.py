"""JSON-file mock of vendor, PO, posting, and exception tables."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from decimal import Decimal

from document_to_erp.agent.duplicates import load_duplicate_window, within_window
from document_to_erp.exception_codes import code_for_reason
from document_to_erp.models import (
    ErpPosting,
    ErpVendor,
    ExceptionCase,
    ExtractedInvoice,
    PurchaseOrder,
    as_money,
    exception_from_dict,
    po_from_dict,
    posting_from_dict,
    same_money,
    vendor_from_dict,
)


def same_amount(left: object, right: Decimal) -> bool:
    if left in (None, ""):
        return False
    return same_money(as_money(left), right)

VENDORS_FILE = "vendors.json"
PO_FILE = "purchase_orders.json"
POSTINGS_FILE = "postings.json"
EXCEPTIONS_FILE = "exceptions.json"


def _read_list(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"{path} must contain a JSON list")
    return [row for row in raw if isinstance(row, dict)]


def _write_list(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")


def _next_id(prefix: str, count: int) -> str:
    return f"{prefix}-{count + 1:04d}"


class MockErpStore:
    """Vendors, POs, postings, and exceptions as JSON under one directory."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        for name in (POSTINGS_FILE, EXCEPTIONS_FILE):
            path = self.data_dir / name
            if not path.exists():
                _write_list(path, [])

    def get_vendor(self, vendor_id: str) -> ErpVendor | None:
        for row in _read_list(self.data_dir / VENDORS_FILE):
            if str(row.get("vendor_id")) == vendor_id:
                return vendor_from_dict(row)
        return None

    def get_vendor_by_name(self, name: str) -> ErpVendor | None:
        wanted = name.strip().casefold()
        if not wanted:
            return None
        for row in _read_list(self.data_dir / VENDORS_FILE):
            if str(row.get("name") or "").strip().casefold() == wanted:
                return vendor_from_dict(row)
        return None

    def get_po(self, po_number: str) -> PurchaseOrder | None:
        for row in _read_list(self.data_dir / PO_FILE):
            if str(row.get("po_number")) == po_number:
                return po_from_dict(row)
        return None

    def find_duplicate(self, vendor_id: str, invoice_number: str) -> ErpPosting | None:
        if not vendor_id or not invoice_number:
            return None
        for row in _read_list(self.data_dir / POSTINGS_FILE):
            if (
                str(row.get("vendor_id")) == vendor_id
                and str(row.get("invoice_number")) == invoice_number
            ):
                return posting_from_dict(row)
        return None

    def find_window_duplicate(
        self,
        vendor_id: str,
        invoice_number: str,
        issue_date: str | None,
        amount: Decimal,
    ) -> ErpPosting | None:
        """Same vendor, nearby number, same amount, inside the day span."""
        if not vendor_id or not invoice_number:
            return None
        policy = load_duplicate_window(self.data_dir)
        for row in _read_list(self.data_dir / POSTINGS_FILE):
            if str(row.get("vendor_id")) != vendor_id:
                continue
            if not same_amount(row.get("amount"), amount):
                continue
            if within_window(
                invoice_number,
                str(row.get("invoice_number") or ""),
                issue_date,
                str(row.get("issue_date") or "") or None,
                policy,
            ):
                return posting_from_dict(row)
        return None

    def consume_po_quantity(self, po_number: str, quantity: Decimal) -> None:
        path = self.data_dir / PO_FILE
        rows = _read_list(path)
        leftover = as_money(quantity)
        for row in rows:
            if str(row.get("po_number")) != po_number:
                continue
            lines = row.get("lines") or []
            new_lines = []
            for line in lines:
                if not isinstance(line, dict):
                    continue
                have = as_money(line.get("quantity") or 0)
                take = min(have, leftover)
                line["quantity"] = str(have - take)
                leftover = leftover - take
                new_lines.append(line)
            row["lines"] = new_lines
            break
        _write_list(path, rows)

    def post_invoice(self, invoice: ExtractedInvoice) -> ErpPosting:
        existing = self.find_duplicate(invoice.vendor_id or "", invoice.invoice_number)
        if existing is not None:
            return ErpPosting(
                posting_id=existing.posting_id,
                invoice_number=existing.invoice_number,
                po_number=existing.po_number,
                vendor_id=existing.vendor_id,
                amount=existing.amount,
                currency=existing.currency,
                issue_date=existing.issue_date,
                warning=existing.warning,
                idempotent=True,
            )
        path = self.data_dir / POSTINGS_FILE
        rows = _read_list(path)
        posting = ErpPosting(
            posting_id=_next_id("POST", len(rows)),
            invoice_number=invoice.invoice_number,
            po_number=invoice.po_number or "",
            vendor_id=invoice.vendor_id or "",
            amount=invoice.total,
            currency=invoice.currency,
            issue_date=invoice.issue_date,
            warning=getattr(invoice, "warning", None),
        )
        rows.append(posting.to_dict())
        _write_list(path, rows)
        qty = sum((line.quantity for line in invoice.lines), start=Decimal("0"))
        if posting.po_number and qty:
            self.consume_po_quantity(posting.po_number, qty)
        return posting

    def open_exception(
        self,
        invoice: ExtractedInvoice,
        reason: str,
        *,
        expected_total: object | None = None,
        actual_total: object | None = None,
        detail: str | None = None,
    ) -> ExceptionCase:
        path = self.data_dir / EXCEPTIONS_FILE
        rows = _read_list(path)
        expected = as_money(expected_total) if expected_total not in (None, "") else None
        actual = as_money(actual_total) if actual_total not in (None, "") else None
        case = ExceptionCase(
            exception_id=_next_id("EXC", len(rows)),
            invoice_number=invoice.invoice_number,
            reason=reason,
            code=code_for_reason(reason),
            expected_total=expected,
            actual_total=actual,
            po_number=invoice.po_number,
            vendor_id=invoice.vendor_id,
            detail=detail,
        )
        rows.append(case.to_dict())
        _write_list(path, rows)
        return case

    def list_exceptions(self) -> list[ExceptionCase]:
        return [exception_from_dict(row) for row in _read_list(self.data_dir / EXCEPTIONS_FILE)]

    def list_postings(self) -> list[ErpPosting]:
        return [posting_from_dict(row) for row in _read_list(self.data_dir / POSTINGS_FILE)]
