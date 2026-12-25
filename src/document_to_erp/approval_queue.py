"""Hold rows waiting for a human. Live posting stays off."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from document_to_erp.agent.loop import EngagementResult
from document_to_erp.models import as_money

QUEUE_STATUS = "waiting_human"


def amount_gap(result: EngagementResult) -> str:
    case = result.exception
    if case is None:
        return "0.00"
    if case.expected_total is not None and case.actual_total is not None:
        gap = abs(as_money(case.actual_total) - as_money(case.expected_total))
        return str(gap.quantize(Decimal("0.01")))
    if result.extracted is not None:
        return str(as_money(result.extracted.total).quantize(Decimal("0.01")))
    return "0.00"


def hold_queue_rows(results: list[EngagementResult]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for result in results:
        if result.exception is None or result.exception.reason != "payment_hold":
            continue
        invoice_id = (
            result.extracted.invoice_number
            if result.extracted is not None
            else result.exception.invoice_number
        )
        rows.append(
            {
                "invoice_id": invoice_id,
                "amount_gap": amount_gap(result),
                "status": QUEUE_STATUS,
            }
        )
    return rows


def write_approval_queue(results: list[EngagementResult], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = hold_queue_rows(results)
    path.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    return path
