"""Swap point for a later real ERP.

The demo talks to this protocol. JSON files are one implementation.
Do not rename the mock after a vendor product.
"""

from typing import Protocol

from document_to_erp.models import (
    ErpPosting,
    ErpVendor,
    ExceptionCase,
    ExtractedInvoice,
    PurchaseOrder,
)


class ErpAdapter(Protocol):
    def get_vendor(self, vendor_id: str) -> ErpVendor | None:
        ...

    def get_vendor_by_name(self, name: str) -> ErpVendor | None:
        ...

    def get_po(self, po_number: str) -> PurchaseOrder | None:
        ...

    def find_duplicate(self, vendor_id: str, invoice_number: str) -> ErpPosting | None:
        ...

    def find_window_duplicate(
        self,
        vendor_id: str,
        invoice_number: str,
        issue_date: str | None,
        amount: object,
    ) -> ErpPosting | None:
        ...

    def post_invoice(self, invoice: ExtractedInvoice) -> ErpPosting:
        ...

    def open_exception(
        self,
        invoice: ExtractedInvoice,
        reason: str,
        *,
        expected_total: object | None = None,
        actual_total: object | None = None,
        detail: str | None = None,
    ) -> ExceptionCase:
        ...

    def list_exceptions(self) -> list[ExceptionCase]:
        ...
