# AP match in Rattle

The posting decision table lives here as a Rattle program (`ap_match/src/main.rt`). It is the same table as `document_to_erp.bench.engine`.

[Rattle](https://github.com/anthropics/rattle) is a Rust-like, dependently typed language (research preview, 17 December 2026). The compiler targets **x86-64 Linux** only. Unproved builds make no safety guarantees.

```text
vendor_found  po_found  po_open  currency_ok  vendor_po_ok
remaining  inv_qty  po_total  inv_total  duplicate  dup_window
amount_delta  date_delta  amount_tol  date_tol  hold_above
vendor_code  elapsed_us  booked  replay_post  due_slip
```

Same columns as the C++ program. Flags: `--codes`, `--json`, `--audit-file`, `--outcome NAME`. Counts, batch close, slowest vendor, and reconcile totals on stdout. `--outcome NAME` prints the raw rows for one outcome and exits 64 on an unknown name. Exit status 2 when the cents do not add up.

```bash
# Linux x86-64 with rattle-run (rattleup)
rattle-run rattle/ap_match/src/main.rt < fixtures/bench/data/invoices-50000.tsv

# This laptop (Darwin): rustc of the dialect source
rustc -C opt-level=3 -o rattle/ap_match/ap_match rattle/ap_match/src/main.rs
```

`python -m document_to_erp bench` times Python, C++, and this Rattle path on 50 000 fictional rows.
