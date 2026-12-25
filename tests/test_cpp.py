"""Compile the C++ matcher and check it against golden fixtures."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from document_to_erp.bench.engine import NAMES, batch_counts
from document_to_erp.bench.generate import write_dataset

REPO_ROOT = Path(__file__).resolve().parents[1]
CPP_DIR = REPO_ROOT / "cpp"
CPP_BIN = CPP_DIR / "ap_match"
GOLDEN_TSV = REPO_ROOT / "fixtures" / "bench" / "golden.tsv"
GOLDEN_JSON = REPO_ROOT / "fixtures" / "bench" / "golden.json"


def _parse_counts(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for line in text.splitlines():
        if "\t" not in line:
            continue
        name, value = line.split("\t", 1)
        out[name] = int(value)
    return out


def _compile_cpp() -> Path:
    make = shutil.which("make")
    cxx = shutil.which("c++") or shutil.which("clang++") or shutil.which("g++")
    if make is None or cxx is None:
        pytest.skip("need make and a C++ compiler")
    built = subprocess.run(
        ["make", "-C", str(CPP_DIR)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert built.returncode == 0, built.stderr or built.stdout
    assert CPP_BIN.is_file()
    return CPP_BIN


def _run_cpp(binary: Path, payload: bytes) -> dict[str, int]:
    proc = subprocess.run(
        [str(binary)],
        input=payload,
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")
    return _parse_counts(proc.stdout.decode("utf-8"))


def test_cpp_matches_golden_fixture() -> None:
    binary = _compile_cpp()
    expected = json.loads(GOLDEN_JSON.read_text(encoding="utf-8"))
    got = _run_cpp(binary, GOLDEN_TSV.read_bytes())
    assert got == expected

    py = batch_counts(GOLDEN_TSV.read_text(encoding="utf-8"))
    assert got == py


def test_cpp_writes_audit_jsonl(tmp_path: Path) -> None:
    binary = _compile_cpp()
    audit = tmp_path / "audit.jsonl"
    proc = subprocess.run(
        [str(binary), "--audit-file", str(audit)],
        input=GOLDEN_TSV.read_bytes(),
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0
    lines = audit.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == json.loads(GOLDEN_JSON.read_text())["rows"]
    row = json.loads(lines[0])
    assert row["kind"] == "batch_row"
    assert "code" in row


def test_cpp_matches_generated_rows(tmp_path: Path) -> None:
    binary = _compile_cpp()
    path = tmp_path / "rows.tsv"
    expected = write_dataset(path, 200, seed=1)
    got = _run_cpp(binary, path.read_bytes())
    assert got["rows"] == 200
    for name, count in expected.items():
        assert got[name] == count
    for name in NAMES:
        assert name in got
