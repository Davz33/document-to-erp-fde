"""Fictional Swiss-style VAT ids for the Alpenwerk demo.

The pattern is CHE-123.456.789. These numbers are invented.
"""

from __future__ import annotations

import re

VAT_PATTERN = re.compile(r"^CHE-\d{3}\.\d{3}\.\d{3}$")
REASON_VAT = "vat_invalid"


def normalize_vat(value: object) -> str:
    return str(value or "").strip().upper()


def vat_format_ok(value: object) -> bool:
    return bool(VAT_PATTERN.fullmatch(normalize_vat(value)))


def check_vat_ids(invoice_vat: object, vendor_vat: object) -> dict[str, object]:
    """Invoice VAT must match the vendor master and the CHE pattern."""
    invoice = normalize_vat(invoice_vat)
    vendor = normalize_vat(vendor_vat)
    if not invoice:
        return {
            "ok": False,
            "reason": REASON_VAT,
            "detail": "invoice VAT missing",
            "invoice_vat": invoice,
            "vendor_vat": vendor,
        }
    if not vat_format_ok(invoice):
        return {
            "ok": False,
            "reason": REASON_VAT,
            "detail": f"invoice VAT {invoice} is not CHE-123.456.789",
            "invoice_vat": invoice,
            "vendor_vat": vendor,
        }
    if not vendor:
        return {
            "ok": False,
            "reason": REASON_VAT,
            "detail": "vendor VAT missing",
            "invoice_vat": invoice,
            "vendor_vat": vendor,
        }
    if not vat_format_ok(vendor):
        return {
            "ok": False,
            "reason": REASON_VAT,
            "detail": f"vendor VAT {vendor} is not CHE-123.456.789",
            "invoice_vat": invoice,
            "vendor_vat": vendor,
        }
    if invoice != vendor:
        return {
            "ok": False,
            "reason": REASON_VAT,
            "detail": f"invoice VAT {invoice} does not match vendor {vendor}",
            "invoice_vat": invoice,
            "vendor_vat": vendor,
        }
    return {
        "ok": True,
        "reason": None,
        "detail": None,
        "invoice_vat": invoice,
        "vendor_vat": vendor,
    }
