"""stdin TSV → counts. Same protocol as the Rattle binary."""

from __future__ import annotations

import argparse
import json
import sys

from document_to_erp.bench.engine import NAMES, batch_counts, classify_line, totals_balance


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="document_to_erp.bench.cli")
    parser.add_argument("--json", action="store_true", help="emit summary as one JSON object")
    parser.add_argument(
        "--outcome",
        default=None,
        help="print the raw rows that land on this outcome instead of counts",
    )
    args = parser.parse_args(argv)
    if args.outcome is not None:
        if args.outcome not in NAMES:
            print("unknown outcome: " + args.outcome, file=sys.stderr)
            print("known: " + ", ".join(NAMES), file=sys.stderr)
            return 64
        wanted = NAMES.index(args.outcome)
        for line in sys.stdin:
            raw = line.strip()
            if not raw:
                continue
            if classify_line(raw) == wanted:
                sys.stdout.write(raw + "\n")
        return 0
    text = sys.stdin.read()
    summary = batch_counts(text)
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        for key, value in summary.items():
            sys.stdout.write(f"{key}\t{value}\n")
    if not totals_balance(summary):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
