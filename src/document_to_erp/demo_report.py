"""Customer-facing demo text and a local HTML inbox."""

from __future__ import annotations

from document_to_erp.agent.loop import EngagementResult
from document_to_erp.approval_queue import hold_queue_rows
from document_to_erp.approval_queue_aging import approval_queue_aging_lines
from document_to_erp.flags import ENV_LIVE_POSTING, live_posting_enabled
from document_to_erp.duplicate_pairs import duplicate_pairs_lines
from document_to_erp.inbox_html import (
    render_approval_queue_aging_html,
    render_duplicate_pairs_html,
    render_inbox_html,
    render_po_remaining_html,
    render_reason_rollup_html,
    render_vendor_aging_html,
    render_vendor_rollup_html,
    render_vendor_scorecard_html,
    write_inbox_html,
)
from document_to_erp.po_remaining_rollup import po_remaining_lines
from document_to_erp.vendor_aging import DESK_AS_OF, vendor_aging_lines
from document_to_erp.vendor_scorecard import vendor_scorecard_lines

__all__ = [
    "batch_close_line",
    "clerk_summary",
    "describe_result",
    "exception_reason_counts",
    "live_banner",
    "outcome_counts",
    "reason_rollup_lines",
    "reconciliation_line",
    "render_approval_queue_aging_html",
    "render_duplicate_pairs_html",
    "render_inbox_html",
    "render_po_remaining_html",
    "render_reason_rollup_html",
    "render_vendor_aging_html",
    "render_vendor_rollup_html",
    "render_vendor_scorecard_html",
    "vendor_rollup_lines",
    "vendor_rollups",
    "write_inbox_html",
]


def live_banner() -> str:
    state = "ON" if live_posting_enabled() else "OFF"
    return (
        f"Alpenwerk AP worklist (mock ERP). Live posting: {state}. "
        f"No API key. {ENV_LIVE_POSTING} stays off."
    )


def describe_result(result: EngagementResult) -> str:
    extracted = result.extracted
    number = extracted.invoice_number if extracted else "?"
    vendor = extracted.vendor_name if extracted else "?"
    po = extracted.po_number if extracted else "?"
    total = f"{extracted.total} {extracted.currency}" if extracted else "?"
    remaining = result.remaining_qty or "n/a"
    if result.posting is not None:
        warning = ""
        if result.posting.warning:
            warning = f" Warning {result.posting.warning}."
        return (
            f"{number}: POST for Lena to review in the mock. "
            f"{vendor} / {po} / {total}.{warning} "
            f"Remaining PO qty before this booking: {remaining}."
        )
    if result.exception is not None:
        case = result.exception
        extra = ""
        if case.detail:
            extra += f" {case.detail}."
        if case.expected_total is not None and case.actual_total is not None:
            extra += f" PO {case.expected_total} vs invoice {case.actual_total}."
        return (
            f"{number}: EXCEPTION for Thomas ({case.reason}). "
            f"{vendor} / {po} / {total}.{extra} Remaining PO qty: {remaining}."
        )
    return f"{number}: no posting and no exception"


def reconciliation_line(results: list[EngagementResult]) -> tuple[str, bool]:
    from decimal import Decimal

    from document_to_erp.models import as_money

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
    balanced = extracted == posted + held + parked
    line = (
        f"reconcile: extracted {extracted} posted {posted} held {held} "
        f"exception {parked}"
    )
    return line, balanced


def outcome_counts(results: list[EngagementResult]) -> dict[str, int]:
    posted = 0
    held = 0
    duplicate = 0
    exception = 0
    for result in results:
        reason = result.exception.reason if result.exception else ""
        if result.posting is not None:
            posted += 1
        elif reason == "payment_hold":
            held += 1
        elif reason in ("duplicate_invoice", "duplicate_window"):
            duplicate += 1
        elif result.exception is not None:
            exception += 1
    return {
        "posted": posted,
        "held": held,
        "exception": exception,
        "duplicate": duplicate,
        "approval_queue": len(hold_queue_rows(results)),
    }


def exception_reason_counts(results: list[EngagementResult]) -> dict[str, int]:
    """Parked-row counts keyed by exception reason (sorted by count desc, then name)."""
    tallies: dict[str, int] = {}
    for result in results:
        if result.exception is None:
            continue
        reason = result.exception.reason
        tallies[reason] = tallies.get(reason, 0) + 1
    return dict(sorted(tallies.items(), key=lambda item: (-item[1], item[0])))


def reason_rollup_lines(counts: dict[str, int]) -> list[str]:
    if not counts:
        return ["  (none)"]
    return [f"  {reason}: {n}" for reason, n in counts.items()]


def vendor_rollups(results: list[EngagementResult]) -> list[dict[str, object]]:
    """Per-vendor invoice, parked, and latency totals, slowest first."""
    rows: dict[str, dict[str, object]] = {}
    for result in results:
        vendor = result.extracted.vendor_name if result.extracted else "unknown"
        slot = rows.setdefault(
            vendor,
            {"vendor": vendor, "invoices": 0, "parked": 0, "posted": 0, "latency_ms": 0.0},
        )
        slot["invoices"] = int(slot["invoices"]) + 1
        slot["latency_ms"] = float(slot["latency_ms"]) + sum(
            call.latency_ms for call in result.tool_calls
        )
        if result.posting is not None:
            slot["posted"] = int(slot["posted"]) + 1
        elif result.exception is not None:
            slot["parked"] = int(slot["parked"]) + 1
    ordered = sorted(
        rows.values(),
        key=lambda row: (-float(row["latency_ms"]), str(row["vendor"])),
    )
    for row in ordered:
        row["latency_ms"] = round(float(row["latency_ms"]), 3)
    return ordered


def vendor_rollup_lines(rows: list[dict[str, object]]) -> list[str]:
    if not rows:
        return ["  (none)"]
    return [
        (
            f"  {row['vendor']}: invoices {row['invoices']}, "
            f"posted {row['posted']}, parked {row['parked']}, "
            f"{float(row['latency_ms']):.1f} ms"
        )
        for row in rows
    ]


def batch_close_line(results: list[EngagementResult]) -> str:
    counts = outcome_counts(results)
    vendor_ms: dict[str, float] = {}
    for result in results:
        vendor = result.extracted.vendor_name if result.extracted else "unknown"
        spent = sum(call.latency_ms for call in result.tool_calls)
        vendor_ms[vendor] = vendor_ms.get(vendor, 0.0) + spent
    slowest = "none"
    slowest_ms = 0.0
    if vendor_ms:
        slowest = max(vendor_ms, key=vendor_ms.get)
        slowest_ms = vendor_ms[slowest]
    return (
        f"batch close: posted {counts['posted']}, held {counts['held']}, "
        f"exception {counts['exception']}, duplicate {counts['duplicate']}, "
        f"slowest vendor {slowest} ({slowest_ms:.1f} ms)"
    )


def clerk_summary(results: list[EngagementResult]) -> str:
    posted = [r for r in results if r.posting is not None]
    parked = [r for r in results if r.exception is not None]
    queue_n = len(hold_queue_rows(results))
    lines = [
        live_banner(),
        "What the clerk sees:",
        f"  posted (mock): {len(posted)}",
        f"  needs a human: {len(parked)}",
        f"  approval queue: {queue_n}",
        "Thomas asked on 18 Dec to show remaining PO quantity. It is on every row.",
        batch_close_line(results),
        "Exception reason rollup:",
        *reason_rollup_lines(exception_reason_counts(results)),
        "Vendor scorecard:",
        *vendor_scorecard_lines(results),
        "Duplicate pairs:",
        *duplicate_pairs_lines(results),
        "Vendor rollup:",
        *vendor_rollup_lines(vendor_rollups(results)),
        f"Vendor aging as of {DESK_AS_OF.isoformat()}:",
        *vendor_aging_lines(results),
        "PO remaining qty rollup:",
        *po_remaining_lines(results),
        f"Approval queue aging as of {DESK_AS_OF.isoformat()}:",
        *approval_queue_aging_lines(results),
        reconciliation_line(results)[0],
        "Nico can read the tool-call log (name, args, latency_ms). No outbound ERP HTTP.",
    ]
    for result in results:
        lines.append("  " + describe_result(result))
        tools = ", ".join(
            f"{c.name} {c.latency_ms:.1f}ms" for c in result.tool_calls
        )
        lines.append(f"    tools: {tools}")
    return "\n".join(lines)


def _row_status(result: EngagementResult) -> tuple[str, str, str]:
    if result.posting is not None:
        label = f"posted {result.posting.posting_id}"
        return "posted", "posted", label
    if result.exception is not None:
        reason = result.exception.reason
        if reason == "payment_hold":
            return "held", "held", f"held {reason}"
        if reason in ("duplicate_invoice", "duplicate_window"):
            return "duplicate", "duplicate", f"duplicate {reason}"
        return "exception", "exception", f"exception {reason}"
    return "unknown", "unknown", "unknown"
