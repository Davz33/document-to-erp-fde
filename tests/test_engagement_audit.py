"""JSONL audit trail for demo engagements."""

from __future__ import annotations

import json
from pathlib import Path

from document_to_erp.__main__ import cmd_demo
from document_to_erp.agent.loop import run_engagement
from document_to_erp.engagement_audit import write_engagement_audit
from document_to_erp.erp.store import MockErpStore
from document_to_erp.evals.harness import seed_erp_dir
from document_to_erp.ingest.loader import load_invoice
from document_to_erp.paths import ERP_DIR, INVOICES_DIR


def test_write_engagement_audit_jsonl(tmp_path: Path) -> None:
    erp_dir = seed_erp_dir(ERP_DIR, tmp_path / "erp")
    erp = MockErpStore(erp_dir)
    paths = [INVOICES_DIR / "inv-1001.json", INVOICES_DIR / "inv-1002.json"]
    results = [run_engagement(load_invoice(path), erp) for path in paths]
    dest = tmp_path / "audit.jsonl"
    write_engagement_audit(results, paths, dest)
    lines = dest.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first["kind"] == "engagement"
    assert first["outcome"] == "posted"
    assert first["code"] == 0
    second = json.loads(lines[1])
    assert second["outcome"] == "exception"
    assert "code" in second


def test_demo_writes_default_audit(tmp_path: Path, monkeypatch) -> None:
    from document_to_erp import __main__ as cli

    monkeypatch.setattr(cli, "REPO_ROOT", tmp_path)
    (tmp_path / ".demo-output").mkdir(parents=True, exist_ok=True)
    code = cmd_demo(None, False, tmp_path / "audit.jsonl", json_out=False)
    assert code == 0
    audit = tmp_path / "audit.jsonl"
    assert audit.is_file()
    assert len(audit.read_text(encoding="utf-8").strip().splitlines()) >= 1