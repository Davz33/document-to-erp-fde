"""Score golden cases against run_engagement."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from document_to_erp.agent.loop import run_engagement
from document_to_erp.erp.store import MockErpStore
from document_to_erp.ingest.loader import load_invoice
from document_to_erp.models import as_money, same_money

FIELD_NAMES = ("invoice_number", "po_number", "vendor_id", "currency", "total")
FIELD_TOOL = {
    "invoice_number": "extract_fields",
    "po_number": "lookup_po",
    "vendor_id": "lookup_vendor",
    "currency": "extract_fields",
    "total": "extract_fields",
}


def _copy_file(src: Path, dest: Path) -> None:
    dest.write_bytes(src.read_bytes())


def seed_erp_dir(source: Path, dest: Path) -> Path:
    """Copy mock ERP JSON into `dest` so evals do not rewrite fixtures."""
    dest.mkdir(parents=True, exist_ok=True)
    for src in sorted(source.glob("*.json")):
        if src.name == "exceptions.json":
            continue
        _copy_file(src, dest / src.name)
    postings = dest / "postings.json"
    if not postings.exists():
        postings.write_text("[]\n", encoding="utf-8")
    exceptions = dest / "exceptions.json"
    if not exceptions.exists():
        exceptions.write_text("[]\n", encoding="utf-8")
    return dest


def _load_golden(path: Path) -> list[dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"{path} must contain a JSON list")
    return [row for row in raw if isinstance(row, dict)]


def _field_fails(
    extracted: dict[str, Any],
    expect: dict[str, Any],
    last_tool: str | None,
) -> list[dict[str, str]]:
    fails: list[dict[str, str]] = []
    for name in FIELD_NAMES:
        if name not in expect:
            continue
        wanted = expect[name]
        got = extracted.get(name)
        ok = False
        if name == "total":
            ok = got is not None and same_money(as_money(got), as_money(wanted))
        elif wanted is None:
            ok = got in (None, "")
        else:
            ok = str(got or "") == str(wanted)
        if not ok:
            fails.append(
                {
                    "field": name,
                    "expected": str(wanted),
                    "actual": str(got),
                    "tool": FIELD_TOOL.get(name) or last_tool or "unknown_tool",
                }
            )
    return fails


def run_evals(
    golden_path: Path,
    *,
    erp_source: Path,
    work_dir: Path,
    invoices_dir: Path | None = None,
) -> dict[str, Any]:
    """Run each golden case. Returns a dict summary."""
    fixtures_root = golden_path.parent.parent
    invoice_root = invoices_dir or fixtures_root
    cases = _load_golden(golden_path)
    details: list[dict[str, Any]] = []
    posted_ok = 0
    exception_ok = 0
    passed = 0
    field_hits = 0
    field_total = 0

    for index, case in enumerate(cases):
        erp_dir = seed_erp_dir(erp_source, work_dir / f"erp-{index}")
        erp = MockErpStore(erp_dir)
        invoice_rel = Path(str(case["invoice"]))
        invoice_path = invoice_rel if invoice_rel.is_absolute() else invoice_root / invoice_rel
        doc = load_invoice(invoice_path)
        result = run_engagement(doc, erp)
        expect = case.get("expect") or {}
        want_posted = bool(expect.get("posted"))
        want_exception = bool(expect.get("exception"))
        got_posted = result.posting is not None
        got_exception = result.exception is not None
        case_posted_ok = got_posted == want_posted
        case_exception_ok = got_exception == want_exception
        extracted = result.extracted.to_dict() if result.extracted else {}
        last_tool = result.tool_calls[-1].name if result.tool_calls else None
        field_fails = _field_fails(extracted, expect, last_tool)
        n_fields = sum(1 for name in FIELD_NAMES if name in expect)
        hits = n_fields - len(field_fails)
        field_hits += hits
        field_total += n_fields
        want_reason = expect.get("reason")
        got_reason = result.exception.reason if result.exception else None
        reason_ok = True
        if "reason" in expect:
            reason_ok = got_reason == want_reason
            if not reason_ok:
                field_fails.append(
                    {
                        "field": "reason",
                        "expected": str(want_reason),
                        "actual": str(got_reason),
                        "tool": "open_exception" if got_exception else (last_tool or "match_lines"),
                    }
                )
        if not case_posted_ok:
            field_fails.append(
                {
                    "field": "posted",
                    "expected": str(want_posted),
                    "actual": str(got_posted),
                    "tool": last_tool or "post_to_erp",
                }
            )
        case_passed = case_posted_ok and case_exception_ok and reason_ok and hits == n_fields
        if case_posted_ok:
            posted_ok += 1
        if case_exception_ok:
            exception_ok += 1
        if case_passed:
            passed += 1
        details.append(
            {
                "id": case.get("id") or invoice_path.name,
                "passed": case_passed,
                "posted_ok": case_posted_ok,
                "exception_ok": case_exception_ok,
                "field_hits": hits,
                "field_total": n_fields,
                "field_fails": field_fails,
                "tools": [call.name for call in result.tool_calls],
                "reason": got_reason,
            }
        )

    n = len(cases)
    return {
        "cases": n,
        "passed": passed,
        "posted_ok": posted_ok,
        "exception_ok": exception_ok,
        "field_accuracy": (field_hits / field_total) if field_total else 0.0,
        "details": details,
    }
