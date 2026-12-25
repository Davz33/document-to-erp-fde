"""Open PO remaining quantity by PO number for the AP inbox desk."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from document_to_erp.agent.loop import EngagementResult
from document_to_erp.models import as_money


def _parse_qty(value: str | None) -> Decimal | None:
    if not value:
        return None
    try:
        return as_money(value)
    except (InvalidOperation, ValueError):
        try:
            return Decimal(value)
        except InvalidOperation:
            return None


def format_qty(qty: Decimal) -> str:
    """Plain decimal text. Avoid Decimal.normalize(), which can print 1E+1."""
    text = format(qty, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


@dataclass(frozen=True)
class PoRemainingRow:
    po_number: str
    vendor_name: str
    invoices: int
    remaining_qty: str | None
    posted: int
    parked: int

    def to_dict(self) -> dict[str, int | str | None]:
        return {
            "po_number": self.po_number,
            "vendor_name": self.vendor_name,
            "invoices": self.invoices,
            "remaining_qty": self.remaining_qty,
            "posted": self.posted,
            "parked": self.parked,
        }


def po_remaining_rows(results: list[EngagementResult]) -> list[PoRemainingRow]:
    """One row per PO with the tightest remaining qty seen in this batch."""
    slots: dict[str, dict[str, object]] = {}
    for result in results:
        extracted = result.extracted
        po = extracted.po_number if extracted and extracted.po_number else "—"
        vendor = extracted.vendor_name if extracted else "unknown"
        slot = slots.setdefault(
            po,
            {
                "vendor": vendor,
                "invoices": 0,
                "posted": 0,
                "parked": 0,
                "remainders": [],
            },
        )
        if slot["vendor"] == "unknown" and vendor != "unknown":
            slot["vendor"] = vendor
        slot["invoices"] = int(slot["invoices"]) + 1
        if result.posting is not None:
            slot["posted"] = int(slot["posted"]) + 1
        elif result.exception is not None:
            slot["parked"] = int(slot["parked"]) + 1
        qty = _parse_qty(result.remaining_qty)
        if qty is not None:
            slot["remainders"].append(qty)

    rows: list[PoRemainingRow] = []
    for po, slot in slots.items():
        remainders: list[Decimal] = slot["remainders"]  # type: ignore[assignment]
        remaining: str | None = None
        if remainders:
            remaining = format_qty(min(remainders))
        rows.append(
            PoRemainingRow(
                po_number=po,
                vendor_name=str(slot["vendor"]),
                invoices=int(slot["invoices"]),
                remaining_qty=remaining,
                posted=int(slot["posted"]),
                parked=int(slot["parked"]),
            )
        )
    rows.sort(
        key=lambda row: (
            _parse_qty(row.remaining_qty) is None,
            _parse_qty(row.remaining_qty) or Decimal("0"),
            row.po_number,
        )
    )
    return rows


def batch_remaining_qty_total(results: list[EngagementResult]) -> Decimal:
    """Sum of per-PO minimum remaining quantities (open exposure in this batch)."""
    total = Decimal("0")
    for row in po_remaining_rows(results):
        qty = _parse_qty(row.remaining_qty)
        if qty is not None:
            total += qty
    return total


def po_remaining_lines(results: list[EngagementResult]) -> list[str]:
    rows = po_remaining_rows(results)
    if not rows:
        return ["  (none)"]
    total = format_qty(batch_remaining_qty_total(results))
    lines = [
        f"  batch remaining qty total: {total}",
        *[
            (
                f"  {row.po_number} ({row.vendor_name}): "
                f"{row.invoices} invoice{'s' if row.invoices != 1 else ''}, "
                f"remaining {row.remaining_qty or 'n/a'}, "
                f"posted {row.posted}, parked {row.parked}"
            )
            for row in rows
        ],
    ]
    return lines
