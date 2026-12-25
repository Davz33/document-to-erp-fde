# Public fixture sources

Retrieved **2026-12-24**.

| Asset | Source | License |
|-------|--------|---------|
| `fixtures/bench/data/invoices-public-*.tsv` | [USAspending.gov](https://api.usaspending.gov/) `spending_by_award` (contracts/grants, 2023–2025) | U.S. Government work (public domain) |
| Golden `fixtures/invoices/*.json` | Unchanged fictional AP edge cases | Demo-only |

Award **Recipient Name** and **Award Amount** seed the tab-separated match rows; amounts are expanded deterministically to 5k–20k lines for bench timing. Invoice quantity stays on the PO remaining quantity unless the row is a sparse qty miss. Amount gaps stay on the amount fields. Golden JSON invoices are not replaced.

Regenerate:

```bash
python3 scripts/fetch_public_data.py --n 20000 --max-pages 25
```

Bench prefers `invoices-public-{n}.tsv` when present (`python -m document_to_erp bench`).