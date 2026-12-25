from __future__ import annotations

import json
from pathlib import Path

from document_to_erp.evals.harness import run_evals


def test_golden_evals_pass(golden_path, erp_fixtures, tmp_path, fixtures_dir) -> None:
    summary = run_evals(
        golden_path,
        erp_source=erp_fixtures,
        work_dir=tmp_path,
        invoices_dir=fixtures_dir,
    )
    assert summary["passed"] == summary["cases"]
    assert summary["cases"] >= 7


def test_failing_eval_names_the_tool(
    golden_path, erp_fixtures, tmp_path, fixtures_dir
) -> None:
    cases = json.loads(golden_path.read_text(encoding="utf-8"))
    broken = tmp_path / "broken-golden.json"
    cases[0]["expect"]["vendor_id"] = "V-NOPE"
    broken.write_text(json.dumps(cases), encoding="utf-8")
    summary = run_evals(
        broken,
        erp_source=erp_fixtures,
        work_dir=tmp_path / "work",
        invoices_dir=fixtures_dir,
    )
    assert summary["passed"] < summary["cases"]
    fails = summary["details"][0]["field_fails"]
    vendor_fail = next(row for row in fails if row["field"] == "vendor_id")
    assert vendor_fail["tool"] == "lookup_vendor"
