"""HTML inbox desk for the Alpenwerk AP fixture batch."""

from __future__ import annotations

from html import escape
from pathlib import Path

from document_to_erp.agent.loop import EngagementResult
from document_to_erp.agent.payment_terms import (
    days_until_due,
    due_label,
    effective_due_date,
    load_payment_terms,
)
from document_to_erp.approval_queue_aging import (
    approval_queue_aging_rows,
    approval_queue_bucket_counts,
)
from document_to_erp.demo_theme import DASHBOARD_CSS
from document_to_erp.desk_charts import PALETTE, bars, chart_row, donut
from document_to_erp.duplicate_pairs import duplicate_pairs
from document_to_erp.exception_codes import code_for_reason
from document_to_erp.paths import ERP_DIR
from document_to_erp.po_remaining_rollup import (
    batch_remaining_qty_total,
    format_qty,
    po_remaining_rows,
)
from document_to_erp.vendor_aging import (
    DESK_AS_OF,
    parked_bucket_counts,
    vendor_aging_rows,
)
from document_to_erp.vendor_scorecard import vendor_scorecard_rows


def _reason_bar_color(reason: str) -> str:
    if reason == "payment_hold":
        return PALETTE["warn"]
    if reason in ("duplicate_invoice", "duplicate_window"):
        return PALETTE["muted"]
    if reason == "posted_variance":
        return PALETTE["ok"]
    return PALETTE["bad"]


def render_reason_rollup_html(counts: dict[str, int]) -> str:
    if not counts:
        return (
            '<section class="reason-rollup">'
            "<h2>Exception reasons</h2>"
            '<p class="empty-state">No parked rows in this fixture batch.</p>'
            "</section>"
        )
    bar_rows = [(reason, float(n), _reason_bar_color(reason)) for reason, n in counts.items()]
    table_rows = []
    for reason, n in counts.items():
        code = code_for_reason(reason)
        table_rows.append(
            "<tr>"
            f"<td><code>{escape(reason)}</code></td>"
            f'<td class="code">{code}</td>'
            f"<td>{n}</td>"
            "</tr>"
        )
    table = (
        '<div class="card rollup-table"><table>'
        "<thead><tr><th>Reason</th><th>Code</th><th>Count</th></tr></thead>"
        f"<tbody>{''.join(table_rows)}</tbody></table></div>"
    )
    return (
        '<section class="reason-rollup">'
        "<h2>Exception reasons</h2>"
        "<p class=\"note\">Rollup for Thomas — amount, date, quantity, duplicate, and engagement-only codes in one glance.</p>"
        + chart_row(bars("Counts by reason", bar_rows), table)
        + "</section>"
    )


def render_vendor_rollup_html(rows: list[dict[str, object]]) -> str:
    if not rows:
        return (
            '<section class="vendor-rollup">'
            "<h2>Vendors</h2>"
            '<p class="empty-state">No vendor rows in this fixture batch.</p>'
            "</section>"
        )
    bar_rows = [
        (str(row["vendor"]), float(row["latency_ms"]), PALETTE["accent"])
        for row in rows
    ]
    table_rows = []
    for row in rows:
        table_rows.append(
            "<tr>"
            f"<td>{escape(str(row['vendor']))}</td>"
            f"<td>{int(row['invoices'])}</td>"
            f"<td>{int(row['posted'])}</td>"
            f"<td>{int(row['parked'])}</td>"
            f"<td>{float(row['latency_ms']):.1f}</td>"
            "</tr>"
        )
    table = (
        '<div class="card rollup-table"><table>'
        "<thead><tr><th>Vendor</th><th>Invoices</th><th>Posted</th>"
        "<th>Parked</th><th>Latency ms</th></tr></thead>"
        f"<tbody>{''.join(table_rows)}</tbody></table></div>"
    )
    slowest = escape(str(rows[0]["vendor"]))
    return (
        '<section class="vendor-rollup">'
        "<h2>Vendors</h2>"
        f'<p class="note">Slowest vendor on this batch: {slowest}. '
        "Latency is the sum of tool-call times, not a live ERP round trip.</p>"
        + chart_row(bars("Latency by vendor", bar_rows, " ms"), table)
        + "</section>"
    )


def render_vendor_aging_html(results: list[EngagementResult]) -> str:
    rows = vendor_aging_rows(results)
    buckets = parked_bucket_counts(results)
    if not rows:
        return (
            '<section class="vendor-aging">'
            "<h2>Parked aging</h2>"
            '<p class="empty-state">No parked invoices with an issue date.</p>'
            "</section>"
        )
    bar_rows = [
        (label, float(count), PALETTE["warn"] if label != "0-7d" else PALETTE["ok"])
        for label, count in buckets.items()
    ]
    table_rows = []
    for row in rows:
        table_rows.append(
            "<tr>"
            f"<td>{escape(row.vendor_name)}</td>"
            f"<td>{row.parked_count}</td>"
            f"<td>{row.oldest_days}</td>"
            f"<td><code>{escape(row.bucket)}</code></td>"
            "</tr>"
        )
    table = (
        '<div class="card rollup-table"><table>'
        "<thead><tr><th>Vendor</th><th>Parked</th><th>Oldest days</th>"
        "<th>Bucket</th></tr></thead>"
        f"<tbody>{''.join(table_rows)}</tbody></table></div>"
    )
    return (
        '<section class="vendor-aging">'
        "<h2>Parked aging</h2>"
        f'<p class="note">Age is days from issue date to {DESK_AS_OF.isoformat()}. '
        "Posted invoices are left out.</p>"
        + chart_row(bars("Parked by age", bar_rows), table)
        + "</section>"
    )


def _qty_bar(remaining_qty: str | None) -> float:
    if not remaining_qty:
        return 0.0
    try:
        return float(remaining_qty)
    except ValueError:
        return 0.0


def render_po_remaining_html(results: list[EngagementResult]) -> str:
    rows = po_remaining_rows(results)
    total = batch_remaining_qty_total(results)
    if not rows:
        return (
            '<section class="po-remaining">'
            "<h2>PO remaining qty</h2>"
            '<p class="empty-state">No purchase orders in this fixture batch.</p>'
            "</section>"
        )
    bar_rows = [
        (
            row.po_number,
            float(_qty_bar(row.remaining_qty)),
            PALETTE["accent"] if row.remaining_qty else PALETTE["muted"],
        )
        for row in rows
        if row.remaining_qty is not None
    ]
    table_rows = []
    for row in rows:
        table_rows.append(
            "<tr>"
            f"<td><code>{escape(row.po_number)}</code></td>"
            f"<td>{escape(row.vendor_name)}</td>"
            f"<td>{row.invoices}</td>"
            f"<td>{escape(row.remaining_qty or '—')}</td>"
            f"<td>{row.posted}</td>"
            f"<td>{row.parked}</td>"
            "</tr>"
        )
    table = (
        '<div class="card rollup-table"><table>'
        "<thead><tr><th>PO</th><th>Vendor</th><th>Invoices</th>"
        "<th>Remaining qty</th><th>Posted</th><th>Parked</th></tr></thead>"
        f"<tbody>{''.join(table_rows)}</tbody></table></div>"
    )
    chart = chart_row(bars("Remaining by PO", bar_rows), table) if bar_rows else table
    return (
        '<section class="po-remaining">'
        "<h2>PO remaining qty</h2>"
        f'<p class="note">Thomas asked for remaining qty on 18 Dec. '
        f"Each PO keeps the lowest remaining qty seen on its invoices "
        f"({format_qty(total)} units in this batch).</p>"
        + chart
        + "</section>"
    )


def render_approval_queue_aging_html(results: list[EngagementResult]) -> str:
    rows = approval_queue_aging_rows(results)
    buckets = approval_queue_bucket_counts(results)
    if not rows:
        return (
            '<section class="approval-queue-aging">'
            "<h2>Approval queue aging</h2>"
            '<p class="empty-state">No payment holds with an issue date in this batch.</p>'
            "</section>"
        )
    bar_rows = [
        (label, float(count), PALETTE["warn"] if label != "0-7d" else PALETTE["ok"])
        for label, count in buckets.items()
    ]
    table_rows = []
    for row in rows:
        table_rows.append(
            "<tr>"
            f"<td><code>{escape(row.invoice_number)}</code></td>"
            f"<td>{escape(row.vendor_name)}</td>"
            f"<td>{row.days}</td>"
            f"<td>{escape(row.bucket)}</td>"
            f"<td>{escape(row.amount_gap)}</td>"
            "</tr>"
        )
    table = (
        '<div class="card rollup-table"><table>'
        "<thead><tr><th>Invoice</th><th>Vendor</th><th>Days</th>"
        "<th>Bucket</th><th>Amount gap</th></tr></thead>"
        f"<tbody>{''.join(table_rows)}</tbody></table></div>"
    )
    return (
        '<section class="approval-queue-aging">'
        "<h2>Approval queue aging</h2>"
        f'<p class="note">Payment holds only, aged from issue date to {DESK_AS_OF.isoformat()}.</p>'
        + chart_row(bars("Holds by age", bar_rows), table)
        + "</section>"
    )


def render_vendor_scorecard_html(results: list[EngagementResult]) -> str:
    rows = vendor_scorecard_rows(results)
    if not rows:
        return (
            '<section class="vendor-scorecard">'
            "<h2>Vendor scorecard</h2>"
            '<p class="empty-state">No vendor rows in this fixture batch.</p>'
            "</section>"
        )
    bar_rows = [
        (
            row.vendor,
            float(row.parked_amount),
            PALETTE["bad"] if row.parked else PALETTE["ok"],
        )
        for row in rows
    ]
    table_rows = []
    for row in rows:
        oldest = str(row.oldest_parked_days) if row.oldest_parked_days is not None else "—"
        table_rows.append(
            "<tr>"
            f"<td>{escape(row.vendor)}</td>"
            f"<td><code>{escape(row.currency)}</code></td>"
            f"<td>{row.invoices}</td>"
            f"<td>{row.posted}</td>"
            f"<td>{row.clean_post_pct}%</td>"
            f"<td>{row.parked}</td>"
            f"<td>{escape(row.parked_amount)}</td>"
            f"<td>{oldest}</td>"
            f"<td>{row.net_days}d</td>"
            f"<td>{row.avg_latency_ms:.1f}</td>"
            "</tr>"
        )
    table = (
        '<div class="card rollup-table"><table>'
        "<thead><tr><th>Vendor</th><th>Currency</th><th>Invoices</th>"
        "<th>Posted</th><th>Clean post</th><th>Parked</th>"
        "<th>Parked value</th><th>Oldest parked</th><th>Terms</th>"
        "<th>Avg ms</th></tr></thead>"
        f"<tbody>{''.join(table_rows)}</tbody></table></div>"
    )
    return (
        '<section class="vendor-scorecard">'
        "<h2>Vendor scorecard</h2>"
        '<p class="note">Clean post rate is posted / invoices. Parked value is '
        "the invoice total of parked rows in the vendor invoice currency. "
        "Oldest parked is days from issue date to "
        f"{DESK_AS_OF.isoformat()}.</p>"
        + chart_row(bars("Parked value by vendor", bar_rows), table)
        + "</section>"
    )


def render_duplicate_pairs_html(results: list[EngagementResult]) -> str:
    pairs = duplicate_pairs(results)
    if not pairs:
        return (
            '<section class="duplicate-pairs">'
            "<h2>Duplicate pairs</h2>"
            '<p class="empty-state">No duplicate rows in this fixture batch.</p>'
            "</section>"
        )
    rows = []
    for pair in pairs:
        days = str(pair.days_apart) if pair.days_apart is not None else "—"
        delta = str(pair.number_delta) if pair.number_delta is not None else "—"
        rows.append(
            "<tr>"
            f"<td class='invoice'><code>{escape(pair.invoice)}</code></td>"
            f"<td>{escape(pair.vendor)}</td>"
            f"<td><code>{escape(pair.reason)}</code></td>"
            f"<td class='matched'>{escape(pair.matched_posting or '—')}</td>"
            f"<td>{escape(pair.matched_issue_date or '—')}</td>"
            f"<td>{days}</td>"
            f"<td>{delta}</td>"
            f"<td>{escape(pair.amount)} {escape(pair.currency)}</td>"
            "</tr>"
        )
    table = (
        '<div class="card rollup-table"><table>'
        "<thead><tr><th>Parked invoice</th><th>Vendor</th><th>Reason</th>"
        "<th>Matched posting</th><th>Matched date</th><th>Days apart</th>"
        "<th>Number delta</th><th>Amount</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )
    return (
        '<section class="duplicate-pairs">'
        "<h2>Duplicate pairs</h2>"
        '<p class="note">Each parked duplicate beside the posting it collided '
        "with, so Thomas can check the original before closing either row.</p>"
        + table
        + "</section>"
    )


def operator_close_html(results: list[EngagementResult]) -> str:
    from document_to_erp.demo_report import batch_close_line, outcome_counts

    counts = outcome_counts(results)
    parked = counts["held"] + counts["exception"] + counts["duplicate"]
    hold_ids = [
        result.extracted.invoice_number
        for result in results
        if result.exception is not None
        and result.exception.reason == "payment_hold"
        and result.extracted is not None
    ]
    if not results:
        return (
            '<section class="operator-close needs-human">'
            "<h2>Operator close</h2>"
            '<p class="verdict">No invoices ran in this batch.</p>'
            '<p class="next">Next: load the golden fixtures and run '
            "<code>python -m document_to_erp demo --reconcile</code>.</p>"
            "</section>"
        )
    if parked:
        hold_bit = (
            f" Lena reviews {', '.join(hold_ids)} on the approval queue."
            if hold_ids
            else ""
        )
        next_line = (
            f"Thomas works the {counts['exception']} exception rows and "
            f"{counts['duplicate']} duplicate rows.{hold_bit} "
            "Live posting stays off."
        )
        tone = "needs-human"
        verdict = (
            f"{counts['posted']} posted in the mock, {parked} parked for a human. "
            f"{batch_close_line(results)}."
        )
    else:
        tone = ""
        verdict = f"All {counts['posted']} invoices posted in the mock. {batch_close_line(results)}."
        next_line = "Next: Lena can file the posted rows. Live posting stays off."
    return (
        f'<section class="operator-close {tone}">'
        "<h2>Operator close</h2>"
        f'<p class="verdict">{escape(verdict)}</p>'
        f'<p class="next">{escape(next_line)}</p>'
        "</section>"
    )


def _inbox_rows(results: list[EngagementResult], net_days: int = 30) -> str:
    from document_to_erp.demo_report import _row_status

    if not results:
        return (
            '<tr><td colspan="9" class="empty-state">'
            "No invoices in this fixture batch.</td></tr>"
        )
    rows = []
    for result in results:
        extracted = result.extracted
        number = escape(extracted.invoice_number if extracted else "?")
        vendor = escape(extracted.vendor_name if extracted else "?")
        po = escape(extracted.po_number or "—" if extracted else "—")
        total = escape(f"{extracted.total} {extracted.currency}" if extracted else "?")
        due = effective_due_date(
            extracted.issue_date if extracted else None,
            extracted.due_date if extracted else None,
            net_days=net_days,
        )
        due_days = days_until_due(due, as_of=DESK_AS_OF)
        due_text = escape(f"{due} · {due_label(due_days)}" if due else "—")
        terms = escape(f"net {net_days}d" if due else "—")
        remaining = escape(result.remaining_qty or "—")
        css, pill, outcome = _row_status(result)
        tools = escape(" → ".join(c.name for c in result.tool_calls))
        rows.append(
            "<tr class='"
            + css
            + f"'><td class='invoice'>{number}</td><td class='vendor'>{vendor}</td>"
            + f"<td class='po'>{po}</td>"
            + f"<td>{total}</td><td class='due'>{due_text}</td><td class='terms'>{terms}</td>"
            + f"<td>{remaining}</td>"
            + f"<td><span class='pill {pill}'>{escape(outcome)}</span></td>"
            + f"<td class='tools'>{tools}</td></tr>"
        )
    return "\n".join(rows)


def render_inbox_html(results: list[EngagementResult]) -> str:
    from document_to_erp.demo_report import (
        exception_reason_counts,
        live_banner,
        outcome_counts,
        vendor_rollups,
    )

    counts = outcome_counts(results)
    remaining_total = format_qty(batch_remaining_qty_total(results))
    net_days = load_payment_terms(ERP_DIR).default_net_days
    banner = escape(live_banner())
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>Alpenwerk AP worklist (mock)</title>
  <style>
{DASHBOARD_CSS}
  </style>
</head>
<body>
  <div class="shell">
  <header class="topbar">
    <div>
      <div class="brand">Alpenwerk AP · mock ERP</div>
      <h1>Alpenwerk AG — AP inbox</h1>
      <p class="note">{banner}</p>
    </div>
    <div class="desk-meta"><span class="desk-chip">Fictional fixtures</span></div>
  </header>
  {operator_close_html(results)}
  <p class="note">Fictional manufacturer. Fixture invoices only. Remaining PO quantity added after Thomas asked for it in the 18 Dec kickoff. VAT ids are invented CHE-123.456.789 values.</p>
  <section class="kpis">
    <article class="kpi posted"><span class="label">Posted</span><span class="value">{counts['posted']}</span></article>
    <article class="kpi held"><span class="label">Held</span><span class="value">{counts['held']}</span></article>
    <article class="kpi exception"><span class="label">Exception</span><span class="value">{counts['exception']}</span></article>
    <article class="kpi duplicate"><span class="label">Duplicate</span><span class="value">{counts['duplicate']}</span></article>
    <article class="kpi queue"><span class="label">Approval queue</span><span class="value">{counts['approval_queue']}</span></article>
    <article class="kpi remaining"><span class="label">PO remaining qty</span><span class="value">{escape(remaining_total)}</span></article>
  </section>
  <div class="inbox-filter">
    <input type="radio" name="inbox-status" id="filter-all" checked/>
    <input type="radio" name="inbox-status" id="filter-posted"/>
    <input type="radio" name="inbox-status" id="filter-held"/>
    <input type="radio" name="inbox-status" id="filter-exception"/>
    <input type="radio" name="inbox-status" id="filter-duplicate"/>
    <div class="filter-bar" role="radiogroup" aria-label="Filter inbox rows">
      <label for="filter-all">All</label>
      <label for="filter-posted">Posted</label>
      <label for="filter-held">Held</label>
      <label for="filter-exception">Exception</label>
      <label for="filter-duplicate">Duplicate</label>
    </div>
    <p class="note">Parked rows also land in <code>.demo-output/exceptions.csv</code> after <code>demo --export-exceptions</code>.</p>
    <div class="card table-scroll inbox-table">
    <table>
      <thead>
        <tr>
          <th>Invoice</th><th>Vendor</th><th>PO</th><th>Total</th>
          <th>Due date</th><th>Terms</th>
          <th>PO remaining qty</th><th>Status</th><th class="tools">Tools</th>
        </tr>
      </thead>
      <tbody>
{_inbox_rows(results, net_days)}
      </tbody>
    </table>
    </div>
  </div>
  {chart_row(
      donut("Outcome mix", [
          ("Posted", counts["posted"], PALETTE["ok"]),
          ("Held", counts["held"], PALETTE["warn"]),
          ("Exception", counts["exception"], PALETTE["bad"]),
          ("Duplicate", counts["duplicate"], PALETTE["muted"]),
      ]),
      bars("Queue vs parked", [
          ("Posted", counts["posted"], PALETTE["ok"]),
          ("Held", counts["held"], PALETTE["warn"]),
          ("Exception", counts["exception"], PALETTE["bad"]),
          ("Approval queue", counts["approval_queue"], PALETTE["accent"]),
      ]),
  )}
  {render_reason_rollup_html(exception_reason_counts(results))}
  {render_vendor_scorecard_html(results)}
  {render_duplicate_pairs_html(results)}
  {render_vendor_rollup_html(vendor_rollups(results))}
  {render_vendor_aging_html(results)}
  {render_po_remaining_html(results)}
  {render_approval_queue_aging_html(results)}
  </div>
</body>
</html>
"""


def write_inbox_html(results: list[EngagementResult], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_inbox_html(results), encoding="utf-8")
    return path
