"""Structured exception codes stay aligned with batch matchers."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from document_to_erp.agent.loop import run_engagement
from document_to_erp.bench.engine import NAMES
from document_to_erp.erp.store import MockErpStore
from document_to_erp.evals.harness import seed_erp_dir
from document_to_erp.exception_codes import code_for_reason, code_table
from document_to_erp.ingest.loader import load_invoice
from document_to_erp.paths import ERP_DIR, INVOICES_DIR

REPO_ROOT = Path(__file__).resolve().parents[1]
CPP_BIN = REPO_ROOT / "cpp" / "ap_match"
RATTLE_BIN = REPO_ROOT / "rattle" / "ap_match" / "ap_match"


def test_known_exception_codes_on_fixtures(isolated_erp, isolated_invoices) -> None:
    erp = MockErpStore(isolated_erp)
    doc = load_invoice(isolated_invoices / "inv-1002.json")
    result = run_engagement(doc, erp)
    assert result.exception is not None
    assert result.exception.code == code_for_reason("amount_out_of_tolerance")
    assert result.exception.code == NAMES.index("amount_out_of_tolerance")


def test_code_table_covers_bench_names() -> None:
    table = code_table()
    for name in NAMES:
        assert table[name] == NAMES.index(name)


def _run_codes(binary: Path) -> dict[str, int]:
    proc = subprocess.run(
        [str(binary), "--codes"],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert isinstance(payload, dict)
    return {str(k): int(v) for k, v in payload.items()}


def test_cpp_codes_flag() -> None:
    make = shutil.which("make")
    if make is None or not (shutil.which("c++") or shutil.which("clang++")):
        pytest.skip("need make and C++ compiler")
    subprocess.run(["make", "-C", str(REPO_ROOT / "cpp")], check=True)
    got = _run_codes(CPP_BIN)
    for idx, name in enumerate(NAMES):
        assert got[name] == idx


def test_rattle_codes_flag(tmp_path: Path) -> None:
    rustc = shutil.which("rustc")
    if rustc is None:
        pytest.skip("rustc not installed")
    src = REPO_ROOT / "rattle" / "ap_match" / "src" / "main.rs"
    binary = tmp_path / "ap_match"
    built = subprocess.run(
        [rustc, "-C", "opt-level=1", "-o", str(binary), str(src)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert built.returncode == 0, built.stderr
    got = _run_codes(binary)
    for idx, name in enumerate(NAMES):
        assert got[name] == idx