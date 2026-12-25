# Trade-offs — days, not quarters

An FDE does not get a quarter to pick a platform. The Alpenwerk slice (fictional) has a demo date a few working days after kickoff. These are the speed / quality / cost calls this kit makes, and when to show a rough path versus stop for an eval.

## Speed

| Call | Why now | Cost of the other option |
| --- | --- | --- |
| Deterministic extract on fixtures, no API key | IT can watch the tools on day one | Waiting on a vendor model hides the match bug |
| Two golden documents (post + exception) | Enough to show the loop Lena and Thomas asked for | A 40-invoice corpus delays the first meeting |
| JSON mock behind `ErpAdapter` | Adapter is the integration; JSON is the stand-in | A named-ERP sandbox implies tenure we do not have |
| CLI demo before UI | Terminal output is enough for 22 Dec | A table UI is phase 4, after the loop is boring |

Ship the posting path as soon as one invoice posts and one exception has a reason code. Rough edges stay visible: remaining quantity can be a printed field, not a dashboard.

## Quality

Quality is “the mock posted the same vendor, PO, total, and currency the golden file expected,” not a vibe that extraction looked fluent.

- Field-level scores on vendor, PO, total, currency.
- A failing eval names the tool call, not only a blended accuracy number.
- New exception types get a fixture in the same change as the rule.

Do not raise extract “accuracy” by posting when the vendor is unknown. That is speed stolen from quality, and finance will not forgive it.

## Cost

| Spend | Default in this kit |
| --- | --- |
| LLM API | Off. Optional later, same tools, same goldens. |
| OCR vendor | None. Fixtures are structured enough to parse. |
| ERP licence | None. Mock JSON. |
| Engineer time | Loop + logs + two evals, then a short demo. |

A real engagement still prefers **configure the platform you already have** over buying a second AP product or building OCR. This repo is the mock of that habit, not a licence recommendation.

## Build vs buy vs configure (short)

Already in `docs/architecture.md`. The decision for *this* week: **configure the mock**. Build only the thin loop. Do not buy an extractor to impress a kickoff. Do not build a named-ERP connector.

## When to demo rough

Demo when all of these are true:

- Kickoff notes exist (`docs/discovery.md` or a filled `patterns/discovery-notes.template.md`).
- `python -m document_to_erp demo` shows one post and one exception without an API key.
- The tool-call log is readable by a client engineer who did not write the code.
- You can say out loud what is fake (mock ERP, fixture PDFs, live flag off).

Show remaining-quantity on the exception even if the UI is stdout. Fold that feedback the same day if it is a one-line print.

## When to stop and add an eval

Stop product work and add or update `fixtures/evals/golden.json` when:

- a posting rule changes (tolerance, duplicate key, blocked vendor)
- a new exception reason appears
- extract starts using an LLM (`use_llm=True`)
- a demo bug was “it posted when it should have queued”
- CI would otherwise stay green while the posting path is wrong

Do not add an eval framework (DeepEval or otherwise) before the golden JSON exists. Do not skip goldens to polish a UI.

## Explicitly out of scope this week

- Multi-tenant SaaS
- Live mailbox credentials
- Claiming SAP / Dynamics / Oracle / NetSuite years
- Perfect German copy or a language certificate
