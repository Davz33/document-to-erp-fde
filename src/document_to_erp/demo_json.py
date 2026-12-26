"""Structured JSON for demo reconcile and recruiter tooling."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from document_to_erp.agent.loop import EngagementResult
from document_to_erp.demo_report import (
    exception_reason_counts,
    reconciliation_line,
    vendor_rollups,
)
from document_to_erp.approval_queue_aging import (
    approval_queue_aging_rows,
    approval_queue_bucket_counts,
)
from document_to_erp.po_remaining_rollup import (
    batch_remaining_qty_total,
    format_qty,
    po_remaining_rows,
)
from document_to_erp.vendor_aging import parked_bucket_counts, vendor_aging_rows
from document_to_erp.vendor_scorecard import vendor_scorecard_rows
from document_to_erp.duplicate_pairs import duplicate_pairs
from document_to_erp.models import as_money


def _money_totals(results: list[EngagementResult]) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    extracted = Decimal("0")
    posted = Decimal("0")
    held = Decimal("0")
    parked = Decimal("0")
    for result in results:
        amount = as_money(result.extracted.total) if result.extracted else Decimal("0")
        extracted += amount
        if result.posting is not None:
            posted += as_money(result.posting.amount)
        elif result.exception is not None and result.exception.reason == "payment_hold":
            held += amount
        elif result.exception is not None:
            parked += amount
    return extracted, posted, held, parked


def demo_reconcile_payload(results: list[EngagementResult]) -> dict[str, Any]:
    _line, balanced = reconciliation_line(results)
    extracted, posted, held, parked = _money_totals(results)
    cases: list[dict[str, Any]] = []
    for result in results:
        row: dict[str, Any] = {
            "invoice_number": result.extracted.invoice_number if result.extracted else None,
            "outcome": result.outcome,
            "latency_ms": result.total_latency_ms,
        }
        if result.posting is not None:
            row["posting_id"] = result.posting.posting_id
            row["code"] = 0
        if result.exception is not None:
            row["reason"] = result.exception.reason
            row["code"] = result.exception.code
        cases.append(row)
    return {
        "balanced": balanced,
        "reconcile": {
            "extracted": str(extracted),
            "posted": str(posted),
            "held": str(held),
            "exception": str(parked),
        },
        "reason_rollup": exception_reason_counts(results),
        "vendor_scorecard": [row.to_dict() for row in vendor_scorecard_rows(results)],
        "duplicate_pairs": [pair.to_dict() for pair in duplicate_pairs(results)],
        "vendor_rollup": vendor_rollups(results),
        "vendor_aging": [row.to_dict() for row in vendor_aging_rows(results)],
        "aging_buckets": parked_bucket_counts(results),
        "po_remaining_rollup": [row.to_dict() for row in po_remaining_rows(results)],
        "po_remaining_qty_total": format_qty(batch_remaining_qty_total(results)),
        "approval_queue_aging": [
            row.to_dict() for row in approval_queue_aging_rows(results)
        ],
        "approval_queue_aging_buckets": approval_queue_bucket_counts(results),
        "cases": cases,
    }
