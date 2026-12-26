# AP match in C++

The posting decision table lives here as a C++ program (`src/ap_match.cpp`). It is the same table as `document_to_erp.bench.engine` and `rattle/ap_match/src/main.rt`.

```text
vendor_found  po_found  po_open  currency_ok  vendor_po_ok
remaining  inv_qty  po_total  inv_total  duplicate  dup_window
amount_delta  date_delta  amount_tol  date_tol  hold_above
vendor_code  elapsed_us  booked  replay_post  due_slip
```

`replay_post` marks idempotent replay in JSONL audit output. `due_slip > 0` yields `payment_terms_invalid`. The last columns can be omitted. Missing amount delta is `|po_total - inv_total|`. Missing hold uses the amount tolerance, so a small gap does not land on `payment_hold`.

Tab-separated integers on stdin. Counts on stdout, then posted / held / duplicate / exception, the slowest vendor code, and reconcile totals. Exit status 2 when extracted cents are not posted + held + exception.

```bash
make -C cpp
./cpp/ap_match < fixtures/bench/golden.tsv
./cpp/ap_match --codes
./cpp/ap_match --json < fixtures/bench/golden.tsv
./cpp/ap_match --audit-file /tmp/audit.jsonl < fixtures/bench/golden.tsv
./cpp/ap_match --outcome duplicate_window < fixtures/bench/golden.tsv
./cpp/ap_match < fixtures/bench/data/invoices-50000.tsv
```

`--outcome NAME` prints only the raw rows that land on that outcome, matching the Python and Rattle flags. Unknown names exit 64 with the list on stderr.

`python -m document_to_erp bench` times Python, this binary, and the Rattle path on 50 000 fictional rows.
