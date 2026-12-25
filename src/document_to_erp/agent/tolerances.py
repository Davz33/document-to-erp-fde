"""Amount and date bands for a three-way match."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from document_to_erp.models import CENTS, as_money


@dataclass(frozen=True)
class PaymentHold:
    hold_above_cents: int = 0


def load_payment_hold(data_dir: Path) -> PaymentHold:
    path = data_dir / "payment_hold.json"
    if not path.is_file():
        return PaymentHold()
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return PaymentHold()
    return PaymentHold(hold_above_cents=int(raw.get("hold_above_cents") or 0))


@dataclass(frozen=True)
class MatchTolerances:
    amount_cents: int = 0
    date_days: int = 0

    def to_dict(self) -> dict[str, int]:
        return {"amount_cents": self.amount_cents, "date_days": self.date_days}


def load_match_tolerances(data_dir: Path) -> MatchTolerances:
    path = data_dir / "match_tolerances.json"
    if not path.is_file():
        return MatchTolerances()
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return MatchTolerances()
    return MatchTolerances(
        amount_cents=int(raw.get("amount_cents") or 0),
        date_days=int(raw.get("date_days") or 0),
    )


def money_cents(value: Decimal) -> int:
    return int((as_money(value).quantize(CENTS) * 100).to_integral_value())


def cents_delta(left: Decimal, right: Decimal) -> int:
    return abs(money_cents(left) - money_cents(right))


def day_delta(left: str | None, right: str | None) -> int | None:
    if not left or not right:
        return None
    try:
        a = date.fromisoformat(left[:10])
        b = date.fromisoformat(right[:10])
    except ValueError:
        return None
    return abs((a - b).days)
