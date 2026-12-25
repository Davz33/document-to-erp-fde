"""Age payment-hold rows waiting in the approval queue."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from document_to_erp.agent.loop import EngagementResult
from document_to_erp.approval_queue import amount_gap
from document_to_erp.vendor_aging import DESK_AS_OF, age_bucket_label, parked_age_days


@dataclass(frozen=True)
class ApprovalQueueAgingRow:
    invoice_number: str
    vendor_name: str
    days: int
    bucket: str
    amount_gap: str

    def to_dict(self) -> dict[str, int | str]:
        return {
            "invoice_number": self.invoice_number,
            "vendor_name": self.vendor_name,
            "days": self.days,
            "bucket": self.bucket,
            "amount_gap": self.amount_gap,
        }


def approval_queue_aging_rows(
    results: list[EngagementResult],
    as_of: date = DESK_AS_OF,
) -> list[ApprovalQueueAgingRow]:
    rows: list[ApprovalQueueAgingRow] = []
    for result in results:
        if result.exception is None or result.exception.reason != "payment_hold":
            continue
        days = parked_age_days(result, as_of)
        if days is None:
            continue
        extracted = result.extracted
        number = (
            extracted.invoice_number
            if extracted is not None
            else result.exception.invoice_number
        )
        vendor = extracted.vendor_name if extracted else "unknown"
        rows.append(
            ApprovalQueueAgingRow(
                invoice_number=number,
                vendor_name=vendor,
                days=days,
                bucket=age_bucket_label(days),
                amount_gap=amount_gap(result),
            )
        )
    rows.sort(key=lambda row: (-row.days, row.invoice_number))
    return rows


def approval_queue_bucket_counts(
    results: list[EngagementResult],
    as_of: date = DESK_AS_OF,
) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in approval_queue_aging_rows(results, as_of):
        counts[row.bucket] = counts.get(row.bucket, 0) + 1
    order = ("0-7d", "8-14d", "15-30d", "31+d")
    return {label: counts[label] for label in order if counts.get(label)}


def approval_queue_aging_lines(
    results: list[EngagementResult],
    as_of: date = DESK_AS_OF,
) -> list[str]:
    rows = approval_queue_aging_rows(results, as_of)
    if not rows:
        return ["  (none)"]
    return [
        (
            f"  {row.invoice_number} ({row.vendor_name}): {row.days}d ({row.bucket}), "
            f"gap {row.amount_gap}"
        )
        for row in rows
    ]