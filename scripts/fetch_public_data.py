#!/usr/bin/env python3
"""Download federal award rows and map them onto the bench TSV schema.

Source: USAspending.gov API (U.S. Government work — public domain).
Golden JSON invoices under fixtures/invoices/ are unchanged.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH_DIR = ROOT / "fixtures" / "bench" / "data"
API = "https://api.usaspending.gov/api/v2/search/spending_by_award/"


def fetch_page(page: int, limit: int) -> list[dict]:
    body = json.dumps(
        {
            "filters": {
                "time_period": [
                    {"start_date": "2023-01-01", "end_date": "2025-12-31"}
                ],
                "award_type_codes": ["A", "B", "C", "D"],
            },
            "fields": [
                "Award ID",
                "Recipient Name",
                "Award Amount",
                "Start Date",
                "Awarding Agency",
            ],
            "page": page,
            "limit": limit,
            "sort": "Award Amount",
            "order": "desc",
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        API,
        data=body,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "document-to-erp-fde/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        payload = json.load(response)
    return list(payload.get("results", []))


def amount_pence(value: object) -> int:
    try:
        return int(round(float(value) * 100))
    except (TypeError, ValueError):
        return 10_000


def date_slip_days(award: dict, digest: bytes) -> int:
    """Invoice-vs-PO day slip seeded from the award start date when present."""
    start = award.get("Start Date")
    if isinstance(start, str) and len(start) >= 10 and start[4] == "-" and start[7] == "-":
        try:
            month = int(start[5:7])
            day = int(start[8:10])
            return (month + day + digest[4]) % 12
        except ValueError:
            pass
    return digest[4] % 12


def row_from_award(award: dict, index: int) -> str:
    digest = hashlib.sha256(
        f"{award.get('Award ID')}-{index}".encode("utf-8")
    ).digest()
    vendor_found = 1 if award.get("Recipient Name") else 0
    po_total = amount_pence(award.get("Award Amount"))
    # 20-cent steps so some gaps sit inside the 50-cent amount band.
    inv_total = po_total + ((digest[0] % 7) - 3) * 20
    remaining = 5 + (digest[1] % 20)
    # Quantity stays on the PO unless this row is a deliberate qty miss.
    # Amount gaps belong on amount_delta, not on inv_qty.
    inv_qty = remaining + 1 if digest[6] % 40 == 0 else remaining
    dup = 1 if digest[2] % 97 == 0 else 0
    duplicate_window = 1 if digest[3] % 113 == 0 else 0
    amount_delta = abs(po_total - inv_total)
    date_delta = date_slip_days(award, digest)
    fields = [
        vendor_found,
        1,
        1,
        1,
        1,
        remaining,
        inv_qty,
        po_total,
        inv_total,
        dup,
        duplicate_window,
        amount_delta,
        date_delta,
        50,
        7,
        80 if amount_delta > 500 else 50,
        6 if inv_qty > remaining else (0 if inv_total == po_total else 7),
        1 + (digest[5] % 400),
    ]
    return "\t".join(str(x) for x in fields)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=20_000)
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--max-pages", type=int, default=40)
    args = parser.parse_args()
    seeds: list[str] = []
    page = 1
    while page <= args.max_pages:
        batch = fetch_page(page, args.page_size)
        if not batch:
            break
        for award in batch:
            seeds.append(row_from_award(award, len(seeds)))
        page += 1
    if not seeds:
        raise SystemExit("no awards returned from USAspending")
    lines = [seeds[i % len(seeds)] for i in range(args.n)]
    for size in (5000, 8000, 10000, 20000, 50000):
        subset = lines[: min(size, len(lines))]
        if not subset:
            continue
        path = BENCH_DIR / f"invoices-public-{len(subset)}.tsv"
        path.write_text("\n".join(subset) + "\n", encoding="utf-8")
        print(f"wrote {len(subset)} rows -> {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())