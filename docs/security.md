# Security — earning trust with client engineering

Alpenwerk’s IT (fictional: Nico Frei in `docs/discovery.md`) does not grant a posting API because a demo looked clever. They grant a **narrow** path they can audit. This kit shows that shape on a mock. There are no real customer invoices, no live ERP credentials, and no named-ERP production access.

## What we promise in the room

1. Scoped API, not a shared admin login.
2. No secrets in git.
3. Fixture data only.
4. An audit log of every tool call.
5. A human-approval flag in front of any live post (the flag stays off here).

## Scoped API

The mock adapter exposes only the methods on `ErpAdapter` (`docs/architecture.md`):

| Scope | Allowed in this kit | Not allowed |
| --- | --- | --- |
| Read vendors | lookup by id, name, or VAT-id | dump the whole chart of accounts |
| Read POs | one PO at a time | unbounded search across years |
| Read remaining qty | the PO line under match | rewrite ordered quantity |
| Write posting | mock JSON, and only when the live flag is on | payment run, bank file, vendor master edits |
| Write exception | mock queue | deleting finance history |

A later real adapter should map to the customer’s least-privilege role (read vendor + PO, create parked invoice or equivalent). Do not copy a human’s interactive ERP password into an agent.

## No secrets in git

- `.env` is gitignored. LLM keys are optional.
- Default `demo` and `evals` run with no network model.
- Do not commit API tokens, mailbox passwords, or ERP basic-auth headers — not even “expired demo” ones.
- If a key is needed for phase 3 extract, it stays on the machine that runs the demo.

If you find a secret in a patch, drop the patch. Do not rotate it from this public repo; the owner of the key rotates it.

## Fixture data only

All invoices, vendors, and POs under `fixtures/` are fictional (Alpenwerk AG, Winterthur, and invented suppliers).

Do not add:

- invoices, vendors, or credentials from a real employer or customer
- real IBAN, VAT-id, or employee names
- screenshots of a live ERP

Redaction is not a licence to import a real PDF and “just blur the header.” Start from made-up documents.

## Audit log of tool calls

Every extract, lookup, match, post, and queue writes a `ToolCall` line: tool name, redacted arguments, status, latency, timestamp.

Client engineering should be able to answer:

- which document was read
- which vendor and PO were queried
- whether the path posted or queued
- which tool failed if an eval fails

Do not log raw document bytes or secrets. Hash the file; keep extracted fields that finance already sees on the invoice.

Posting log and exception log are separate append-only streams so a reviewer can read outcomes without replaying the agent.

## Human approval before live posting

Flag (name may vary in code): live posting / human approval. Default **off**.

| Flag | What `post_invoice` does |
| --- | --- |
| off (default) | record a mock posting in JSON; no external host |
| on | still not implemented in this public kit; a real engagement would require a named human and a scoped token |

The demo may *show* a posting record. That is not a live booking. Do not hide the flag, and do not default it on to make a screenshot prettier.

## What this repo will not do

- Open a tunnel to a customer network
- Scrape a live ERP UI
- Store mailbox contents outside fixtures
- Claim a security review of SAP, Dynamics, Oracle, or NetSuite

Trust here is the habit: small surface, visible log, human in front of write.
