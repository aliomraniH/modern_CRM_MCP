"""Shared Google authentication using service account credentials.

Loads the service account JSON from the GOOGLE_SERVICE_ACCOUNT_JSON environment
variable (no file on disk). Provides separate credential getters for Sheets and
Gmail since Gmail requires domain-wide delegation (with_subject) on Workspace
accounts.
"""

import logging
from functools import lru_cache

from google.oauth2 import service_account

from config import (
    get_service_account_info,
    SHEETS_SCOPES,
    GMAIL_SCOPES,
    ALL_SCOPES,
    DELEGATED_USER_EMAIL,
    USE_SMTP_FALLBACK,
)

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _base_credentials() -> service_account.Credentials:
    """Load service account credentials with all scopes."""
    info = get_service_account_info()
    creds = service_account.Credentials.from_service_account_info(info, scopes=ALL_SCOPES)
    logger.info(f"Loaded service account: {creds.service_account_email}")
    return creds


def reset_credentials_cache():
    _base_credentials.cache_clear()
    logger.info("Service account credentials cache cleared")


def get_sheets_credentials() -> service_account.Credentials:
    """Get credentials scoped for Google Sheets and Drive.

    No delegation needed — the sheet is shared with the service account directly.
    """
    return _base_credentials()


def get_gmail_credentials() -> service_account.Credentials:
    """Get credentials for the Gmail API.

    Path A (Google Workspace): Uses domain-wide delegation by calling
    with_subject() to impersonate the user specified in DELEGATED_USER_EMAIL.

    Path B (personal Gmail): The Gmail API credentials are still returned
    but sending will be handled by SMTP. Reading may not work without
    delegation — the caller should handle errors gracefully.
    """
    base = _base_credentials()

    if USE_SMTP_FALLBACK:
        logger.info(
            "SMTP fallback is enabled. Gmail API credentials returned without "
            "delegation — reading may not work on personal accounts."
        )
        return base

    if not DELEGATED_USER_EMAIL:
        logger.warning(
            "DELEGATED_USER_EMAIL is not set and SMTP fallback is disabled. "
            "Gmail API calls will likely fail."
        )
        return base

    delegated = base.with_subject(DELEGATED_USER_EMAIL)
    logger.info(f"Gmail credentials delegated to: {DELEGATED_USER_EMAIL}")
    return delegated
