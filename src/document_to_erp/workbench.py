"""Clerk workbench rows for the AP inbox. No Shiny import here."""

from __future__ import annotations

import csv
import io
from pathlib import Path
from tempfile import TemporaryDirectory

from document_to_erp.agent.loop import EngagementResult, run_engagement
from document_to_erp.demo_report import _row_status, outcome_counts
from document_to_erp.erp.store import MockErpStore
from document_to_erp.evals.harness import seed_erp_dir
from document_to_erp.ingest.loader import load_invoice
from document_to_erp.paths import ERP_DIR, FIXTURES_DIR, GOLDEN_PATH
from document_to_erp.po_remaining_rollup import (
    batch_remaining_qty_total,
    format_qty,
    po_remaining_rows,
)


def golden_invoice_paths() -> list[Path]:
    import json

    raw = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    paths: list[Path] = []
    for case in raw:
        rel = Path(str(case["invoice"]))
        path = rel if rel.is_absolute() else FIXTURES_DIR / rel
        if path.exists():
            paths.append(path)
    return paths


def run_golden_batch() -> list[EngagementResult]:
    invoices = golden_invoice_paths()
    with TemporaryDirectory() as tmp:
        erp = MockErpStore(seed_erp_dir(ERP_DIR, Path(tmp) / "erp"))
        return [run_engagement(load_invoice(path), erp) for path in invoices]


def inbox_rows(results: list[EngagementResult] | None = None) -> list[dict[str, str]]:
    batch = results if results is not None else run_golden_batch()
    rows: list[dict[str, str]] = []
    for result in batch:
        extracted = result.extracted
        css, _pill, outcome = _row_status(result)
        reason = result.exception.reason if result.exception is not None else ""
        rows.append(
            {
                "invoice": extracted.invoice_number if extracted else "?",
                "vendor": extracted.vendor_name if extracted else "?",
                "po": extracted.po_number or "—" if extracted else "—",
                "total": f"{extracted.total} {extracted.currency}" if extracted else "?",
                "remaining_qty": result.remaining_qty or "—",
                "status": css,
                "outcome": outcome,
                "reason": reason,
                "tools": " → ".join(call.name for call in result.tool_calls),
            }
        )
    return rows


def filter_inbox(
    rows: list[dict[str, str]],
    status: str = "all",
    vendor: str = "all",
    reason: str = "all",
) -> list[dict[str, str]]:
    out = rows
    if status and status != "all":
        out = [row for row in out if row["status"] == status]
    if vendor and vendor != "all":
        out = [row for row in out if row["vendor"] == vendor]
    if reason and reason != "all":
        out = [row for row in out if row["reason"] == reason]
    return out


def invoice_meta(results: list[EngagementResult]) -> dict[str, dict[str, object]]:
    """Per-invoice issue date and tool-call time for the workbench charts."""
    meta: dict[str, dict[str, object]] = {}
    for result in results:
        extracted = result.extracted
        if extracted is None:
            continue
        meta[extracted.invoice_number] = {
            "issue_date": extracted.issue_date,
            "latency_ms": round(sum(call.latency_ms for call in result.tool_calls), 3),
        }
    return meta


def workbench_summary(results: list[EngagementResult] | None = None) -> dict[str, object]:
    batch = results if results is not None else run_golden_batch()
    counts = outcome_counts(batch)
    return {
        "counts": counts,
        "remaining_qty_total": format_qty(batch_remaining_qty_total(batch)),
        "po_rows": [row.to_dict() for row in po_remaining_rows(batch)],
        "vendors": sorted({row["vendor"] for row in inbox_rows(batch)}),
        "reasons": sorted({row["reason"] for row in inbox_rows(batch) if row["reason"]}),
    }


def rows_to_csv(rows: list[dict[str, str]]) -> str:
    if not rows:
        return ""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()
