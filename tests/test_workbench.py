"""AP workbench rows without starting Shiny."""

from document_to_erp.workbench import filter_inbox, inbox_rows, rows_to_csv, workbench_summary


def test_inbox_rows_cover_golden_batch() -> None:
    rows = inbox_rows()
    assert len(rows) == 7
    assert {row["status"] for row in rows} >= {"posted", "held", "exception"}


def test_filter_held_and_csv() -> None:
    rows = inbox_rows()
    held = filter_inbox(rows, status="held")
    assert len(held) == 1
    assert held[0]["invoice"] == "INV-1007"
    text = rows_to_csv(held)
    assert "INV-1007" in text
    assert "payment_hold" in text


def test_summary_remaining_total() -> None:
    summary = workbench_summary()
    assert summary["remaining_qty_total"] == "4"
    assert summary["counts"]["approval_queue"] == 1
