"""Swiss ledger desk theme (CSS on disk)."""

from __future__ import annotations

from pathlib import Path

_DIR = Path(__file__).parent
DASHBOARD_CSS = (_DIR / "dashboard_theme.css").read_text(encoding="utf-8")
WORKBENCH_CSS = (_DIR / "workbench_theme.css").read_text(encoding="utf-8")
