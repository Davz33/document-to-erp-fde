"""Same decision table as rattle/ap_match/src/main.rt and cpp/src/ap_match.cpp."""

from __future__ import annotations

POSTED = 0
UNKNOWN_VENDOR = 1
MISSING_PO = 2
PO_CLOSED = 3
VENDOR_MISMATCH = 4
CURRENCY_MISMATCH = 5
QTY_OVER = 6
TOTAL_MISMATCH = 7
DUPLICATE = 8
DUPLICATE_WINDOW = 9
AMOUNT_BAND = 10
DATE_BAND = 11
PAYMENT_HOLD = 12
POSTED_VARIANCE = 13
PAYMENT_TERMS = 14
N_OUTCOMES = 15

NAMES = (
    "posted",
    "unknown_vendor",
    "missing_po",
    "po_closed",
    "vendor_mismatch",
    "currency_mismatch",
    "qty_over_remaining",
    "total_mismatch",
    "duplicate_invoice",
    "duplicate_window",
    "amount_out_of_tolerance",
    "date_out_of_tolerance",
    "payment_hold",
    "posted_variance",
    "payment_terms_invalid",
)


def decide(
    vendor_found: int,
    po_found: int,
    po_open: int,
    currency_ok: int,
    vendor_po_ok: int,
    remaining: int,
    inv_qty: int,
    po_total: int,
    inv_total: int,
    duplicate: int,
    dup_window: int = 0,
    amount_delta: int = 0,
    date_delta: int = 0,
    amount_tol: int = 0,
    date_tol: int = 0,
    hold_above: int | None = None,
    due_slip: int = 0,
) -> int:
    if amount_delta == 0 and po_total != inv_total:
        amount_delta = abs(po_total - inv_total)
    if vendor_found == 0:
        return UNKNOWN_VENDOR
    if po_found == 0:
        return MISSING_PO
    if duplicate != 0:
        return DUPLICATE
    if dup_window != 0:
        return DUPLICATE_WINDOW
    if po_open == 0:
        return PO_CLOSED
    if vendor_po_ok == 0:
        return VENDOR_MISMATCH
    if currency_ok == 0:
        return CURRENCY_MISMATCH
    if due_slip > 0:
        return PAYMENT_TERMS
    if inv_qty > remaining:
        return QTY_OVER
    if amount_delta > amount_tol:
        return TOTAL_MISMATCH if amount_tol == 0 else AMOUNT_BAND
    if date_delta > date_tol:
        return DATE_BAND
    ceiling = amount_tol if hold_above is None else hold_above
    if amount_delta > ceiling:
        return PAYMENT_HOLD
    if amount_delta > 0:
        return POSTED_VARIANCE
    return POSTED


def classify_line(line: str) -> int | None:
    parts = line.strip().split("\t")
    if len(parts) < 10:
        return None
    nums = [int(part) for part in parts[:10]]
    dup_window = int(parts[10]) if len(parts) > 10 else 0
    po_total = nums[7]
    inv_total = nums[8]
    amount_delta = int(parts[11]) if len(parts) > 11 else abs(po_total - inv_total)
    date_delta = int(parts[12]) if len(parts) > 12 else 0
    amount_tol = int(parts[13]) if len(parts) > 13 else 0
    date_tol = int(parts[14]) if len(parts) > 14 else 0
    hold_above = int(parts[15]) if len(parts) > 15 else None
    due_slip = int(parts[20]) if len(parts) > 20 else 0
    return decide(
        *nums,
        dup_window,
        amount_delta,
        date_delta,
        amount_tol,
        date_tol,
        hold_above,
        due_slip,
    )


def tally_text(text: str) -> tuple[int, list[int]]:
    rows, counts, _vendor, _elapsed, _money = scan_text(text)
    return rows, counts


def _booked_amount(parts: list[str], code: int) -> tuple[int, int]:
    """Invoice cents, and the cents that land in the outcome bucket."""
    invoice = int(parts[8])
    booked = int(parts[18]) if len(parts) > 18 else invoice
    return invoice, booked


def scan_text(text: str) -> tuple[int, list[int], int, int, tuple[int, int, int, int]]:
    counts = [0] * N_OUTCOMES
    rows = 0
    slowest_vendor = 0
    slowest_us = -1
    extracted = posted = held = parked = 0
    for raw in text.splitlines():
        if not raw:
            continue
        code = classify_line(raw)
        if code is None:
            continue
        counts[code] += 1
        rows += 1
        parts = raw.strip().split("\t")
        vendor = int(parts[16]) if len(parts) > 16 else 0
        elapsed = int(parts[17]) if len(parts) > 17 else 0
        if elapsed > slowest_us:
            slowest_us = elapsed
            slowest_vendor = vendor
        invoice_cents, booked = _booked_amount(parts, code)
        extracted += invoice_cents
        if code in (POSTED, POSTED_VARIANCE):
            posted += booked
        elif code == PAYMENT_HOLD:
            held += booked
        else:
            parked += booked
    if slowest_us < 0:
        slowest_us = 0
    return rows, counts, slowest_vendor, slowest_us, (extracted, posted, held, parked)


def batch_counts(text: str) -> dict[str, int]:
    rows, counts, vendor, elapsed, money = scan_text(text)
    posted = counts[POSTED] + counts[POSTED_VARIANCE]
    held = counts[PAYMENT_HOLD]
    duplicate = counts[DUPLICATE] + counts[DUPLICATE_WINDOW]
    extracted, posted_cents, held_cents, parked_cents = money
    out = {"rows": rows, "slowest_vendor_code": vendor, "slowest_us": elapsed}
    for i, name in enumerate(NAMES):
        out[name] = counts[i]
    out["posted_count"] = posted
    out["held_count"] = held
    out["duplicate_count"] = duplicate
    out["exception_count"] = rows - posted - held - duplicate
    out["reconcile_extracted"] = extracted
    out["reconcile_posted"] = posted_cents
    out["reconcile_held"] = held_cents
    out["reconcile_exception"] = parked_cents
    return out


def totals_balance(summary: dict[str, int]) -> bool:
    extracted = summary["reconcile_extracted"]
    return extracted == (
        summary["reconcile_posted"] + summary["reconcile_held"] + summary["reconcile_exception"]
    )
