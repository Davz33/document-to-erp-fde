"""CLI: demo fixtures, or score golden evals. No API key required."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from document_to_erp.agent.loop import run_engagement
from document_to_erp.engagement_audit import write_engagement_audit
from document_to_erp.approval_queue import hold_queue_rows, write_approval_queue
from document_to_erp.demo_json import demo_reconcile_payload
from document_to_erp.demo_report import clerk_summary, reconciliation_line, write_inbox_html
from document_to_erp.exception_export import parked_rows, write_exceptions_csv
from document_to_erp.erp.store import MockErpStore
from document_to_erp.evals.harness import run_evals, seed_erp_dir
from document_to_erp.ingest.loader import load_invoice
from document_to_erp.paths import ERP_DIR, FIXTURES_DIR, GOLDEN_PATH, INVOICES_DIR, REPO_ROOT


def _golden_invoice_paths() -> list[Path]:
    raw = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        return sorted(INVOICES_DIR.glob("*.json"))
    paths = []
    for case in raw:
        if not isinstance(case, dict):
            continue
        rel = Path(str(case["invoice"]))
        path = rel if rel.is_absolute() else FIXTURES_DIR / rel
        if path.exists():
            paths.append(path)
    return paths


def cmd_demo(
    html_path: Path | None,
    reconcile: bool,
    audit_path: Path | None,
    export_exceptions: Path | None = None,
    *,
    json_out: bool,
) -> int:
    invoices = _golden_invoice_paths()
    if not invoices:
        print("no invoice fixtures found", file=sys.stderr)
        return 1
    with TemporaryDirectory() as tmp:
        erp = MockErpStore(seed_erp_dir(ERP_DIR, Path(tmp) / "erp"))
        results = [run_engagement(load_invoice(path), erp) for path in invoices]
        _line, balanced = reconciliation_line(results)
        if json_out:
            print(json.dumps(demo_reconcile_payload(results), indent=2))
        else:
            print(clerk_summary(results))
        if reconcile and not balanced:
            print("reconcile: out of balance", file=sys.stderr)
            return 1
        out = html_path or (REPO_ROOT / ".demo-output" / "inbox.html")
        write_inbox_html(results, out)
        queue_path = REPO_ROOT / ".demo-output" / "approval_queue.json"
        write_approval_queue(results, queue_path)
        audit_out = audit_path or (REPO_ROOT / ".demo-output" / "engagement_audit.jsonl")
        write_engagement_audit(results, invoices, audit_out)
        exceptions_out = export_exceptions or (
            REPO_ROOT / ".demo-output" / "exceptions.csv"
        )
        write_exceptions_csv(results, exceptions_out)
        if not json_out:
            print(f"inbox html: {out}")
            print(f"audit jsonl: {audit_out} ({len(results)} lines)")
            print(f"approval queue: {len(hold_queue_rows(results))} ({queue_path})")
            print(
                f"exceptions csv: {exceptions_out} ({len(parked_rows(results))} rows)"
            )
            print("postings:", json.dumps([p.to_dict() for p in erp.list_postings()], indent=2))
            print("exceptions:", json.dumps([e.to_dict() for e in erp.list_exceptions()], indent=2))
    return 0


def cmd_evals() -> int:
    with TemporaryDirectory() as tmp:
        summary = run_evals(
            GOLDEN_PATH,
            erp_source=ERP_DIR,
            work_dir=Path(tmp),
            invoices_dir=FIXTURES_DIR,
        )
    print(
        f"evals: cases={summary['cases']} passed={summary['passed']} "
        f"posted_ok={summary['posted_ok']} exception_ok={summary['exception_ok']} "
        f"field_accuracy={summary['field_accuracy']:.2f}"
    )
    for row in summary["details"]:
        mark = "ok" if row["passed"] else "FAIL"
        print(f"  {mark} {row['id']} tools={row['tools']} reason={row['reason']}")
        for fail in row.get("field_fails") or []:
            print(
                f"    field {fail['field']}: expected {fail['expected']!r} "
                f"got {fail['actual']!r} (tool {fail['tool']})"
            )
    if summary["passed"] != summary["cases"]:
        return 1
    return 0


def cmd_app(port: int) -> int:
    import subprocess

    app = REPO_ROOT / "app" / "app.py"
    return subprocess.call(
        [sys.executable, "-m", "shiny", "run", str(app), "--port", str(port)]
    )


def cmd_bench(n: int) -> int:
    from document_to_erp.bench.runner import run_bench, write_html

    report = run_bench(n=n)
    print(json.dumps(report, indent=2))
    html = write_html(report, REPO_ROOT / ".demo-output" / "bench.html")
    print(f"bench html: {html}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="document_to_erp")
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="run fixture invoices against the mock ERP")
    demo.add_argument(
        "--html",
        type=Path,
        default=None,
        help="write the AP inbox HTML (default: .demo-output/inbox.html)",
    )
    demo.add_argument(
        "--reconcile",
        action="store_true",
        help="exit 1 when extracted does not equal posted + held + exception",
    )
    demo.add_argument(
        "--audit",
        type=Path,
        default=None,
        help="write engagement audit JSONL (default: .demo-output/engagement_audit.jsonl)",
    )
    demo.add_argument(
        "--json",
        action="store_true",
        help="print structured reconcile JSON on stdout",
    )
    demo.add_argument(
        "--export-exceptions",
        type=Path,
        default=None,
        help="write parked rows CSV (default: .demo-output/exceptions.csv)",
    )
    sub.add_parser("evals", help="score golden cases")
    bench = sub.add_parser("bench", help="time Python, C++, and Rattle match on a large TSV")
    bench.add_argument("-n", type=int, default=50_000, help="row count")
    app = sub.add_parser("app", help="open the AP clerk workbench")
    app.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    if args.command == "demo":
        return cmd_demo(
            args.html,
            args.reconcile,
            args.audit,
            args.export_exceptions,
            json_out=args.json,
        )
    if args.command == "evals":
        return cmd_evals()
    if args.command == "bench":
        return cmd_bench(args.n)
    if args.command == "app":
        return cmd_app(args.port)
    parser.error(f"unknown command {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
