"""Write parked AP rows for the clerk. Posted invoices stay off this file."""

from __future__ import annotations

import csv
from pathlib import Path

from document_to_erp.agent.loop import EngagementResult
from document_to_erp.approval_queue import amount_gap

COLUMNS = (
    "invoice_id",
    "vendor",
    "po_number",
    "total",
    "currency",
    "status",
    "reason",
    "amount_gap",
    "remaining_qty",
)


def parked_rows(results: list[EngagementResult]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for result in results:
        if result.exception is None:
            continue
        extracted = result.extracted
        reason = result.exception.reason
        if reason == "payment_hold":
            status = "held"
        elif reason in ("duplicate_invoice", "duplicate_window"):
            status = "duplicate"
        else:
            status = "exception"
        rows.append(
            {
                "invoice_id": (
                    extracted.invoice_number
                    if extracted is not None
                    else result.exception.invoice_number
                ),
                "vendor": extracted.vendor_name if extracted is not None else "",
                "po_number": (extracted.po_number or "") if extracted is not None else "",
                "total": str(extracted.total) if extracted is not None else "",
                "currency": extracted.currency if extracted is not None else "",
                "status": status,
                "reason": result.exception.reason,
                "amount_gap": amount_gap(result),
                "remaining_qty": result.remaining_qty or "",
            }
        )
    return rows


def write_exceptions_csv(results: list[EngagementResult], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(parked_rows(results))
    return path
