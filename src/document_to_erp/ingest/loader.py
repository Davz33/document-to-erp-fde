"""Load invoice fixtures from disk."""

from __future__ import annotations

import json
from pathlib import Path

from document_to_erp.models import InvoiceDocument


def load_invoice(path: Path) -> InvoiceDocument:
    """Read one JSON invoice fixture."""
    text = path.read_text(encoding="utf-8")
    payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return InvoiceDocument(source=path, payload=payload, raw_text=text)
