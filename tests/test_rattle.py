"""Compile the Rattle dialect with rustc and check the golden TSV."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from document_to_erp.bench.engine import batch_counts

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "rattle" / "ap_match" / "src" / "main.rs"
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


def test_rattle_dialect_matches_golden(tmp_path: Path) -> None:
    rustc = shutil.which("rustc")
    if rustc is None:
        pytest.skip("rustc not installed")
    binary = tmp_path / "ap_match"
    built = subprocess.run(
        [rustc, "-C", "opt-level=1", "-o", str(binary), str(SRC)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert built.returncode == 0, built.stderr
    proc = subprocess.run(
        [str(binary)],
        input=GOLDEN_TSV.read_bytes(),
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")
    got = _parse_counts(proc.stdout.decode("utf-8"))
    expected = json.loads(GOLDEN_JSON.read_text(encoding="utf-8"))
    assert got == expected
    py = batch_counts(GOLDEN_TSV.read_text(encoding="utf-8"))
    assert got == py
