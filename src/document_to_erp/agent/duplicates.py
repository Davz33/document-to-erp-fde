"""Nearby invoice numbers for one vendor, inside a day span."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True)
class DuplicateWindow:
    number_span: int = 20
    day_span: int = 30


def load_duplicate_window(data_dir: Path) -> DuplicateWindow:
    path = data_dir / "duplicate_window.json"
    if not path.is_file():
        return DuplicateWindow()
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return DuplicateWindow()
    return DuplicateWindow(
        number_span=int(raw.get("number_span") or 20),
        day_span=int(raw.get("day_span") or 30),
    )


def invoice_serial(invoice_number: str) -> int | None:
    digits = "".join(ch if ch.isdigit() else " " for ch in invoice_number).split()
    if not digits:
        return None
    return int(digits[-1])


def _parse_day(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def within_window(
    left_number: str,
    right_number: str,
    left_date: str | None,
    right_date: str | None,
    policy: DuplicateWindow,
) -> bool:
    """True when two different numbers sit inside the configured span."""
    if left_number == right_number:
        return False
    left_serial = invoice_serial(left_number)
    right_serial = invoice_serial(right_number)
    if left_serial is None or right_serial is None:
        return False
    if abs(left_serial - right_serial) > policy.number_span:
        return False
    left_day = _parse_day(left_date)
    right_day = _parse_day(right_date)
    if left_day is None or right_day is None:
        return False
    return abs((left_day - right_day).days) <= policy.day_span
