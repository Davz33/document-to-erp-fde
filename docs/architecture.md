# Architecture — document to mock ERP

Sketch for the Alpenwerk AP loop in `docs/discovery.md`. The running system is a **mock ERP** behind a Python `Protocol`. A later real system implements the same methods. This file does not describe SAP, Dynamics, Oracle, or NetSuite production work.

Layout:

```
src/document_to_erp/
  ingest/             document → InvoiceDraft
  agent/tools.py      extract, lookup, match, post, queue
  agent/loop.py       run_engagement + ToolCall log
  erp/                ErpAdapter + JSON store
  evals/              field scores vs fixtures/evals/golden.json
fixtures/
  invoices/           two golden documents (post, exception)
  erp/                vendors, POs, remaining quantities
  evals/golden.json
```

## Data model

| Record | Fields that matter for posting |
| --- | --- |
| `Document` | `id`, source path, received-at, content hash |
| `InvoiceDraft` | vendor name / VAT-id, invoice number, date, currency, PO number, lines, net, tax, gross |
| `InvoiceLine` | description, qty, unit, unit price, amount, PO line hint |
| `Vendor` | `vendor_id`, name, VAT-id, currency, blocked flag |
| `PurchaseOrder` | `po_number`, vendor_id, status, lines |
| `PoLine` | line number, item, ordered qty, remaining qty, unit price |
| `MatchResult` | vendor_id, po_number, line matches, tolerances, reasons |
| `Posting` | posting_id, invoice number, vendor_id, amounts, timestamp, tool-call id |
| `ExceptionCase` | case_id, reason code, payload snapshot, owner, timestamp |
| `ToolCall` | name, args (redacted), result status, latency_ms, ts |

Reason codes include `unknown_vendor`, `vat_invalid`, `currency_mismatch`, `missing_po`, `qty_over_remaining`, `amount_out_of_tolerance`, `duplicate_invoice`, and `payment_hold`.

## Integrations

Nothing talks to a live finance system in this repo.

| Direction | What | How in this kit |
| --- | --- | --- |
| In | Invoice document | Fixture files under `fixtures/invoices/` (PDF or structured stand-in) |
| In | Vendor + PO master | JSON store loaded by the mock adapter |
| Out | Posting | `ErpAdapter.post_invoice` → JSON posting log |
| Out | Exception | `ErpAdapter.queue_exception` → JSON exception log |
| Out | Audit | append-only tool-call log from the agent loop |

A real engagement would map the same four directions onto an existing platform inbox, a scoped ERP API, and the customer’s identity provider. Do not add a named-ERP SDK here unless the work is real.

## Agent / workflow

Deterministic tools first. An optional LLM extract later calls the **same** tools and is judged by the **same** golden cases.

```
run_engagement(document)
  extract_invoice(document, use_llm=False)
  lookup_vendor(name | vat_id)
  check_vat                     # CHE-123.456.789, match vendor master
  vendor currency               # invoice currency must match vendor
  lookup_po(po_number)
  match_lines(invoice, po)     # remaining qty + price tolerance
  if match ok and not duplicate:
      post_invoice(...)        # no-op write if live flag is off
  else:
      queue_exception(reason)
```

Each step writes one `ToolCall`. The loop does not invent ERP fields. If extract cannot fill vendor, invoice number, or gross, it queues `extract_incomplete` instead of guessing a post.

Default `python -m document_to_erp demo` must finish this path without an API key.

## Mock ERP adapter protocol

The mock is a JSON document plus an in-process adapter. Swapping later means implementing `ErpAdapter`, not renaming the mock.

```python
from typing import Protocol

class ErpAdapter(Protocol):
    def get_vendor(self, *, vendor_id: str | None = None,
                   name: str | None = None, vat_id: str | None = None) -> Vendor | None: ...
    def get_po(self, po_number: str) -> PurchaseOrder | None: ...
    def remaining_qty(self, po_number: str, po_line: int) -> float: ...
    def find_duplicate(self, vendor_id: str, invoice_number: str) -> Posting | None: ...
    def post_invoice(self, posting: Posting) -> str: ...          # posting_id
    def queue_exception(self, case: ExceptionCase) -> str: ...    # case_id
    def list_postings(self) -> list[Posting]: ...
    def list_exceptions(self) -> list[ExceptionCase]: ...
```

Rules the mock enforces (and a later system should keep):

- Blocked vendor → exception, never post.
- Missing or closed PO → exception.
- Line qty above remaining qty → exception.
- `post_invoice` is a no-op toward any external host unless the human-approval / live-posting flag is on (it stays off in this repo).

## Observability

Three logs, all local, all fixture-safe:

| Log | Written when | Used for |
| --- | --- | --- |
| Tool-call log | every tool, success or fail | evals name the bad step; client engineering can read the path |
| Posting log | after a successful mock post | demo summary; golden expected postings |
| Exception log | after queue | demo summary; golden expected reason codes |

A failing eval should name the tool call that went wrong, not only “accuracy dropped.” Field-level scores: vendor, PO, total, currency.

## Build vs buy vs configure

| Choice | This repo | A real AP engagement |
| --- | --- | --- |
| Configure | Mock ERP JSON, golden cases, posting rules, exception codes | Customer master-data mapping, tolerances, who can post |
| Buy / reuse | Nothing. No OCR vendor, no ERP licence | Reuse the platform’s extract, inbox, and eval harness first |
| Build | Thin loop, `ErpAdapter`, logs, CLI demo | Only the gap the platform does not already cover |

This repository **configures a mock** so the loop is visible on a laptop. It is not a new accounts-payable product. If a later customer already has extraction or matching, wire those as tools and keep the adapter. Do not rebuild OCR to look busy. Do not ship a named-ERP connector from this demo.
