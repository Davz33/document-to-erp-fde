"""Paths into the repo fixtures/ tree."""

from __future__ import annotations

from pathlib import Path

import pytest

from document_to_erp.evals.harness import seed_erp_dir

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = REPO_ROOT / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES_DIR


@pytest.fixture
def invoice_fixtures() -> Path:
    return FIXTURES_DIR / "invoices"


@pytest.fixture
def erp_fixtures() -> Path:
    return FIXTURES_DIR / "erp"


@pytest.fixture
def golden_path() -> Path:
    return FIXTURES_DIR / "evals" / "golden.json"


def copy_tree(src: Path, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    for path in src.iterdir():
        if path.is_file():
            (dest / path.name).write_bytes(path.read_bytes())
    return dest


@pytest.fixture
def isolated_erp(tmp_path: Path, erp_fixtures: Path) -> Path:
    return seed_erp_dir(erp_fixtures, tmp_path / "erp")


@pytest.fixture
def isolated_invoices(tmp_path: Path, invoice_fixtures: Path) -> Path:
    return copy_tree(invoice_fixtures, tmp_path / "invoices")
