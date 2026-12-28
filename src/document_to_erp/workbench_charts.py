"""Reactive chart aggregation and markup for the live clerk workbench. No Shiny import here."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from html import escape

from document_to_erp.desk_charts import PALETTE, bars, donut
from document_to_erp.po_remaining_rollup import format_qty
from document_to_erp.vendor_aging import DESK_AS_OF, age_bucket_label

OUTCOMES: tuple[tuple[str, str, str], ...] = (
    ("posted", "Posted", PALETTE["ok"]),
    ("held", "Held", PALETTE["warn"]),
    ("exception", "Exception", PALETTE["bad"]),
    ("duplicate", "Duplicate", PALETTE["muted"]),
)
AGING_BUCKETS: tuple[str, ...] = ("0-7d", "8-14d", "15-30d", "31+d")
_AGING_COLORS = {
    "0-7d": PALETTE["ok"],
    "8-14d": PALETTE["warn"],
    "15-30d": PALETTE["alt"],
    "31+d": PALETTE["bad"],
}


def _parse_qty(value: object) -> Decimal | None:
    if value in (None, "", "—"):
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def _reason_color(reason: str) -> str:
    if reason == "payment_hold":
        return PALETTE["warn"]
    if reason in ("duplicate_invoice", "duplicate_window"):
        return PALETTE["muted"]
    if reason == "posted_variance":
        return PALETTE["ok"]
    return PALETTE["bad"]


def outcome_mix(rows: list[dict[str, str]]) -> dict[str, int]:
    counts = {key: 0 for key, _, _ in OUTCOMES}
    for row in rows:
        status = row.get("status", "")
        if status in counts:
            counts[status] += 1
    return counts


def reason_mix(rows: list[dict[str, str]]) -> dict[str, int]:
    tallies: dict[str, int] = {}
    for row in rows:
        reason = row.get("reason") or ""
        if reason:
            tallies[reason] = tallies.get(reason, 0) + 1
    return dict(sorted(tallies.items(), key=lambda item: (-item[1], item[0])))


def aging_mix(
    rows: list[dict[str, str]],
    meta: dict[str, dict[str, object]],
    as_of: date = DESK_AS_OF,
) -> dict[str, int]:
    counts = {label: 0 for label in AGING_BUCKETS}
    for row in rows:
        if row.get("status") == "posted":
            continue
        info = meta.get(row.get("invoice", ""), {})
        issued = info.get("issue_date")
        if not issued:
            continue
        days = max(0, (as_of - date.fromisoformat(str(issued))).days)
        counts[age_bucket_label(days)] += 1
    return counts


def po_remaining_mix(
    rows: list[dict[str, str]],
) -> list[tuple[str, Decimal | None]]:
    slots: dict[str, Decimal | None] = {}
    for row in rows:
        po = row.get("po") or "—"
        if po == "—":
            continue
        qty = _parse_qty(row.get("remaining_qty"))
        if po not in slots:
            slots[po] = qty
        elif qty is not None and (slots[po] is None or qty < slots[po]):
            slots[po] = qty
    return sorted(
        slots.items(),
        key=lambda item: (item[1] is None, item[1] or Decimal("0"), item[0]),
    )


def visible_remaining_qty(rows: list[dict[str, str]]) -> str:
    total = Decimal("0")
    for _po, qty in po_remaining_mix(rows):
        if qty is not None:
            total += qty
    return format_qty(total)


def vendor_latency_mix(
    rows: list[dict[str, str]],
    meta: dict[str, dict[str, object]],
) -> dict[str, float]:
    totals: dict[str, float] = {}
    for row in rows:
        vendor = row.get("vendor") or "unknown"
        info = meta.get(row.get("invoice", ""), {})
        spent = float(info.get("latency_ms") or 0.0)
        totals[vendor] = totals.get(vendor, 0.0) + spent
    ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    return {vendor: round(ms, 3) for vendor, ms in ordered}


def _kpi(kind: str, label: str, value: str, sub: str = "", share: float | None = None) -> str:
    sub_html = f'<span class="kpi-sub">{escape(sub)}</span>' if sub else ""
    bar_html = ""
    if share is not None:
        width = max(0.0, min(100.0, share * 100.0))
        bar_html = f'<span class="kpi-bar"><i style="width:{width:.1f}%"></i></span>'
    return (
        f'<article class="kpi {escape(kind)}" data-kpi="{escape(kind)}">'
        f'<span class="label">{escape(label)}</span>'
        f'<span class="value">{escape(value)}</span>{sub_html}{bar_html}</article>'
    )


def render_kpi_strip(rows: list[dict[str, str]], total_rows: int) -> str:
    counts = outcome_mix(rows)
    visible = len(rows)
    denom = visible or 1
    cards = [
        _kpi("visible", "Rows in view", str(visible), f"of {total_rows}", visible / (total_rows or 1)),
        _kpi("posted", "Posted", str(counts["posted"]), "clean in the mock", counts["posted"] / denom),
        _kpi("held", "Held", str(counts["held"]), "awaiting approval", counts["held"] / denom),
        _kpi("exception", "Exception", str(counts["exception"]), "parked for Thomas", counts["exception"] / denom),
        _kpi("duplicate", "Duplicate", str(counts["duplicate"]), "matched a posting", counts["duplicate"] / denom),
        _kpi("remaining", "PO remaining qty", visible_remaining_qty(rows), "in view"),
    ]
    return f'<section class="workbench-kpis kpis" data-wb-kpi>{"".join(cards)}</section>'


def _empty_card(title: str, message: str) -> str:
    return (
        f'<article class="chart-card"><h2>{escape(title)}</h2>'
        f'<p class="chart-empty">{escape(message)}</p></article>'
    )


def _card(kind: str, markup: str) -> str:
    return f'<div class="wb-chart {kind}-card" data-chart="{kind}">{markup}</div>'


def render_chart_band(
    rows: list[dict[str, str]],
    meta: dict[str, dict[str, object]],
    total_rows: int,
) -> str:
    head = (
        '<header class="wb-charts-head">'
        '<span class="wb-live"><i></i>Live view</span>'
        f'<span class="wb-scope">Showing <b>{len(rows)}</b> of {total_rows} invoices</span>'
        '<span class="wb-note">Charts follow the clerk filters.</span>'
        "</header>"
    )
    if not rows:
        body = (
            '<div class="wb-chart-grid">'
            '<article class="chart-card wb-empty" data-chart="empty">'
            "<h2>No rows in view</h2>"
            '<p class="chart-empty">Widen the clerk filters to bring invoices back into the charts.</p>'
            "</article></div>"
        )
        return f'<section class="wb-charts" data-wb-charts>{head}{body}</section>'

    counts = outcome_mix(rows)
    outcome_card = donut(
        "Outcome mix",
        [(label, float(counts[key]), color) for key, label, color in OUTCOMES],
        center=str(len(rows)),
        center_label="rows",
    )

    reasons = reason_mix(rows)
    if reasons:
        reason_card = bars(
            "Exception reasons",
            [(reason, float(n), _reason_color(reason)) for reason, n in reasons.items()],
        )
    else:
        reason_card = _empty_card("Exception reasons", "No parked reasons in this view.")

    aging = aging_mix(rows, meta)
    aging_card = bars(
        "Parked aging",
        [(label, float(n), _AGING_COLORS[label]) for label, n in aging.items()],
        note=f"Days from issue date to {DESK_AS_OF.isoformat()}. Posted rows left out.",
    )

    po_rows = po_remaining_mix(rows)
    if po_rows:
        po_bars = []
        for po, qty in po_rows:
            if qty is None:
                po_bars.append((f"{po} (n/a)", 0.0, PALETTE["muted"]))
            else:
                color = PALETTE["accent"] if qty > 0 else PALETTE["alt"]
                po_bars.append((po, float(qty), color))
        po_card = bars("Remaining qty by PO", po_bars)
    else:
        po_card = _empty_card("Remaining qty by PO", "No purchase orders in this view.")

    latency = vendor_latency_mix(rows, meta)
    latency_card = bars(
        "Tool latency by vendor",
        [(vendor, ms, PALETTE["accent"]) for vendor, ms in latency.items()],
        unit=" ms",
        note="Sum of local tool-call time, not a live ERP round trip.",
    )

    grid = (
        '<div class="wb-chart-grid">'
        + _card("outcome", outcome_card)
        + _card("reasons", reason_card)
        + _card("aging", aging_card)
        + _card("po", po_card)
        + _card("latency", latency_card)
        + "</div>"
    )
    return f'<section class="wb-charts" data-wb-charts>{head}{grid}</section>'
