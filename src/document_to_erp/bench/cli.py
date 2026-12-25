"""stdin TSV → counts. Same protocol as the Rattle binary."""

from __future__ import annotations

import argparse
import json
import sys

from document_to_erp.bench.engine import batch_counts, totals_balance


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="document_to_erp.bench.cli")
    parser.add_argument("--json", action="store_true", help="emit summary as one JSON object")
    args = parser.parse_args(argv)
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
