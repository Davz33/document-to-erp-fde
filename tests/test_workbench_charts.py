"""Workbench chart aggregation and markup without starting Shiny."""

from __future__ import annotations

from document_to_erp.workbench import inbox_rows, invoice_meta, run_golden_batch
from document_to_erp.workbench_charts import (
    aging_mix,
    outcome_mix,
    po_remaining_mix,
    reason_mix,
    render_chart_band,
    render_kpi_strip,
    vendor_latency_mix,
    visible_remaining_qty,
)


def test_outcome_and_reason_mix_on_golden_rows() -> None:
    rows = inbox_rows()
    counts = outcome_mix(rows)
    assert counts == {"posted": 1, "held": 1, "exception": 5, "duplicate": 0}
    reasons = reason_mix(rows)
    assert reasons["amount_out_of_tolerance"] == 1
    assert reasons["payment_hold"] == 1
    assert sum(reasons.values()) == 6


def test_aging_skips_posted_and_counts_buckets() -> None:
    batch = run_golden_batch()
    rows = inbox_rows(batch)
    counts = aging_mix(rows, invoice_meta(batch))
    assert sum(counts.values()) == 6
    assert counts["8-14d"] == 6
    assert counts["31+d"] == 0


def test_po_remaining_mix_keeps_tightest_qty_per_po() -> None:
    rows = inbox_rows()
    mix = po_remaining_mix(rows)
    assert [po for po, _qty in mix] == ["PO-4401", "PO-4402", "PO-4499"]
    assert str(mix[0][1]) == "0"
    assert str(mix[1][1]) == "4"
    assert mix[2][1] is None
    assert visible_remaining_qty(rows) == "4"


def test_vendor_latency_mix_sums_tool_time_slowest_first() -> None:
    batch = run_golden_batch()
    latency = vendor_latency_mix(inbox_rows(batch), invoice_meta(batch))
    vendors = list(latency)
    assert vendors[0] == "Stahlring GmbH"
    assert latency["Stahlring GmbH"] > latency["Nordlicht Papier AG"]
    assert round(sum(latency.values()), 3) == round(
        sum(info["latency_ms"] for info in invoice_meta(batch).values()), 3
    )


def test_chart_band_renders_donut_and_bars_for_filters() -> None:
    batch = run_golden_batch()
    rows = inbox_rows(batch)
    meta = invoice_meta(batch)
    html = render_chart_band(rows, meta, len(rows))
    assert 'data-wb-charts' in html
    assert 'class="donut"' in html
    assert "Outcome mix" in html
    assert "Exception reasons" in html
    assert "Parked aging" in html
    assert "Remaining qty by PO" in html
    assert "Tool latency by vendor" in html
    assert ":root {{" not in html

    held = [row for row in rows if row["status"] == "held"]
    held_html = render_chart_band(held, meta, len(rows))
    assert "Showing <b>1</b> of 7 invoices" in held_html
    assert "payment_hold" in held_html
    assert "amount_out_of_tolerance" not in held_html


def test_empty_filter_shows_empty_state() -> None:
    batch = run_golden_batch()
    rows = inbox_rows(batch)
    meta = invoice_meta(batch)
    html = render_chart_band([], meta, len(rows))
    assert "No rows in view" in html
    assert 'class="donut"' not in html
    kpis = render_kpi_strip([], len(rows))
    assert "Rows in view" in kpis
    assert "of 7" in kpis


def test_kpi_strip_shows_filtered_counts() -> None:
    rows = inbox_rows()
    kpis = render_kpi_strip(rows, len(rows))
    assert 'data-kpi="visible"' in kpis
    assert 'data-kpi="posted"' in kpis
    assert "in view" in kpis
    assert "of 7" in kpis
