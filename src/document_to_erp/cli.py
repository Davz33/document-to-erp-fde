"""Thin wrapper so `document_to_erp.cli:main` matches python -m."""

from document_to_erp.__main__ import main

__all__ = ["main"]
