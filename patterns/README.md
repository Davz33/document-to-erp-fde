# Patterns to bring back

Pieces that should show up on the next engagement without rewriting them from a kickoff transcript. They are habits, not a platform.

Copy the idea; re-implement against the customer’s systems.

## Tool-call log

Every extract, lookup, match, post, and queue appends one `ToolCall` (name, redacted args, status, latency, time).

Bring back when: client engineering asks “what did the agent do?” or an eval fails.

Do not bring back: raw document bytes in the log.

`TOOL_SPECS` in `src/document_to_erp/agent/tools.py` is the same list a later LLM extract would call. Latency and UTC timestamps live on `ToolCall`.

See `docs/architecture.md` (observability) and `docs/security.md` (audit).

## Golden evals

A JSON file of expected postings and exception reasons for a tiny set of documents. Field scores on vendor, PO, total, currency. A fail names the tool call.

Bring back when: posting rules exist at all.

Do not bring back: a large eval product before two goldens pass.

See `docs/tradeoffs.md` and `docs/runbook.md` (`python -m document_to_erp evals`).

## ERP adapter Protocol

`ErpAdapter` is the integration surface: vendor, PO, remaining quantity, duplicate check, post, exception queue. JSON mock now; a later real system implements the same methods.

Bring back when: anyone says “we will just call the ERP.”

Do not bring back: a named SAP / Dynamics / Oracle / NetSuite connector copied from this demo, and do not claim production tenure on those products.

See `docs/architecture.md`.

## Exception queue

Unknown vendor, missing PO, quantity over remaining, price out of tolerance, duplicate invoice — each is a case with a reason, not a mailbox thread.

Bring back when: the stated problem is “OCR” and the real problem is match failures.

See `docs/discovery.md`.

## Discovery notes template

Attendees, stated problem, real problem, target-state process, systems, constraints, next demo date.

Bring back when: you are in the room with an AP clerk, a process owner, and a client engineer.

Fill `patterns/discovery-notes.template.md`. Keep German process notes if the room speaks German. Do not add language levels to job-search cover letters from those notes.
