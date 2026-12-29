# Document-to-ERP kit

Invoice document → extract fields → match vendor and PO in a **mock ERP** → post or park an exception. Deterministic by default. No API key. No live finance system.

Fictional buyer: Alpenwerk AG, Winterthur. The eleven golden invoices stay invented so the exception paths stay fixed. The speed bench reads a public USAspending-derived TSV when that file is present. See `fixtures/SOURCES.md`.

![AP inbox with due date and payment terms, vendor scorecard, duplicate pairs, parked aging, PO remaining quantity, and approval queue aging](docs/screenshots/inbox.png)

![Live Shiny AP workbench with a dark clerk filter rail, scope chips, KPI share bars, reactive charts, and ledger-style data grids](docs/screenshots/workbench.png)

![Mobile AP workbench at 390 px with the search box, status chips, JSON download button, KPI strip, and charts](docs/screenshots/workbench-mobile.png)

Live demo: <https://document-to-erp-fde-workbench.workbench-demos.workers.dev> — Cloudflare-hosted Shiny AP workbench (Cloudflare Containers; wakes on the first request after idle).

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,app]"
python -m document_to_erp demo
python -m document_to_erp demo --export-exceptions .demo-output/exceptions.csv
python -m document_to_erp evals
python -m document_to_erp bench
python -m document_to_erp app
pytest
```

`demo` writes `.demo-output/inbox.html`. Live posting stays off. `app` opens the clerk workbench: filter by status, vendor, and reason, search across invoice number, vendor, PO, and reason, then download the filtered rows as CSV or JSON (the JSON keeps the filter values that produced it). R users can run `Rscript r/analyze.R` after the CSV export, or `shiny::runApp("r")`.

## Workflow

```mermaid
flowchart LR
  A[Invoice fixture] --> B[extract_fields]
  B --> C[lookup_vendor]
  C -->|unknown| X[open_exception]
  C --> V[check_vat]
  V -->|vat_invalid| X
  V --> K[vendor currency]
  K -->|currency_mismatch| X
  K --> D[lookup_po]
  D -->|missing| X
  D --> E[find_duplicate]
  E -->|already posted| X
  E --> W[nearby invoice window]
  W -->|duplicate_window| X
  W --> F[match_lines]
  F -->|outside amount or date band| X
  F -->|inside band, over hold| H[payment hold]
  H --> Q[approval_queue.json waiting_human]
  F -->|inside band, under hold| G[post with variance warning]
  F --> G2[post_to_erp mock JSON]
```

```mermaid
flowchart TB
  subgraph clerk [AP clerk]
    I[Inbox]
  end
  subgraph loop [Agent tools]
    T[Named tools + audit log]
  end
  subgraph erp [Mock ERP]
    V[Vendors]
    P[Purchase orders]
    Q[Postings / exceptions]
  end
  I --> T
  T --> V
  T --> P
  T --> Q
```

Remaining PO quantity is on every demo row (asked for in the kickoff).

A second invoice from the same vendor is `duplicate_window` when the number is within `fixtures/erp/duplicate_window.json`, the date is inside that span, and the amount matches a posting. Three-way match (invoice, PO, receipt) uses `fixtures/erp/match_tolerances.json`. The exception text shows the amount band and the date band. A gap above `fixtures/erp/payment_hold.json` stays held; a smaller gap posts with `variance_within_hold`. Held rows also land in `.demo-output/approval_queue.json` with invoice id, amount gap, and status `waiting_human`.

Vendor VAT ids are fictional Swiss-style values (`CHE-123.456.789`). A missing or bad VAT opens `vat_invalid`. Invoice currency must match the vendor currency; otherwise the case is `currency_mismatch`.

`python -m document_to_erp demo` prints a batch close (posted, held, exception, duplicate, slowest vendor), the approval-queue length, and a reconcile line: extracted, posted, held, exception. `--json` prints the same reconcile as structured JSON (per-case latency and exception codes). `--audit` writes `.demo-output/engagement_audit.jsonl`. `--reconcile` exits 1 when those amounts do not add up. Demo also writes `.demo-output/exceptions.csv` with the parked rows (held, exception, duplicate), now including issue date, effective due date, and net terms. `--export-exceptions PATH` chooses another file. The inbox desk has All / Posted / Held / Exception / Duplicate chips that hide the other rows. The clerk summary and the inbox also print an exception-reason rollup (reason, code, count). `--json` includes the same rollup under `reason_rollup`. The same three surfaces also list a vendor rollup: invoice count, posted, parked, and tool-call latency, slowest vendor first (`vendor_rollup` in the JSON). Parked invoices are also aged from issue date to 24 Dec 2026, with buckets `0-7d`, `8-14d`, `15-30d`, and `31+d` (`vendor_aging` and `aging_buckets` in the JSON). The same surfaces also roll remaining PO quantity by PO number: tightest remaining first, plus a batch total (`po_remaining_rollup` and `po_remaining_qty_total` in the JSON). Payment holds are aged separately (`approval_queue_aging` and `approval_queue_aging_buckets`).

Inbox rows now carry an effective due date (the printed due date, or issue date plus net days), the net terms label, and a due status (`due in 16d`, `overdue 5d`, `due today`); currency stays on the total column. A vendor scorecard shows clean-post rate, parked value, oldest parked age, terms, and average tool latency per vendor on the inbox, in the CLI summary, in the workbench (`vendor_scorecard` in the JSON). Duplicate exceptions name the posting they collided with, and a Duplicate pairs table pairs each parked duplicate with the matched posting id, invoice number, days apart, and number delta (`duplicate_pairs` in the JSON; the workbench summary carries it too).

The match CLIs do the same on a TSV (`--json` on the Python bench CLI; `--json` / `--audit-file` on C++ and Rattle), exit 2 when a booked amount breaks the sum, and accept `--outcome NAME` to print the raw rows that land on one outcome (for example `duplicate_window` or `payment_hold`) so a reviewer can pull a sample from any of the three engines.

## Reports

The inbox page is the clerk close for one fixture batch. It opens with what posted, what a human still has to work, and the next name on the queue. The KPI strip and the invoice table sit above the rollups so a reviewer can scan the desk without hunting.

The workbench is the live filter desk. Its KPI strip and charts follow the status, vendor, and reason filters. The static inbox is the page `demo --reconcile` writes.

The workbench presentation was reworked in a ledger-sheet direction to set it apart from the other demos: a dark accounting rail (search, status chips, vendor and reason selects, reset, CSV/JSON exports) sits beside parchment paper with claret ink rules. Type is Archivo for titles, Instrument Sans for prose and UI, and DM Mono for labels, codes, and figures; all three fonts are served locally under `app/www/fonts` and fall back to Google Fonts for the static HTML pages. KPI cards carry a one-line sub-label and a share bar that tracks the share of visible rows, scope chips name the active filters, the reactive chart band follows the same theme, and the inbox, scorecard, and open-PO tables sit in ledger cards with styled inline filter inputs, tabular figures, and zebra rows. At narrow widths the rail stacks above the header, download buttons keep a 40 px tap target, and the KPI grid folds to two columns.

![Match bench](docs/screenshots/bench.png)

## Three match engines

The decision table is implemented three times and scored on the same TSV:

| Engine | Where |
| --- | --- |
| Python | `src/document_to_erp/bench/engine.py` |
| C++ | `cpp/src/ap_match.cpp` |
| Rattle (Rust dialect) | `rattle/ap_match/src/main.rt` |

```bash
make -C cpp
./cpp/ap_match < fixtures/bench/golden.tsv
./cpp/ap_match --outcome payment_hold < fixtures/bench/golden.tsv
python -m document_to_erp.bench.cli --outcome duplicate_window < fixtures/bench/golden.tsv
python -m document_to_erp bench
```

`python -m document_to_erp bench` times Python, C++, and Rattle on the same input and reports which run was faster.

Rattle’s compiler is x86-64 Linux ([anthropics/rattle](https://github.com/anthropics/rattle), research preview, 17 Dec 2026). Darwin has no `perf`; this machine used wall-clock of `python -m document_to_erp bench` on 20 000 public rows (same TSV, same counts).

Build the public TSV first:

```bash
python3 scripts/fetch_public_data.py --n 20000 --max-pages 25
python -m document_to_erp bench -n 20000
```

| Engine | What it is | Notes (this laptop, 24 Dec 2026, 20 000 public rows, mean of 3) |
| --- | --- | --- |
| Python stdin CLI | `document_to_erp.bench.cli` | 73.3 ms wall |
| C++ `-O3` | host `cpp/ap_match` | 61.7 ms wall; faster on this run |
| rustc -O of the dialect source | host `ap_match` binary | 108.7 ms wall; Rattle dialect on Darwin |
| `rattle-run` in Docker `linux/amd64` | qemu + compile + run | skipped here: Docker daemon was down |

On that run Python posted 1 784 clean rows and 7 328 with a variance inside the hold band. Quantity misses are 552 rows (`digest[6] % 40 == 0` only). Amount gaps stay on `amount_out_of_tolerance` (5 576) or `posted_variance`, not on `inv_qty`. The mix is still a timing load built from award amounts and start dates, not a claim about real AP error rates.

See `cpp/README.md` and `rattle/README.md`. The public TSV is generated, not committed (`fixtures/bench/data/`). Golden rows for the C++ tests live in `fixtures/bench/golden.tsv`.

## Cloudflare Containers

The hosted workbench runs on Cloudflare Containers (one `basic` instance, sleeps after 10 minutes idle). To redeploy from the repo root:

```bash
cd cloudflare
npm install
npx wrangler deploy
```

`wrangler.jsonc` builds the image from the repo root with `.dockerignore`, pins the public host in `src/index.ts`, and proxies WebSockets to Shiny.

For a Terraform-managed copy (separate Worker named `<repo>-workbench-tf`), see `cloudflare/terraform/README.md`. The script there builds and pushes the same Dockerfile, applies the Worker, Version and deployment with the Cloudflare Terraform provider, and registers the Durable Object container application through the API.

## Honesty

The ERP is a JSON store behind `ErpAdapter`. That is not SAP, Dynamics, Oracle, or NetSuite tenure.

## Docs

- `docs/discovery.md` — kickoff notes
- `docs/architecture.md` — data model and tools
- `docs/security.md` — scoped mock, audit log, live flag off
- `docs/tradeoffs.md` — speed / quality / cost
- `docs/runbook.md` — commands
