"""Parked-invoice age by vendor for the AP inbox desk."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from document_to_erp.agent.loop import EngagementResult

# Desk date for the Alpenwerk mock batch.
DESK_AS_OF = date(2026, 12, 24)

_BUCKET_LIMITS: tuple[tuple[str, int, int], ...] = (
    ("0-7d", 0, 7),
    ("8-14d", 8, 14),
    ("15-30d", 15, 30),
    ("31+d", 31, 10_000),
)


def age_bucket_label(days: int) -> str:
    for label, low, high in _BUCKET_LIMITS:
        if low <= days <= high:
            return label
    return "31+d"


def parked_age_days(
    result: EngagementResult,
    as_of: date = DESK_AS_OF,
) -> int | None:
    """Days since issue_date for a parked row; None when posted or date missing."""
    if result.exception is None:
        return None
    extracted = result.extracted
    if extracted is None or not extracted.issue_date:
        return None
    issued = date.fromisoformat(extracted.issue_date)
    return max(0, (as_of - issued).days)


@dataclass(frozen=True)
class VendorAgingRow:
    vendor_name: str
    parked_count: int
    oldest_days: int
    bucket: str

    def to_dict(self) -> dict[str, int | str]:
        return {
            "vendor_name": self.vendor_name,
            "parked_count": self.parked_count,
            "oldest_days": self.oldest_days,
            "bucket": self.bucket,
        }


def vendor_aging_rows(
    results: list[EngagementResult],
    as_of: date = DESK_AS_OF,
) -> list[VendorAgingRow]:
    """One row per vendor with parked invoices, oldest first."""
    tallies: dict[str, list[int]] = {}
    for result in results:
        days = parked_age_days(result, as_of)
        if days is None:
            continue
        vendor = result.extracted.vendor_name if result.extracted else "unknown"
        tallies.setdefault(vendor, []).append(days)
    rows: list[VendorAgingRow] = []
    for vendor, ages in tallies.items():
        oldest = max(ages)
        rows.append(
            VendorAgingRow(
                vendor_name=vendor,
                parked_count=len(ages),
                oldest_days=oldest,
                bucket=age_bucket_label(oldest),
            )
        )
    rows.sort(key=lambda row: (-row.oldest_days, -row.parked_count, row.vendor_name))
    return rows


def parked_bucket_counts(
    results: list[EngagementResult],
    as_of: date = DESK_AS_OF,
) -> dict[str, int]:
    """How many parked invoices fall in each age bucket."""
    counts = {label: 0 for label, _, _ in _BUCKET_LIMITS}
    for result in results:
        days = parked_age_days(result, as_of)
        if days is None:
            continue
        counts[age_bucket_label(days)] += 1
    return {label: counts[label] for label, _, _ in _BUCKET_LIMITS if counts[label]}


def vendor_aging_lines(
    results: list[EngagementResult],
    as_of: date = DESK_AS_OF,
) -> list[str]:
    rows = vendor_aging_rows(results, as_of)
    if not rows:
        return ["  (none)"]
    return [
        (
            f"  {row.vendor_name}: {row.parked_count} parked, "
            f"oldest {row.oldest_days}d ({row.bucket})"
        )
        for row in rows
    ]
