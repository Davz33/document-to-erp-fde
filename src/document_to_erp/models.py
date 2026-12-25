"""Records that move through the AP loop.

Money is Decimal so CHF amounts compare without float dust.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

DEFAULT_CURRENCY = "CHF"
CENTS = Decimal("0.01")


def as_money(value: object) -> Decimal:
    """Turn a JSON number or string into Decimal."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise TypeError("boolean is not a money amount")
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, str):
        return Decimal(value)
    raise TypeError(f"cannot convert {type(value)!r} to Decimal")


def same_money(left: Decimal, right: Decimal) -> bool:
    return left.quantize(CENTS) == right.quantize(CENTS)


@dataclass
class InvoiceLine:
    description: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal

    def to_dict(self) -> dict[str, Any]:
        return {
            "description": self.description,
            "quantity": str(self.quantity),
            "unit_price": str(self.unit_price),
            "amount": str(self.amount),
        }


def _line_from_mapping(row: Mapping[str, Any]) -> InvoiceLine:
    return InvoiceLine(
        description=str(row.get("description") or ""),
        quantity=as_money(row.get("quantity") or 0),
        unit_price=as_money(row.get("unit_price") or 0),
        amount=as_money(row.get("amount") or 0),
    )


@dataclass
class InvoiceDocument:
    """A loaded fixture (JSON on disk for the demo path)."""

    source: Path
    payload: dict[str, Any]
    raw_text: str = ""


@dataclass
class ExtractedInvoice:
    vendor_name: str
    vendor_id: str | None
    invoice_number: str
    po_number: str | None
    currency: str = DEFAULT_CURRENCY
    lines: list[InvoiceLine] = field(default_factory=list)
    total: Decimal = Decimal("0")
    confidence: float = 1.0
    issue_date: str | None = None
    due_date: str | None = None
    warning: str | None = None
    vat_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "vendor_name": self.vendor_name,
            "vendor_id": self.vendor_id,
            "invoice_number": self.invoice_number,
            "po_number": self.po_number,
            "currency": self.currency,
            "lines": [line.to_dict() for line in self.lines],
            "total": str(self.total),
            "confidence": self.confidence,
            "issue_date": self.issue_date,
            "due_date": self.due_date,
            "warning": self.warning,
            "vat_id": self.vat_id,
        }


def extracted_from_dict(data: Mapping[str, Any]) -> ExtractedInvoice:
    raw_lines = data.get("lines") or []
    lines = [_line_from_mapping(row) for row in raw_lines if isinstance(row, Mapping)]
    vendor_id = data.get("vendor_id")
    po_number = data.get("po_number")
    return ExtractedInvoice(
        vendor_name=str(data.get("vendor_name") or ""),
        vendor_id=str(vendor_id) if vendor_id else None,
        invoice_number=str(data.get("invoice_number") or ""),
        po_number=str(po_number) if po_number else None,
        currency=str(data.get("currency") or DEFAULT_CURRENCY),
        lines=lines,
        total=as_money(data.get("total") or 0),
        confidence=float(data.get("confidence") or 1.0),
        issue_date=str(data["issue_date"]) if data.get("issue_date") else None,
        due_date=str(data["due_date"]) if data.get("due_date") else None,
        warning=str(data["warning"]) if data.get("warning") else None,
        vat_id=str(data["vat_id"]) if data.get("vat_id") else None,
    )


@dataclass
class ErpVendor:
    vendor_id: str
    name: str
    city: str | None = None
    country: str = "CH"
    vat_id: str | None = None
    currency: str = DEFAULT_CURRENCY

    def to_dict(self) -> dict[str, Any]:
        return {
            "vendor_id": self.vendor_id,
            "name": self.name,
            "city": self.city,
            "country": self.country,
            "vat_id": self.vat_id,
            "currency": self.currency,
        }


def vendor_from_dict(data: Mapping[str, Any]) -> ErpVendor:
    city = data.get("city")
    vat_id = data.get("vat_id")
    return ErpVendor(
        vendor_id=str(data["vendor_id"]),
        name=str(data["name"]),
        city=str(city) if city else None,
        country=str(data.get("country") or "CH"),
        vat_id=str(vat_id) if vat_id else None,
        currency=str(data.get("currency") or DEFAULT_CURRENCY),
    )


@dataclass
class PurchaseOrder:
    po_number: str
    vendor_id: str
    currency: str = DEFAULT_CURRENCY
    total: Decimal = Decimal("0")
    lines: list[InvoiceLine] = field(default_factory=list)
    status: str = "open"
    buyer_name: str | None = None
    buyer_city: str | None = None
    order_date: str | None = None
    receipt_date: str | None = None
    receipt_total: Decimal | None = None

    def remaining_quantity(self) -> Decimal:
        return sum((line.quantity for line in self.lines), start=Decimal("0"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "po_number": self.po_number,
            "vendor_id": self.vendor_id,
            "currency": self.currency,
            "total": str(self.total),
            "remaining_quantity": str(self.remaining_quantity()),
            "lines": [line.to_dict() for line in self.lines],
            "status": self.status,
            "buyer_name": self.buyer_name,
            "buyer_city": self.buyer_city,
            "order_date": self.order_date,
            "receipt_date": self.receipt_date,
            "receipt_total": str(self.receipt_total) if self.receipt_total is not None else None,
        }


def po_from_dict(data: Mapping[str, Any]) -> PurchaseOrder:
    raw_lines = data.get("lines") or []
    lines = [_line_from_mapping(row) for row in raw_lines if isinstance(row, Mapping)]
    buyer_name = data.get("buyer_name")
    buyer_city = data.get("buyer_city")
    return PurchaseOrder(
        po_number=str(data["po_number"]),
        vendor_id=str(data["vendor_id"]),
        currency=str(data.get("currency") or DEFAULT_CURRENCY),
        total=as_money(data.get("total") or 0),
        lines=lines,
        status=str(data.get("status") or "open"),
        buyer_name=str(buyer_name) if buyer_name else None,
        buyer_city=str(buyer_city) if buyer_city else None,
        order_date=str(data["order_date"]) if data.get("order_date") else None,
        receipt_date=str(data["receipt_date"]) if data.get("receipt_date") else None,
        receipt_total=as_money(data["receipt_total"]) if data.get("receipt_total") not in (None, "") else None,
    )


@dataclass
class ErpPosting:
    posting_id: str
    invoice_number: str
    po_number: str
    vendor_id: str
    amount: Decimal
    currency: str = DEFAULT_CURRENCY
    issue_date: str | None = None
    warning: str | None = None
    idempotent: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "posting_id": self.posting_id,
            "invoice_number": self.invoice_number,
            "po_number": self.po_number,
            "vendor_id": self.vendor_id,
            "amount": str(self.amount),
            "currency": self.currency,
            "issue_date": self.issue_date,
            "warning": self.warning,
            "idempotent": self.idempotent,
        }


def posting_from_dict(data: Mapping[str, Any]) -> ErpPosting:
    return ErpPosting(
        posting_id=str(data["posting_id"]),
        invoice_number=str(data["invoice_number"]),
        po_number=str(data["po_number"]),
        vendor_id=str(data["vendor_id"]),
        amount=as_money(data.get("amount") or 0),
        currency=str(data.get("currency") or DEFAULT_CURRENCY),
        issue_date=str(data["issue_date"]) if data.get("issue_date") else None,
        warning=str(data["warning"]) if data.get("warning") else None,
        idempotent=bool(data.get("idempotent")),
    )


@dataclass
class ExceptionCase:
    exception_id: str
    invoice_number: str
    reason: str
    code: int = 0
    expected_total: Decimal | None = None
    actual_total: Decimal | None = None
    po_number: str | None = None
    vendor_id: str | None = None
    detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "exception_id": self.exception_id,
            "invoice_number": self.invoice_number,
            "reason": self.reason,
            "code": self.code,
            "expected_total": str(self.expected_total) if self.expected_total is not None else None,
            "actual_total": str(self.actual_total) if self.actual_total is not None else None,
            "po_number": self.po_number,
            "vendor_id": self.vendor_id,
            "detail": self.detail,
        }


def exception_from_dict(data: Mapping[str, Any]) -> ExceptionCase:
    expected = data.get("expected_total")
    actual = data.get("actual_total")
    po_number = data.get("po_number")
    vendor_id = data.get("vendor_id")
    return ExceptionCase(
        exception_id=str(data["exception_id"]),
        invoice_number=str(data["invoice_number"]),
        reason=str(data["reason"]),
        code=int(data.get("code") or 0),
        expected_total=as_money(expected) if expected not in (None, "") else None,
        actual_total=as_money(actual) if actual not in (None, "") else None,
        po_number=str(po_number) if po_number else None,
        vendor_id=str(vendor_id) if vendor_id else None,
        detail=str(data["detail"]) if data.get("detail") else None,
    )


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]
    result: dict[str, Any] | None = None
    latency_ms: float = 0.0
    ts: str = ""
