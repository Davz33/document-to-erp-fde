"""Payment terms and due-date checks against vendor net days."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path


@dataclass(frozen=True)
class PaymentTerms:
    default_net_days: int = 30


def load_payment_terms(data_dir: Path) -> PaymentTerms:
    path = data_dir / "payment_terms.json"
    if not path.is_file():
        return PaymentTerms()
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return PaymentTerms()
    return PaymentTerms(default_net_days=int(raw.get("default_net_days") or 30))


def _parse_day(value: str | None) -> date | None:
    if not value:
        return None
    text = value.strip()
    if len(text) < 10:
        return None
    try:
        year, month, day = (int(part) for part in text[:10].split("-"))
        return date(year, month, day)
    except ValueError:
        return None


def effective_due_date(
    issue_date: str | None,
    due_date: str | None,
    *,
    net_days: int = 30,
) -> str | None:
    """Invoice due date, or issue date plus net days when the PDF left it blank."""
    explicit = _parse_day(due_date)
    if explicit is not None:
        return explicit.isoformat()
    issued = _parse_day(issue_date)
    if issued is None:
        return None
    return (issued + timedelta(days=net_days)).isoformat()


def days_until_due(
    due_date: str | None,
    *,
    as_of: date,
) -> int | None:
    due = _parse_day(due_date)
    if due is None:
        return None
    return (due - as_of).days


def due_label(days: int | None) -> str:
    """Short clerk label: overdue, due today, or days left."""
    if days is None:
        return "no date"
    if days < 0:
        return f"overdue {abs(days)}d"
    if days == 0:
        return "due today"
    return f"due in {days}d"


def check_due_date(
    issue_date: str | None,
    due_date: str | None,
    *,
    net_days: int,
) -> tuple[bool, str | None]:
    """Return (ok, detail). Missing due_date is accepted for OCR gaps."""
    issued = _parse_day(issue_date)
    due = _parse_day(due_date)
    if due is None:
        return True, None
    if issued is None:
        return False, "due_date without issue_date"
    latest = issued + timedelta(days=net_days)
    if due < issued:
        return False, f"due_date {due.isoformat()} before issue_date {issued.isoformat()}"
    if due > latest:
        return False, f"due_date {due.isoformat()} beyond net {net_days} days ({latest.isoformat()})"
    return True, None