from document_to_erp.bench.engine import batch_counts, classify_line, decide, totals_balance
from document_to_erp.bench.generate import write_dataset


def test_decide_matches_rattle_table() -> None:
    assert decide(0, 1, 1, 1, 1, 10, 10, 100, 100, 0) == 1
    assert decide(1, 0, 1, 1, 1, 10, 10, 100, 100, 0) == 2
    assert decide(1, 1, 1, 1, 1, 10, 10, 100, 100, 1) == 8
    assert decide(1, 1, 0, 1, 1, 10, 10, 100, 100, 0) == 3
    assert decide(1, 1, 1, 1, 0, 10, 10, 100, 100, 0) == 4
    assert decide(1, 1, 1, 0, 1, 10, 10, 100, 100, 0) == 5
    assert decide(1, 1, 1, 1, 1, 10, 15, 100, 100, 0) == 6
    assert decide(1, 1, 1, 1, 1, 10, 10, 100, 150, 0) == 7
    assert decide(1, 1, 1, 1, 1, 10, 10, 100, 100, 0) == 0


def test_generated_rows_classify(tmp_path) -> None:
    path = tmp_path / "rows.tsv"
    expected = write_dataset(path, 200, seed=1)
    got: dict[str, int] = {}
    names = (
        "posted",
        "unknown_vendor",
        "missing_po",
        "po_closed",
        "vendor_mismatch",
        "currency_mismatch",
        "qty_over_remaining",
        "total_mismatch",
        "duplicate_invoice",
        "duplicate_window",
        "amount_out_of_tolerance",
        "date_out_of_tolerance",
        "payment_hold",
        "posted_variance",
    )
    for line in path.read_text(encoding="utf-8").splitlines():
        code = classify_line(line)
        assert code is not None
        name = names[code]
        got[name] = got.get(name, 0) + 1
    assert got == expected


def test_booked_amount_breaks_reconciliation() -> None:
    row = "1\t1\t1\t1\t1\t10\t10\t100\t100\t0\t0\t0\t0\t0\t0\t0\t1\t1\t40\n"
    summary = batch_counts(row)
    assert summary["reconcile_extracted"] == 100
    assert summary["reconcile_posted"] == 40
    assert totals_balance(summary) is False
