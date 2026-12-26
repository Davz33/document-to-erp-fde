"""Vendor scorecard for the clerk desk: what posts cleanly and what parks."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from document_to_erp.agent.loop import EngagementResult
from document_to_erp.agent.payment_terms import load_payment_terms
from document_to_erp.models import as_money
from document_to_erp.vendor_aging import DESK_AS_OF, parked_age_days


@dataclass(frozen=True)
class VendorScorecardRow:
    vendor: str
    currency: str
    invoices: int
    posted: int
    parked: int
    held: int
    duplicates: int
    clean_post_pct: int
    parked_amount: str
    oldest_parked_days: int | None
    avg_latency_ms: float
    net_days: int

    def to_dict(self) -> dict[str, object]:
        return {
            "vendor": self.vendor,
            "currency": self.currency,
            "invoices": self.invoices,
            "posted": self.posted,
            "parked": self.parked,
            "held": self.held,
            "duplicates": self.duplicates,
            "clean_post_pct": self.clean_post_pct,
            "parked_amount": self.parked_amount,
            "oldest_parked_days": self.oldest_parked_days,
            "avg_latency_ms": self.avg_latency_ms,
            "net_days": self.net_days,
        }


def _vendor_currency(results: list[EngagementResult], vendor: str) -> str:
    """Most common invoice currency for the vendor, so a EUR mismatch shows up."""
    tallies: dict[str, int] = {}
    for result in results:
        if result.extracted is None:
            continue
        if result.extracted.vendor_name != vendor:
            continue
        code = result.extracted.currency
        tallies[code] = tallies.get(code, 0) + 1
    if not tallies:
        return "CHF"
    return max(tallies, key=lambda code: tallies[code])


def vendor_scorecard_rows(
    results: list[EngagementResult],
    *,
    erp_dir: Path | None = None,
) -> list[VendorScorecardRow]:
    """Per-vendor clean-post rate, parked value, oldest parked age, and latency."""
    net_days = load_payment_terms(erp_dir).default_net_days if erp_dir else 30
    slots: dict[str, dict[str, object]] = {}
    for result in results:
        extracted = result.extracted
        vendor = extracted.vendor_name if extracted else "unknown"
        slot = slots.setdefault(
            vendor,
            {
                "invoices": 0,
                "posted": 0,
                "parked": 0,
                "held": 0,
                "duplicates": 0,
                "parked_amount": Decimal("0"),
                "oldest": None,
                "latency_ms": 0.0,
            },
        )
        slot["invoices"] = int(slot["invoices"]) + 1
        slot["latency_ms"] = float(slot["latency_ms"]) + sum(
            call.latency_ms for call in result.tool_calls
        )
        if result.posting is not None:
            slot["posted"] = int(slot["posted"]) + 1
            continue
        if result.exception is None:
            continue
        slot["parked"] = int(slot["parked"]) + 1
        reason = result.exception.reason
        if reason == "payment_hold":
            slot["held"] = int(slot["held"]) + 1
        if reason in ("duplicate_invoice", "duplicate_window"):
            slot["duplicates"] = int(slot["duplicates"]) + 1
        if extracted is not None:
            slot["parked_amount"] = Decimal(slot["parked_amount"]) + as_money(extracted.total)
        days = parked_age_days(result, DESK_AS_OF)
        if days is not None:
            oldest = slot["oldest"]
            slot["oldest"] = days if oldest is None else max(int(oldest), days)

    rows: list[VendorScorecardRow] = []
    for vendor, slot in slots.items():
        invoices = int(slot["invoices"])
        posted = int(slot["posted"])
        clean = round(100.0 * posted / invoices) if invoices else 0
        oldest = slot["oldest"]
        rows.append(
            VendorScorecardRow(
                vendor=vendor,
                currency=_vendor_currency(results, vendor),
                invoices=invoices,
                posted=posted,
                parked=int(slot["parked"]),
                held=int(slot["held"]),
                duplicates=int(slot["duplicates"]),
                clean_post_pct=clean,
                parked_amount=str(Decimal(slot["parked_amount"]).quantize(Decimal("0.01"))),
                oldest_parked_days=int(oldest) if oldest is not None else None,
                avg_latency_ms=round(float(slot["latency_ms"]) / invoices, 3) if invoices else 0.0,
                net_days=net_days,
            )
        )
    rows.sort(key=lambda row: (-float(row.parked_amount), row.vendor))
    return rows


def vendor_scorecard_lines(results: list[EngagementResult]) -> list[str]:
    rows = vendor_scorecard_rows(results)
    if not rows:
        return ["  (none)"]
    return [
        (
            f"  {row.vendor}: {row.invoices} invoices, {row.posted} posted "
            f"({row.clean_post_pct}% clean), {row.parked} parked "
            f"({row.held} held, {row.duplicates} duplicate), "
            f"parked value {row.parked_amount} {row.currency}, "
            f"oldest parked {row.oldest_parked_days if row.oldest_parked_days is not None else 'n/a'}d, "
            f"net {row.net_days}d, avg {row.avg_latency_ms:.1f} ms"
        )
        for row in rows
    ]
