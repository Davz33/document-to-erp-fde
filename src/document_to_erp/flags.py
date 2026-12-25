"""Human-approval / live-posting flag. Default off."""

from os import environ

ENV_LIVE_POSTING = "DOCUMENT_TO_ERP_LIVE_POSTING"


def live_posting_enabled() -> bool:
    value = environ.get(ENV_LIVE_POSTING, "").strip().lower()
    return value in {"1", "true", "yes", "on"}
