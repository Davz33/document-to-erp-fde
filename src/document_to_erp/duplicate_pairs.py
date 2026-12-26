"""Pair each parked duplicate with the posting it collided with."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from document_to_erp.agent.duplicates import invoice_serial
from document_to_erp.agent.loop import EngagementResult
from document_to_erp.models import CENTS, as_money


@dataclass(frozen=True)
class DuplicatePair:
    invoice: str
    vendor: str
    reason: str
    posting_id: str
    matched_invoice: str
    matched_posting: str
    matched_issue_date: str
    days_apart: int | None
    number_delta: int | None
    amount: str
    currency: str

    def to_dict(self) -> dict[str, object]:
        return {
            "invoice": self.invoice,
            "vendor": self.vendor,
            "reason": self.reason,
            "posting_id": self.posting_id,
            "matched_invoice": self.matched_invoice,
            "matched_issue_date": self.matched_issue_date,
            "days_apart": self.days_apart,
            "number_delta": self.number_delta,
            "amount": self.amount,
            "currency": self.currency,
        }


def _matched_posting(result: EngagementResult) -> dict[str, object] | None:
    """The posting dict that find_duplicate or find_duplicate_window returned."""
    for call in result.tool_calls:
        if call.name not in ("find_duplicate", "find_duplicate_window"):
            continue
        if not isinstance(call.result, dict):
            continue
        found = call.result.get("duplicate")
        if isinstance(found, dict):
            return found
    return None


def _day_gap(left: str | None, right: str | None) -> int | None:
    if not left or not right:
        return None
    try:
        return abs((date.fromisoformat(left[:10]) - date.fromisoformat(right[:10])).days)
    except ValueError:
        return None


def _serial_gap(left: str, right: str) -> int | None:
    a = invoice_serial(left)
    b = invoice_serial(right)
    if a is None or b is None:
        return None
    return abs(a - b)


def duplicate_pairs(results: list[EngagementResult]) -> list[DuplicatePair]:
    """One row per duplicate exception, matched posting first."""
    pairs: list[DuplicatePair] = []
    for result in results:
        if result.exception is None:
            continue
        reason = result.exception.reason
        if reason not in ("duplicate_invoice", "duplicate_window"):
            continue
        extracted = result.extracted
        invoice = extracted.invoice_number if extracted else result.exception.invoice_number
        matched = _matched_posting(result) or {}
        matched_invoice = str(matched.get("invoice_number") or "")
        pairs.append(
            DuplicatePair(
                invoice=invoice,
                vendor=extracted.vendor_name if extracted else "unknown",
                reason=reason,
                posting_id=str(matched.get("posting_id") or ""),
                matched_invoice=matched_invoice,
                matched_posting=f"{matched.get('posting_id') or ''} · {matched_invoice}".strip(" ·"),
                matched_issue_date=str(matched.get("issue_date") or ""),
                days_apart=_day_gap(
                    extracted.issue_date if extracted else None,
                    str(matched.get("issue_date") or "") or None,
                ),
                number_delta=_serial_gap(invoice, matched_invoice) if matched_invoice else None,
                amount=str(as_money(extracted.total).quantize(CENTS)) if extracted else "",
                currency=str(extracted.currency) if extracted else "",
            )
        )
    pairs.sort(key=lambda pair: (pair.invoice, pair.matched_invoice))
    return pairs


def duplicate_pairs_lines(results: list[EngagementResult]) -> list[str]:
    pairs = duplicate_pairs(results)
    if not pairs:
        return ["  (none)"]
    return [
        (
            f"  {pair.invoice} ({pair.vendor}): {pair.reason}, "
            f"matched {pair.matched_posting}, "
            f"{pair.number_delta if pair.number_delta is not None else '?'} apart in number, "
            f"{pair.days_apart if pair.days_apart is not None else '?'} days apart, "
            f"{pair.amount} {pair.currency}"
        )
        for pair in pairs
    ]
