"""Batch matchers honour payment_terms_invalid outcome."""

from __future__ import annotations

from document_to_erp.bench.engine import PAYMENT_TERMS, classify_line


def test_due_slip_column_triggers_payment_terms() -> None:
    base = ["1", "1", "1", "1", "1", "10", "10", "100", "100", "0"]
    row = "\t".join(base + ["0"] * 10 + ["3"])
    code = classify_line(row)
    assert code == PAYMENT_TERMS