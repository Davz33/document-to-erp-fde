"""JSON demo reconcile output."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from document_to_erp.demo_json import demo_reconcile_payload
from document_to_erp.paths import REPO_ROOT


def test_demo_json_cli_shape() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "document_to_erp", "demo", "--json"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert "balanced" in payload
    assert "reconcile" in payload
    assert "cases" in payload
    assert isinstance(payload["cases"], list)
    assert payload["cases"]