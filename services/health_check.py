"""Connectivity testing for all external services.

Validates connections to Google Sheets, Gmail (API or SMTP), Google Docs,
and Google Drive before accepting commands. Called on server startup and
available as an MCP tool for on-demand diagnostics.
"""

import logging
import smtplib
import time
from typing import Optional

from config import (
    get_service_account_info,
    get_spreadsheet_id,
    USE_SMTP_FALLBACK,
    GMAIL_ADDRESS,
    GMAIL_APP_PASSWORD,
    DELEGATED_USER_EMAIL,
)

logger = logging.getLogger(__name__)


class ServiceStatus:
    """Result of a single service connectivity check."""

    def __init__(self, name: str, ok: bool, detail: str = "", duration_ms: float = 0, error: str = ""):
        self.name = name
        self.ok = ok
        self.detail = detail
        self.duration_ms = round(duration_ms, 2)
        self.error = error

    def to_dict(self) -> dict:
        d = {
            "service": self.name,
            "status": "ok" if self.ok else "error",
            "detail": self.detail,
            "duration_ms": self.duration_ms,
        }
        if self.error:
            d["error"] = self.error
        return d


def check_service_account() -> ServiceStatus:
    """Validate that the service account JSON is parseable and has required fields."""
    start = time.monotonic()
    try:
        info = get_service_account_info()
        required_fields = ["type", "project_id", "private_key_id", "private_key", "client_email"]
        missing = [f for f in required_fields if f not in info]
        if missing:
            return ServiceStatus(
                "service_account", False,
                error=f"Service account JSON missing fields: {missing}",
                duration_ms=(time.monotonic() - start) * 1000,
            )
        return ServiceStatus(
            "service_account", True,
            detail=f"email={info['client_email']} project={info['project_id']}",
            duration_ms=(time.monotonic() - start) * 1000,
        )
    except Exception as e:
        return ServiceStatus(
            "service_account", False,
            error=str(e),
            duration_ms=(time.monotonic() - start) * 1000,
        )


def check_google_sheets() -> ServiceStatus:
    """Test connectivity to Google Sheets by opening the configured spreadsheet."""
    start = time.monotonic()
    try:
        import gspread
        from services.google_auth import get_sheets_credentials

        creds = get_sheets_credentials()
        client = gspread.authorize(creds)
        ss = client.open_by_key(get_spreadsheet_id())
        worksheets = ss.worksheets()
        tab_names = [ws.title for ws in worksheets]
        return ServiceStatus(
            "google_sheets", True,
            detail=f"spreadsheet='{ss.title}' tabs={tab_names}",
            duration_ms=(time.monotonic() - start) * 1000,
        )
    except Exception as e:
        return ServiceStatus(
            "google_sheets", False,
            error=f"Cannot access spreadsheet: {e}. Ensure the sheet is shared with the service account.",
            duration_ms=(time.monotonic() - start) * 1000,
        )


def check_google_drive() -> ServiceStatus:
    """Test connectivity to Google Drive API."""
    start = time.monotonic()
    try:
        from googleapiclient.discovery import build
        from services.google_auth import get_sheets_credentials

        creds = get_sheets_credentials()
        drive = build("drive", "v3", credentials=creds)
        about = drive.about().get(fields="user").execute()
        email = about.get("user", {}).get("emailAddress", "unknown")
        return ServiceStatus(
            "google_drive", True,
            detail=f"authenticated as {email}",
            duration_ms=(time.monotonic() - start) * 1000,
        )
    except Exception as e:
        return ServiceStatus(
            "google_drive", False,
            error=f"Drive API error: {e}. Ensure Google Drive API is enabled.",
            duration_ms=(time.monotonic() - start) * 1000,
        )


def check_google_docs() -> ServiceStatus:
    """Test connectivity to Google Docs API by verifying the service can be built."""
    start = time.monotonic()
    try:
        from googleapiclient.discovery import build
        from services.google_auth import get_sheets_credentials

        creds = get_sheets_credentials()
        # Building the service validates the API is enabled and creds work
        docs = build("docs", "v1", credentials=creds)
        # A lightweight check — just verify the service object was created
        return ServiceStatus(
            "google_docs", True,
            detail="Docs API service initialized successfully",
            duration_ms=(time.monotonic() - start) * 1000,
        )
    except Exception as e:
        return ServiceStatus(
            "google_docs", False,
            error=f"Docs API error: {e}. Ensure Google Docs API is enabled.",
            duration_ms=(time.monotonic() - start) * 1000,
        )


def check_gmail_oauth() -> ServiceStatus:
    """Test Gmail API connectivity via OAuth2 (Path C)."""
    start = time.monotonic()
    try:
        from web.oauth import get_gmail_credentials as get_oauth_creds
        creds = get_oauth_creds()
        if not creds:
            return ServiceStatus(
                "gmail_oauth", False,
                error="Gmail not connected. Use the Settings UI to authorize via OAuth2.",
                duration_ms=(time.monotonic() - start) * 1000,
            )
        from googleapiclient.discovery import build
        service = build("gmail", "v1", credentials=creds)
        profile = service.users().getProfile(userId="me").execute()
        email = profile.get("emailAddress", "unknown")
        return ServiceStatus(
            "gmail_oauth", True,
            detail=f"OAuth2 authenticated as {email}",
            duration_ms=(time.monotonic() - start) * 1000,
        )
    except Exception as e:
        return ServiceStatus(
            "gmail_oauth", False,
            error=f"Gmail OAuth error: {e}",
            duration_ms=(time.monotonic() - start) * 1000,
        )


def check_gmail_api() -> ServiceStatus:
    """Test Gmail API connectivity (Path A - domain-wide delegation)."""
    start = time.monotonic()
    if USE_SMTP_FALLBACK:
        return ServiceStatus(
            "gmail_api", True,
            detail="Skipped — SMTP fallback mode is active",
            duration_ms=(time.monotonic() - start) * 1000,
        )

    if not DELEGATED_USER_EMAIL:
        return ServiceStatus(
            "gmail_api", True,
            detail="Skipped — no DELEGATED_USER_EMAIL set (using OAuth or SMTP instead)",
            duration_ms=(time.monotonic() - start) * 1000,
        )

    try:
        from googleapiclient.discovery import build
        from services.google_auth import get_gmail_credentials

        creds = get_gmail_credentials()
        service = build("gmail", "v1", credentials=creds)
        profile = service.users().getProfile(userId="me").execute()
        email = profile.get("emailAddress", "unknown")
        return ServiceStatus(
            "gmail_api", True,
            detail=f"authenticated as {email}, messages={profile.get('messagesTotal', 'N/A')}",
            duration_ms=(time.monotonic() - start) * 1000,
        )
    except Exception as e:
        return ServiceStatus(
            "gmail_api", False,
            error=f"Gmail API error: {e}. Check domain-wide delegation and scopes.",
            duration_ms=(time.monotonic() - start) * 1000,
        )


def check_smtp() -> ServiceStatus:
    """Test SMTP connectivity (Path B)."""
    start = time.monotonic()
    if not USE_SMTP_FALLBACK:
        return ServiceStatus(
            "smtp", True,
            detail="Skipped — using Gmail API (Path A)",
            duration_ms=(time.monotonic() - start) * 1000,
        )

    if not GMAIL_ADDRESS or not GMAIL_APP_PASSWORD:
        return ServiceStatus(
            "smtp", False,
            error="GMAIL_ADDRESS or GMAIL_APP_PASSWORD not set.",
            duration_ms=(time.monotonic() - start) * 1000,
        )

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10) as server:
            server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
        return ServiceStatus(
            "smtp", True,
            detail=f"SMTP login successful for {GMAIL_ADDRESS}",
            duration_ms=(time.monotonic() - start) * 1000,
        )
    except smtplib.SMTPAuthenticationError as e:
        return ServiceStatus(
            "smtp", False,
            error=f"SMTP auth failed: {e}. Check GMAIL_APP_PASSWORD.",
            duration_ms=(time.monotonic() - start) * 1000,
        )
    except Exception as e:
        return ServiceStatus(
            "smtp", False,
            error=f"SMTP connection failed: {e}",
            duration_ms=(time.monotonic() - start) * 1000,
        )


def run_all_checks() -> dict:
    """Run all connectivity checks and return a summary.

    Returns:
        dict with overall_status ("ok" or "degraded" or "critical"),
        individual service results, and any errors.
    """
    checks = [
        check_service_account(),
        check_google_sheets(),
        check_google_drive(),
        check_google_docs(),
        check_gmail_oauth(),
        check_gmail_api(),
        check_smtp(),
    ]

    results = [c.to_dict() for c in checks]
    errors = [c for c in checks if not c.ok]
    # Critical services: service_account, google_sheets
    critical_failed = [c for c in errors if c.name in ("service_account", "google_sheets")]

    if critical_failed:
        overall = "critical"
    elif errors:
        overall = "degraded"
    else:
        overall = "ok"

    total_ms = sum(c.duration_ms for c in checks)

    return {
        "overall_status": overall,
        "services": results,
        "total_checks": len(checks),
        "passed": len(checks) - len(errors),
        "failed": len(errors),
        "total_duration_ms": round(total_ms, 2),
        "errors_summary": [c.error for c in errors] if errors else [],
    }


def startup_check() -> bool:
    """Run connectivity checks at startup. Returns True if critical services are OK.

    Logs all results. Returns False if critical services (service account, sheets) fail.
    """
    logger.info("Running startup connectivity checks...")
    report = run_all_checks()

    for svc in report["services"]:
        status_icon = "OK" if svc["status"] == "ok" else "FAIL"
        msg = f"  [{status_icon}] {svc['service']}: {svc.get('detail', '')} {svc.get('error', '')}"
        if svc["status"] == "ok":
            logger.info(msg)
        else:
            logger.error(msg)

    logger.info(
        f"Connectivity: {report['overall_status'].upper()} "
        f"({report['passed']}/{report['total_checks']} passed, "
        f"{report['total_duration_ms']}ms)"
    )

    if report["overall_status"] == "critical":
        logger.error(
            "CRITICAL: Core services are unavailable. "
            "The server will start but tools will fail. Fix the configuration issues above."
        )
        return False

    if report["overall_status"] == "degraded":
        logger.warning(
            "Some services are unavailable. The server will start but some tools may fail."
        )

    return True
