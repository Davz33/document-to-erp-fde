"""Write parked AP rows for the clerk. Posted invoices stay off this file."""

from __future__ import annotations

import csv
from pathlib import Path

from document_to_erp.agent.loop import EngagementResult
from document_to_erp.agent.payment_terms import effective_due_date, load_payment_terms
from document_to_erp.approval_queue import amount_gap
from document_to_erp.paths import ERP_DIR

COLUMNS = (
    "invoice_id",
    "vendor",
    "po_number",
    "total",
    "currency",
    "issue_date",
    "due_date",
    "terms",
    "status",
    "reason",
    "amount_gap",
    "remaining_qty",
)


def parked_rows(results: list[EngagementResult]) -> list[dict[str, str]]:
    net_days = load_payment_terms(ERP_DIR).default_net_days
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
        due = effective_due_date(
            extracted.issue_date if extracted is not None else None,
            extracted.due_date if extracted is not None else None,
            net_days=net_days,
        )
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
                "issue_date": (extracted.issue_date or "") if extracted is not None else "",
                "due_date": due or "",
                "terms": f"net {net_days}d",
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
