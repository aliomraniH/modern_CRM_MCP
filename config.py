"""Environment configuration loader.

All credentials and settings are read from environment variables.
On Replit, set these via Tools → Secrets.
For local development, export them in your shell or use a .env file.
"""

import os
import json
import logging

logger = logging.getLogger(__name__)


def _get_required(key: str) -> str:
    value = os.environ.get(key)
    if not value:
        raise EnvironmentError(
            f"Required environment variable '{key}' is not set. "
            f"Add it to Replit Secrets or export it in your shell."
        )
    return value


def _get_optional(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


# --- Google Service Account ---

def get_service_account_info() -> dict:
    """Parse the service account JSON from the environment variable."""
    raw = _get_required("GOOGLE_SERVICE_ACCOUNT_JSON")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise EnvironmentError(
            f"GOOGLE_SERVICE_ACCOUNT_JSON is not valid JSON: {e}. "
            f"Make sure you pasted the entire JSON key file contents."
        )


# --- Google Sheets ---

SPREADSHEET_ID: str = os.environ.get("SPREADSHEET_ID", "")

def get_spreadsheet_id() -> str:
    return _get_required("SPREADSHEET_ID")


# --- Gmail Auth Path ---

USE_SMTP_FALLBACK: bool = _get_optional("USE_SMTP_FALLBACK", "false").lower() == "true"

# Path A: Google Workspace delegation
DELEGATED_USER_EMAIL: str = _get_optional("DELEGATED_USER_EMAIL")

# Path B: SMTP fallback for personal Gmail
GMAIL_ADDRESS: str = _get_optional("GMAIL_ADDRESS")
GMAIL_APP_PASSWORD: str = _get_optional("GMAIL_APP_PASSWORD")

# --- Server ---

_port_str = _get_optional("MCP_SERVER_PORT", "8080")
MCP_SERVER_PORT: int = int(_port_str) if _port_str.strip() else 8080

# --- Google API Scopes ---

SHEETS_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",          # Full Drive access for creating/sharing files
]

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
]

DOCS_SCOPES = [
    "https://www.googleapis.com/auth/documents",      # Google Docs API
]

ALL_SCOPES = SHEETS_SCOPES + GMAIL_SCOPES + DOCS_SCOPES


def validate_config():
    """Validate that the minimum required configuration is present."""
    errors = []

    # Service account JSON is always required
    try:
        get_service_account_info()
    except EnvironmentError as e:
        errors.append(str(e))

    # Spreadsheet ID is always required
    if not os.environ.get("SPREADSHEET_ID"):
        errors.append(
            "SPREADSHEET_ID is not set. Get it from your Google Sheet URL: "
            "https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/edit"
        )

    # Gmail-specific validation
    if USE_SMTP_FALLBACK:
        if not GMAIL_ADDRESS:
            errors.append(
                "USE_SMTP_FALLBACK is true but GMAIL_ADDRESS is not set. "
                "Set the Gmail address to send from."
            )
        if not GMAIL_APP_PASSWORD:
            errors.append(
                "USE_SMTP_FALLBACK is true but GMAIL_APP_PASSWORD is not set. "
                "Generate one at https://myaccount.google.com/apppasswords"
            )
    else:
        if not DELEGATED_USER_EMAIL:
            logger.warning(
                "USE_SMTP_FALLBACK is false but DELEGATED_USER_EMAIL is not set. "
                "Gmail API tools will fail without domain-wide delegation. "
                "Set USE_SMTP_FALLBACK=true to use SMTP instead."
            )

    if errors:
        for err in errors:
            logger.error(f"Config error: {err}")
        raise EnvironmentError(
            "Configuration errors found. Fix the issues above and restart."
        )

    logger.info("Configuration validated successfully.")
    logger.info(f"Gmail mode: {'SMTP fallback' if USE_SMTP_FALLBACK else 'API (domain-wide delegation)'}")
