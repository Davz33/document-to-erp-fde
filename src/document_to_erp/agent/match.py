"""PO match rules. Quantity first, then money."""

from __future__ import annotations

from decimal import Decimal

from document_to_erp.agent.tolerances import (
    MatchTolerances,
    cents_delta,
    day_delta,
    money_cents,
)
from document_to_erp.models import CENTS, ExtractedInvoice, PurchaseOrder, as_money

REASON_PO_CLOSED = "po_closed"
REASON_VENDOR_PO = "vendor_mismatch"
REASON_CURRENCY = "currency_mismatch"
REASON_QTY = "qty_over_remaining"
REASON_TOTAL = "total_mismatch"
REASON_AMOUNT_BAND = "amount_out_of_tolerance"
REASON_DATE_BAND = "date_out_of_tolerance"


def invoice_quantity(invoice: ExtractedInvoice) -> Decimal:
    return sum((line.quantity for line in invoice.lines), start=Decimal("0"))


def _amount_spread(invoice: ExtractedInvoice, po: PurchaseOrder) -> int:
    spread = cents_delta(invoice.total, po.total)
    if po.receipt_total is not None:
        spread = max(spread, cents_delta(invoice.total, po.receipt_total))
    return spread


def _date_spread(invoice: ExtractedInvoice, po: PurchaseOrder) -> int:
    spreads = []
    for other in (po.order_date, po.receipt_date):
        delta = day_delta(invoice.issue_date, other)
        if delta is not None:
            spreads.append(delta)
    if not spreads:
        return 0
    return max(spreads)


def _band_detail(tolerances: MatchTolerances, amount_delta: int, date_delta: int) -> str:
    amount = (Decimal(amount_delta) / Decimal(100)).quantize(CENTS)
    band = (Decimal(tolerances.amount_cents) / Decimal(100)).quantize(CENTS)
    return (
        f"amount band {band} CHF (delta {amount}), "
        f"date band {tolerances.date_days} days (delta {date_delta})"
    )


def match_invoice_to_po(
    invoice: ExtractedInvoice,
    po: PurchaseOrder,
    tolerances: MatchTolerances | None = None,
) -> dict[str, object]:
    bands = tolerances or MatchTolerances()
    remaining = po.remaining_quantity()
    qty = invoice_quantity(invoice)
    amount_delta = _amount_spread(invoice, po)
    date_delta = _date_spread(invoice, po)
    payload: dict[str, object] = {
        "remaining_qty": str(remaining),
        "invoice_qty": str(qty),
        "po_total": str(po.total),
        "invoice_total": str(invoice.total),
        "receipt_total": str(po.receipt_total) if po.receipt_total is not None else None,
        "currency": invoice.currency,
        "amount_delta_cents": amount_delta,
        "date_delta_days": date_delta,
        "amount_band_cents": bands.amount_cents,
        "date_band_days": bands.date_days,
        "detail": _band_detail(bands, amount_delta, date_delta),
    }
    reason: str | None = None
    if po.status != "open":
        reason = REASON_PO_CLOSED
    elif invoice.vendor_id and invoice.vendor_id != po.vendor_id:
        reason = REASON_VENDOR_PO
    elif invoice.currency != po.currency:
        reason = REASON_CURRENCY
    elif qty > remaining:
        reason = REASON_QTY
    elif amount_delta > bands.amount_cents:
        reason = REASON_AMOUNT_BAND if bands.amount_cents else REASON_TOTAL
    elif date_delta > bands.date_days:
        reason = REASON_DATE_BAND
    payload["ok"] = reason is None
    payload["reason"] = reason
    payload["invoice_cents"] = money_cents(as_money(invoice.total))
    return payload
