from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd
from shiny import reactive, render
from shiny.express import input, ui

from document_to_erp.dashboard_theme import DASHBOARD_CSS
from document_to_erp.demo_report import batch_close_line
from document_to_erp.workbench import (
    filter_inbox,
    inbox_rows,
    invoice_meta,
    rows_to_csv,
    run_golden_batch,
    workbench_summary,
)
from document_to_erp.workbench_charts import render_chart_band, render_kpi_strip

ui.page_opts(title="Alpenwerk AP workbench", fillable=False)
ui.tags.style(DASHBOARD_CSS)
ui.tags.style(
    ".shiny-page, .bslib-page-sidebar { background: var(--canvas); color: var(--text); }"
    ".card { background: var(--card); border-color: var(--line); }"
)

BATCH = run_golden_batch()
ROWS = inbox_rows(BATCH)
META = invoice_meta(BATCH)
SUMMARY = workbench_summary(BATCH)
VENDORS = ["all", *SUMMARY["vendors"]]
REASONS = ["all", *SUMMARY["reasons"]]

with ui.layout_sidebar():
    with ui.sidebar(title="Clerk filters"):
        ui.input_select("status", "Status", ["all", "posted", "held", "exception", "duplicate"])
        ui.input_select("vendor", "Vendor", VENDORS)
        ui.input_select("reason", "Exception reason", REASONS)
        ui.markdown(
            "Three-way match stays local. Live posting stays off. "
            "Filter the inbox, then download the rows you are working."
        )

        @render.download_button(filename="ap-inbox.csv", label="Download filtered rows")
        def download_rows():
            yield rows_to_csv(filtered())

    @reactive.calc
    def filtered() -> list[dict[str, str]]:
        return filter_inbox(
            ROWS,
            status=input.status(),
            vendor=input.vendor(),
            reason=input.reason(),
        )

    ui.h2("Alpenwerk AG — AP workbench")
    ui.p(batch_close_line(BATCH) + ". Parked rows need Thomas or Lena before anything is filed.")

    @render.ui
    def kpi_strip():
        return ui.HTML(render_kpi_strip(filtered(), len(ROWS)))

    @render.ui
    def chart_band():
        return ui.HTML(render_chart_band(filtered(), META, len(ROWS)))

    ui.h3("Inbox rows")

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
                "remaining_qty": row["remaining_qty"],
                "status": row["status"],
                "reason": row["reason"] or "—",
            }
            for row in rows
        ]
        return render.DataGrid(pd.DataFrame(slim), filters=True, height="480px")

    ui.h3("Open PO quantity")

    @render.data_frame
    def po_table():
        po_rows = SUMMARY["po_rows"]
        if not po_rows:
            return render.DataGrid(pd.DataFrame({"note": ["No purchase orders in this batch."]}))
        return render.DataGrid(pd.DataFrame(po_rows), height="220px")
