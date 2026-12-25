"""Idempotent ERP posting does not double-book or consume PO qty twice."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from document_to_erp.agent.loop import run_engagement
from document_to_erp.erp.store import MockErpStore
from document_to_erp.evals.harness import seed_erp_dir
from document_to_erp.ingest.loader import load_invoice
from document_to_erp.paths import ERP_DIR, INVOICES_DIR

REPO_ROOT = Path(__file__).resolve().parents[1]
CPP_BIN = REPO_ROOT / "cpp" / "ap_match"


def test_post_invoice_is_idempotent(tmp_path: Path) -> None:
    erp = MockErpStore(seed_erp_dir(ERP_DIR, tmp_path / "erp"))
    doc = load_invoice(INVOICES_DIR / "inv-1001.json")
    first = run_engagement(doc, erp)
    assert first.posting is not None
    before_qty = erp.get_po("PO-4401").remaining_quantity()
    extracted = first.extracted
    assert extracted is not None
    again = erp.post_invoice(extracted)
    assert again.idempotent is True
    assert again.posting_id == first.posting.posting_id
    assert len(erp.list_postings()) == 1
    assert erp.get_po("PO-4401").remaining_quantity() == before_qty


def test_cpp_audit_marks_idempotent_replay(tmp_path: Path) -> None:
    make = shutil.which("make")
    if make is None or not (shutil.which("c++") or shutil.which("clang++")):
        pytest.skip("need make and C++ compiler")
    subprocess.run(["make", "-C", str(REPO_ROOT / "cpp")], check=True)
    line = "1\t1\t1\t1\t1\t10\t10\t10000\t10000\t0\t0\t0\t0\t0\t0\t0\t0\t0\t10000\t1\n"
    audit = tmp_path / "audit.jsonl"
    proc = subprocess.run(
        [str(CPP_BIN), "--audit-file", str(audit)],
        input=line.encode(),
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0
    record = json.loads(audit.read_text(encoding="utf-8").strip())
    assert record.get("idempotent") is True