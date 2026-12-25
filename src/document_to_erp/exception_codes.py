"""Stable numeric codes for exceptions and batch outcomes.

Bench matchers use 0–13 (see document_to_erp.bench.engine.NAMES).
Engagement-only reasons use 100+ so recruiters can sort logs without string drift.
"""

from __future__ import annotations

from document_to_erp.bench.engine import NAMES

# Engagement-only (not produced by batch classify_line)
ENGAGEMENT_ONLY: dict[str, int] = {
    "extract_incomplete": 101,
    "vat_invalid": 102,
    "unspecified": 199,
}

_REASON_ALIASES = {
    "due_date_invalid": "payment_terms_invalid",
}

# Alias match reasons that share a batch code
_REASON_INDEX = {name: index for index, name in enumerate(NAMES)}


def code_for_reason(reason: str) -> int:
    """Map a parking reason to an integer code."""
    reason = _REASON_ALIASES.get(reason, reason)
    if reason in ENGAGEMENT_ONLY:
        return ENGAGEMENT_ONLY[reason]
    if reason in _REASON_INDEX:
        return _REASON_INDEX[reason]
    if reason == "blocked":
        return _REASON_INDEX["total_mismatch"]
    return ENGAGEMENT_ONLY["unspecified"]


def code_table() -> dict[str, int]:
    """Full reason→code map for CLI --codes export."""
    table = dict(_REASON_INDEX)
    table.update(ENGAGEMENT_ONLY)
    return table


def names_json_pairs() -> list[tuple[str, int]]:
    """Ordered pairs for C++/Rattle --codes output."""
    return [(name, idx) for idx, name in enumerate(NAMES)]