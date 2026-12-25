"""Append-only JSONL audit for AP engagements and batch rows."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from document_to_erp.agent.loop import EngagementResult
from document_to_erp.bench.engine import NAMES
def _utc_now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def engagement_record(result: EngagementResult, *, invoice_source: str) -> dict[str, Any]:
    extracted = result.extracted
    latency_ms = round(sum(c.latency_ms for c in result.tool_calls), 3)
    record: dict[str, Any] = {
        "ts": _utc_now_iso(),
        "kind": "engagement",
        "source": invoice_source,
        "outcome": result.outcome,
        "latency_ms": latency_ms,
        "tool_calls": [
            {
                "name": call.name,
                "latency_ms": call.latency_ms,
                "ts": call.ts,
            }
            for call in result.tool_calls
        ],
    }
    if extracted is not None:
        record["invoice_number"] = extracted.invoice_number
        record["vendor_id"] = extracted.vendor_id
    if result.posting is not None:
        record["posting_id"] = result.posting.posting_id
        record["code"] = 0
    if result.exception is not None:
        record["exception_id"] = result.exception.exception_id
        record["reason"] = result.exception.reason
        record["code"] = result.exception.code
    return record


def write_engagement_audit(results: list[EngagementResult], paths: list[Path], dest: Path) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for path, result in zip(paths, results, strict=True):
        lines.append(json.dumps(engagement_record(result, invoice_source=str(path)), separators=(",", ":")))
    dest.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return len(lines)


def batch_row_record(
    row_index: int,
    outcome_code: int,
    *,
    vendor_code: int = 0,
    latency_us: int = 0,
    invoice_cents: int = 0,
) -> dict[str, Any]:
    reason = NAMES[outcome_code] if 0 <= outcome_code < len(NAMES) else "unknown"
    return {
        "ts": _utc_now_iso(),
        "kind": "batch_row",
        "row": row_index,
        "outcome": reason,
        "code": outcome_code,
        "vendor_code": vendor_code,
        "latency_us": latency_us,
        "invoice_cents": invoice_cents,
    }


def append_batch_audit_line(dest: Path, record: dict[str, Any]) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, separators=(",", ":")) + "\n")