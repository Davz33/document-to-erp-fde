"""Turn a loaded document into invoice fields.

The default path reads structured JSON. An LLM client is optional and
must be injected; there is no network call here.
"""

from __future__ import annotations

from collections.abc import Callable

from document_to_erp.models import ExtractedInvoice, InvoiceDocument, extracted_from_dict


def extract_invoice(
    doc: InvoiceDocument,
    *,
    use_llm: bool = False,
    llm_client: object | None = None,
) -> ExtractedInvoice:
    """Parse fields from `doc`.

    When `use_llm` is false, the payload is treated as already structured.
    When `use_llm` is true, a client with `extract_invoice` must be passed.
    """
    if use_llm:
        return _extract_with_llm(doc, llm_client)
    return _extract_structured(doc)


def _extract_structured(doc: InvoiceDocument) -> ExtractedInvoice:
    payload = doc.payload
    if "invoice_number" not in payload or "total" not in payload:
        raise ValueError(
            f"{doc.source} is not a structured invoice fixture "
            "(needs invoice_number and total)"
        )
    extracted = extracted_from_dict(payload)
    if extracted.confidence == 1.0 and "confidence" not in payload:
        extracted.confidence = 1.0
    return extracted


def _extract_with_llm(doc: InvoiceDocument, llm_client: object | None) -> ExtractedInvoice:
    if llm_client is None:
        raise NotImplementedError(
            "LLM extract needs an injected client; the default path is deterministic JSON"
        )
    method = getattr(llm_client, "extract_invoice", None)
    if not callable(method):
        raise NotImplementedError("injected client has no extract_invoice method")
    extract_fn: Callable[[InvoiceDocument], ExtractedInvoice] = method
    return extract_fn(doc)
