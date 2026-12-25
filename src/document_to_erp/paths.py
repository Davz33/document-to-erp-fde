"""Repo-root paths. Fixtures live next to the package, not in site-packages."""

from pathlib import Path


def _repo_root() -> Path:
    here = Path(__file__).resolve().parent
    for candidate in (here, *here.parents):
        if (candidate / "fixtures" / "evals" / "golden.json").is_file():
            return candidate
    raise FileNotFoundError(
        "could not find fixtures/evals/golden.json above " + str(here)
    )


PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = _repo_root()
FIXTURES_DIR = REPO_ROOT / "fixtures"
INVOICES_DIR = FIXTURES_DIR / "invoices"
ERP_DIR = FIXTURES_DIR / "erp"
GOLDEN_PATH = FIXTURES_DIR / "evals" / "golden.json"
