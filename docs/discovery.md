# Discovery notes — Alpenwerk AG (fictional)

These notes are a **fictional kickoff**. Alpenwerk AG is not a real customer. This repository is a demo of an accounts-payable loop on a mock ERP. It is not a paid case study and not evidence of named-ERP production tenure.

Meeting date: 18 December 2026  
Place: Winterthur (conference room next to finance)  
Next demo: 22 December 2026, 30 minutes, AP clerk + process owner + client engineer

## Attendees

| Name | Role | Why they were in the room |
| --- | --- | --- |
| Lena Meier | AP clerk | Types invoices. Knows the exceptions that never make the slide. |
| Thomas Berger | Process owner (Finance) | Owns close calendar, payment run, and who is allowed to post. |
| Nico Frei | Client engineer (IT) | Owns mailbox routing, the spreadsheet workbook, and any future API scope. |
| Forward deployed engineer | Visitor | Translate stated problem into a target-state loop and a first demo. |

## Stated problem

Finance asked for “AI for invoices.” The slide said: PDFs arrive by email, processing is slow, and an OCR model should read them so AP can catch up before the payment run.

What they asked to buy: extraction accuracy. What they measured today: days from mailbox to posting.

## Real problem underneath

The clerk is not waiting on pixels. The clerk is waiting on a match.

1. A PDF lands in `ap-invoices@alpenwerk.example`.
2. Lena copies vendor name, invoice number, date, PO number, net, VAT, and gross into a shared spreadsheet.
3. Someone else (often Thomas during close) retypes the same row into the ERP.
4. Quantity and price differences, unknown vendors, and missing POs sit in the same mailbox thread. There is no exception queue with an owner.
5. Nobody checks remaining PO quantity before posting. Duplicate invoice numbers for the same vendor have been paid twice.
6. “Posted” means a human confirmed the booking. There is no scoped posting API in use, and IT will not open a write path without an audit log and a human flag.

The bottleneck is vendor/PO match plus exception handling, not whether a model can read a header. Extraction still matters. It is not the workflow. Goods-receipt (three-way) matching was asked about; it is not in the first demo.

## Current workflow

```
PDF invoice (email)
        │
        ▼
Shared spreadsheet (copy / paste)
        │
        ▼
Human types into ERP
        │
        ├── posted (if PO looks close enough)
        └── mailbox thread (everything else)
```

Systems in the room, named only as roles:

- Inbox: shared mailbox
- Worklist: Excel workbook on a file share
- System of record: Alpenwerk’s existing ERP (unnamed here on purpose; this kit uses a mock later)
- Master data: vendor list exported monthly; POs exported on request

No production connector to SAP, Microsoft Dynamics, Oracle, or NetSuite is in scope for this demo. The live system stays unnamed.

## Target state

```
Document arrives
        │
        ▼
Extract fields (deterministic first; LLM later, same tools)
        │
        ▼
Match vendor + PO (+ remaining quantity)
        │
        ├── post (within tolerance, vendor known, PO open)
        └── exception queue (human owns the case)
```

Done for a first demo: one invoice posts, one invoice lands in the exception queue, and both paths leave a tool-call log.

Not done in the first demo: live posting, mailbox polling in production, tax reporting, payment run.

## Process notes (German)

Aktueller Ablauf: Lieferantenrechnungen kommen als PDF per E-Mail. Die Kreditorenbuchhaltung überträgt Lieferant, Rechnungsnummer, Bestellnummer, Betrag und Währung in eine gemeinsame Tabelle. Eine zweite Person tippt dieselben Werte anschliessend ins ERP. Mengen- und Preisabweichungen sowie unbekannte Lieferanten bleiben in einem Sammelpostfach liegen. Ziel: Felder extrahieren, Bestellung abgleichen, buchen oder in eine Ausnahmequeue legen — ohne dass jemand den Beleg abtippt.

English of the same paragraph: supplier invoices arrive as PDF by email. AP copies vendor, invoice number, PO, amount, and currency into a shared table. A second person types the same values into the ERP. Quantity and price mismatches and unknown vendors stay in a shared mailbox. Target: extract, match the PO, post or put the case on an exception queue — nobody retypes the document.

German is useful in this room. These notes are not a language certificate and do not state a CEFR level.

## Questions asked in the room

An FDE asks these before promising a posting path.

**Process**

- Who is allowed to post, and who may only park a document?
- Is the match two-way (invoice ↔ PO) or three-way (invoice ↔ PO ↔ goods receipt)?
- What price and quantity tolerance is already accepted by finance, including Swiss VAT (MWST)?
- What is a duplicate: same vendor + invoice number, or also same amount and date?
- Who owns an exception after it leaves the mailbox? SLA to the payment run?

**Master data and documents**

- How stale is the vendor export? Blocked vendors? IBAN changes?
- Are POs always on the invoice, or do non-PO invoices exist (utilities, rent)?
- Currency mix: CHF only, or EUR as well?
- What does “posted” mean for audit: draft, parked, or payment-relevant?

**Systems and trust**

- Is there any read API for vendors and POs today, or only file exports?
- What write scope would IT allow, and only after which log?
- Will a human approval flag stay in front of any live post?
- Which two real PDFs (redacted) become the first golden cases? In this kit those are fixtures, not Alpenwerk files.

**Demo contract**

- What must be visible on 22 December so Lena and Thomas trust a second meeting: a posted invoice, an exception with a reason, and a log they can read?

## Decisions from the hour

- First slice is PO invoices only. Non-PO invoices stay in the mailbox.
- Unknown vendor, missing PO, and quantity over remaining PO quantity are exceptions, not “best effort” posts.
- Default path stays deterministic so IT can watch the tools without an external model.
- Live posting stays off until a human-approval flag exists.

## Feedback folded after the first CLI (20 December 2026)

Thomas asked to see remaining PO quantity on the worklist, not only the invoice total. The match tool now returns `remaining_qty`; the demo CLI and the local HTML inbox print it on every row. Lena still sees posted vs parked. Nico still sees the tool names and latency.

## Open

- Goods-receipt matching (three-way) — asked, not in the first demo.
- Mailbox poll versus drop-folder — Nico will decide after the CLI demo.
- Whether a later real ERP implements the same adapter protocol. This kit implements a mock only.
