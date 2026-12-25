"""Accounts-payable loop: extract, match a mock ERP, post or park."""

from document_to_erp.agent.loop import run_engagement
from document_to_erp.ingest.extract import extract_invoice

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "extract_invoice",
    "run_engagement",
]
