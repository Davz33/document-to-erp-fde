# Runbook — demo and evals

Commands after `pip install -e ".[dev,app]"` from the repo root.

Default paths need **no API key**. Live posting stays off.

## One-time setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,app]"
```

Recreate the venv if `python -c "import document_to_erp"` fails after a layout change.

## Demo

Walkthrough for the fictional Alpenwerk loop: one posting, one exception, tool-call log on stdout.

```bash
python -m document_to_erp demo
# optional: python -m document_to_erp demo --html /tmp/alpenwerk-inbox.html
python -m document_to_erp app
```

Expect:

- a posted fixture (vendor + PO matched, remaining quantity respected)
- an exception fixture (reason code, not a silent skip)
- VAT `vat_invalid` and vendor `currency_mismatch` cases
- approval-queue length on stdout and `.demo-output/approval_queue.json`
- no outbound ERP HTTP
- no prompt for an LLM key

If the command errors on missing fixtures, check `fixtures/invoices/`.

## Evals

```bash
python -m document_to_erp evals
```

Compares the loop to `fixtures/evals/golden.json`. A failure should name the tool call and the field (vendor, PO, total, currency).

## Bench

```bash
python -m document_to_erp bench
```

Times the Python matcher, the C++ binary (`make -C cpp`), and a native build of the Rattle dialect source on 50 000 fictional rows. The report names the faster engine.

## Tests

```bash
pytest
```

Golden-path tests live under `tests/`. Keep them green before adding an LLM client.

## Optional LLM extract (later)

Only after the golden loop is green. Same tools, same goldens.

```bash
# example — flag names may match the implementation
export DOCUMENT_TO_ERP_USE_LLM=1   # still requires a key in the environment, not in git
python -m document_to_erp demo
python -m document_to_erp evals
pytest
```

If the key is missing, the process should fail closed with a clear error, not post guesses.

## Logs to look at after a run

| What | Where (once implemented) |
| --- | --- |
| Tool calls | stdout and/or a local log next to the mock store |
| Postings | mock posting log |
| Exceptions | mock exception log |

Do not paste real customer documents into these logs. Fixtures only.

## CI

GitHub Actions (when the workflow file exists) should run `pytest` on the default path without secrets.

## Honesty checks before you show the laptop

- [ ] You said the ERP is a mock.
- [ ] Live / human-approval flag is off.
- [ ] No `.env` in the demo folder listing.
- [ ] You did not name SAP, Dynamics, Oracle, or NetSuite as tenure.
