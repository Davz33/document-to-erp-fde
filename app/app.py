from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd
from shiny import reactive, render
from shiny.express import input, ui

from document_to_erp.dashboard_theme import DASHBOARD_CSS, WORKBENCH_CSS
from document_to_erp.demo_report import batch_close_line
from document_to_erp.workbench import (
    filter_inbox,
    inbox_rows,
    invoice_meta,
    rows_to_csv,
    rows_to_json,
    run_golden_batch,
    workbench_summary,
)
from document_to_erp.vendor_aging import DESK_AS_OF
from document_to_erp.workbench_charts import render_chart_band, render_kpi_strip

ui.page_opts(title="Alpenwerk AP workbench", fillable=False)
ui.tags.link(rel="icon", href="favicon.svg", type="image/svg+xml")
ui.tags.style(DASHBOARD_CSS)
ui.tags.style(WORKBENCH_CSS)
ui.tags.style(
    ".shiny-page, .bslib-page-sidebar { background: var(--canvas); color: var(--text); }"
)

BATCH = run_golden_batch()
ROWS = inbox_rows(BATCH)
META = invoice_meta(BATCH)
SUMMARY = workbench_summary(BATCH)
VENDORS = ["all", *SUMMARY["vendors"]]
REASONS = ["all", *SUMMARY["reasons"]]

STATUS_CHOICES = {
    "all": "All rows",
    "posted": "Posted",
    "held": "Held",
    "exception": "Exception",
    "duplicate": "Duplicate",
}
VENDOR_CHOICES = {"all": "All vendors", **{name: name for name in VENDORS[1:]}}
REASON_CHOICES = {"all": "All reasons", **{name: name for name in REASONS[1:]}}


def _filter_dict() -> dict[str, str]:
    return {
        "status": str(input.status()),
        "vendor": str(input.vendor()),
        "reason": str(input.reason()),
        "query": str(input.query() or ""),
    }


def _export_suffix() -> str:
    parts = [
        f"status-{input.status()}",
        f"vendor-{input.vendor()}",
        f"reason-{input.reason()}",
    ]
    needle = str(input.query() or "").strip()
    if needle:
        slug = "-".join(needle.casefold().split())[:24]
        parts.append(f"q-{slug}")
    return "_".join(parts)


@reactive.calc
def filtered() -> list[dict[str, str]]:
    return filter_inbox(
        ROWS,
        status=input.status(),
        vendor=input.vendor(),
        reason=input.reason(),
        query=str(input.query() or ""),
    )


@reactive.effect
@reactive.event(input.reset)
def _reset_filters() -> None:
    ui.update_radio_buttons("status", selected="all")
    ui.update_select("vendor", selected="all")
    ui.update_select("reason", selected="all")
    ui.update_text("query", value="")


def _scope_chips() -> str:
    rows = filtered()
    chips = [f'<span class="ap-chip"><b>{len(rows)}</b> rows in view</span>']
    if input.status() != "all":
        chips.append(f'<span class="ap-chip">status <b>{input.status()}</b></span>')
    if input.vendor() != "all":
        chips.append(f'<span class="ap-chip">vendor <b>{input.vendor()}</b></span>')
    if input.reason() != "all":
        chips.append(f'<span class="ap-chip">reason <b>{input.reason()}</b></span>')
    needle = str(input.query() or "").strip()
    if needle:
        chips.append(f'<span class="ap-chip is-query">search <b>{needle}</b></span>')
    return "".join(chips)


with ui.div(class_="ap-shell"):
    with ui.div(class_="ap-rail"):
        ui.div(
            ui.div(
                ui.span("AP", class_="ap-mark"),
                ui.span("Alpenwerk AG"),
                class_="ap-rail-brand",
            ),
            ui.p("Accounts payable desk · Winterthur", class_="ap-rail-sub"),
            class_="ap-rail-head",
        )
        with ui.div(class_="ap-rail-fields"):
            with ui.div(class_="ap-search"):
                ui.input_text("query", "Search the ledger", placeholder="invoice, vendor, PO, or reason")
            ui.input_radio_buttons("status", "Status", STATUS_CHOICES, selected="all")
            ui.input_select("vendor", "Vendor", VENDOR_CHOICES)
            ui.input_select("reason", "Exception reason", REASON_CHOICES)
            with ui.div(class_="ap-reset"):
                ui.input_action_button("reset", "Reset filters")
        with ui.div(class_="ap-downloads"):
            ui.div(
                ui.tags.span("Export", class_="ap-rail-label"),
            )

            @render.download_button(
                filename=lambda: f"ap-inbox_{_export_suffix()}.csv",
                label="Filtered rows (CSV)",
            )
            def download_rows():
                yield rows_to_csv(filtered())

            @render.download_button(
                filename=lambda: f"ap-inbox_{_export_suffix()}.json",
                label="Filtered rows (JSON)",
            )
            def download_json():
                yield rows_to_json(filtered(), filters=_filter_dict())

        ui.div(
            ui.tags.strong("Mock ERP, no live posting."),
            ui.br(),
            "Three-way match stays local; every filter and download runs on the fixture batch.",
            class_="ap-rail-foot",
        )

    with ui.div(class_="ap-main"):
        with ui.div(class_="ap-masthead"):
            with ui.div():
                ui.div(f"Ledger close · fixture batch · {DESK_AS_OF.strftime('%d %b %Y')}", class_="kicker")
                ui.h1(
                    ui.HTML("Invoice <em>workbench</em>"),
                    class_="ap-title",
                )
                ui.p(
                    batch_close_line(BATCH) + ". Parked rows need Thomas or Lena before anything is filed.",
                    class_="ap-close-line",
                )
            with ui.div(class_="ap-stamp"):
                ui.tags.span("Live posting")
                ui.tags.strong("OFF · mock ERP")

        with ui.div(class_="ap-scope"):
            @render.ui
            def scope_chips():
                return ui.HTML(_scope_chips())

        @render.ui
        def kpi_strip():
            return ui.HTML(render_kpi_strip(filtered(), len(ROWS)))

        @render.ui
        def chart_band():
            return ui.HTML(render_chart_band(filtered(), META, len(ROWS)))

        with ui.div(class_="ap-section"):
            ui.h3("Inbox rows")
            ui.tags.span("Sort a column, or filter inline in the second header row")

        with ui.div(class_="ap-table-card"):
            @render.data_frame
            def inbox_table():
                rows = filtered()
                if not rows:
                    return render.DataGrid(
                        pd.DataFrame({"note": ["No inbox rows match these clerk filters."]})
                    )
                slim = [
                    {
                        "invoice": row["invoice"],
                        "vendor": row["vendor"],
                        "po": row["po"],
                        "total": row["total"],
                        "due_date": row["due_date"],
                        "terms": row["terms"],
                        "due_status": row["due_status"],
                        "remaining_qty": row["remaining_qty"],
                        "status": row["status"],
                        "reason": row["reason"] or "—",
                    }
                    for row in rows
                ]
                return render.DataGrid(pd.DataFrame(slim), filters=True, height="480px", width="100%")

        with ui.div(class_="ap-section"):
            ui.h3("Vendor scorecard")
            ui.tags.span("Clean-post rate, parked value, oldest age, terms, latency")
        with ui.div(class_="ap-table-card"):
            @render.data_frame
            def scorecard_table():
                rows = SUMMARY["vendor_scorecard"]
                if not rows:
                    return render.DataGrid(pd.DataFrame({"note": ["No vendors in this batch."]}))
                frame = pd.DataFrame(rows).rename(
                    columns={
                        "clean_post_pct": "clean_post_%",
                        "avg_latency_ms": "avg_latency_ms",
                    }
                )
                return render.DataGrid(frame, height="220px", width="100%")

        with ui.div(class_="ap-section"):
            ui.h3("Open PO quantity")
            ui.tags.span("Tightest remaining first")
        with ui.div(class_="ap-table-card"):
            @render.data_frame
            def po_table():
                po_rows = SUMMARY["po_rows"]
                if not po_rows:
                    return render.DataGrid(pd.DataFrame({"note": ["No purchase orders in this batch."]}))
                return render.DataGrid(pd.DataFrame(po_rows), height="220px", width="100%")

        ui.div(
            ui.tags.strong("Read the numbers like a ledger."),
            " KPI cards and every chart follow the rail filters. Inline grid filters narrow "
            "the table only; the CSV and JSON downloads export the rail-filtered rows with the "
            "filter values that produced them.",
            class_="ap-note-block",
        )
