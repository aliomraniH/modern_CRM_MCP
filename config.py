"""Environment configuration loader.

Reads credentials from environment variables, Replit Secrets, or local data files.
Supports both env-var-based config and the settings UI stored config.
"""

import os
import json
import logging

logger = logging.getLogger(__name__)


def _get_optional(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def get_service_account_info() -> dict:
    raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    if raw:
        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            raise EnvironmentError(f"GOOGLE_SERVICE_ACCOUNT_JSON is not valid JSON: {e}")

    try:
        from web.settings_store import get_service_account_from_db
        db_sa = get_service_account_from_db()
        if db_sa:
            return db_sa
    except ImportError:
        pass

    sa_file = os.path.join(os.path.dirname(__file__), "data", "service_account.json")
    if os.path.exists(sa_file):
        try:
            with open(sa_file, "r") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            raise EnvironmentError(f"data/service_account.json is not valid: {e}")

    raise EnvironmentError(
        "No service account configured. Either set GOOGLE_SERVICE_ACCOUNT_JSON "
        "or place a service_account.json file in the data/ directory."
    )


def get_spreadsheet_id() -> str:
    sid = os.environ.get("SPREADSHEET_ID")
    if sid:
        return sid

    try:
        from web.settings_store import get_selected_spreadsheet
        selected = get_selected_spreadsheet()
        if selected and selected.get("id"):
            return selected["id"]
    except ImportError:
        pass

    raise EnvironmentError(
        "No spreadsheet selected. Use the Settings UI to select a Google Sheet."
    )


SPREADSHEET_ID: str = os.environ.get("SPREADSHEET_ID", "")

USE_SMTP_FALLBACK: bool = _get_optional("USE_SMTP_FALLBACK", "false").lower() == "true"

DELEGATED_USER_EMAIL: str = _get_optional("DELEGATED_USER_EMAIL")

GMAIL_ADDRESS: str = _get_optional("GMAIL_ADDRESS")
GMAIL_APP_PASSWORD: str = _get_optional("GMAIL_APP_PASSWORD")

_port_str = _get_optional("MCP_SERVER_PORT", "5000")
MCP_SERVER_PORT: int = int(_port_str) if _port_str.strip() else 5000

SHEETS_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://mail.google.com/",
]

DOCS_SCOPES = [
    "https://www.googleapis.com/auth/documents",
]

ALL_SCOPES = SHEETS_SCOPES + GMAIL_SCOPES + DOCS_SCOPES


def validate_config():
    errors = []
    try:
        get_service_account_info()
    except EnvironmentError as e:
        errors.append(str(e))

    try:
        get_spreadsheet_id()
    except EnvironmentError as e:
        errors.append(str(e))

    if errors:
        for err in errors:
            logger.error(f"Config error: {err}")
        raise EnvironmentError("Configuration errors found.")

    logger.info("Configuration validated successfully.")


def validate_config_soft() -> list[str]:
    issues = []
    try:
        get_service_account_info()
    except EnvironmentError as e:
        issues.append(str(e))

    try:
        get_spreadsheet_id()
    except EnvironmentError as e:
        issues.append(str(e))

    return issues
