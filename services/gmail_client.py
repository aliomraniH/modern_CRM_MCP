"""Gmail API and SMTP client wrapper.

Path A (Google Workspace): Uses the Gmail API with domain-wide delegation
to send, read, and search emails on behalf of the delegated user.

Path B (Personal Gmail): Uses SMTP with an App Password for sending.
Reading/searching may not work without delegation — errors are handled
gracefully with informative messages.
"""

import base64
import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config import (
    USE_SMTP_FALLBACK,
    GMAIL_ADDRESS,
    GMAIL_APP_PASSWORD,
    DELEGATED_USER_EMAIL,
)
from services.google_auth import get_gmail_credentials

logger = logging.getLogger(__name__)

_gmail_service = None


def _get_gmail_service():
    """Build and cache the Gmail API service."""
    global _gmail_service
    if _gmail_service is None:
        creds = get_gmail_credentials()
        _gmail_service = build("gmail", "v1", credentials=creds)
        logger.info("Gmail API service created")
    return _gmail_service


# ---------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------

def _build_mime_message(
    to: str,
    subject: str,
    body: str,
    is_html: bool = False,
    cc: Optional[str] = None,
    bcc: Optional[str] = None,
    from_address: Optional[str] = None,
    in_reply_to: Optional[str] = None,
    references: Optional[str] = None,
    thread_subject: Optional[str] = None,
) -> MIMEMultipart:
    """Build a MIME message for sending."""
    msg = MIMEMultipart("alternative")
    msg["To"] = to
    msg["Subject"] = thread_subject or subject

    if from_address:
        msg["From"] = from_address
    if cc:
        msg["Cc"] = cc
    if bcc:
        msg["Bcc"] = bcc
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = references or in_reply_to

    subtype = "html" if is_html else "plain"
    msg.attach(MIMEText(body, subtype))
    return msg


def send_email_api(
    to: str,
    subject: str,
    body: str,
    is_html: bool = False,
    cc: Optional[str] = None,
    bcc: Optional[str] = None,
) -> dict:
    """Send an email via the Gmail API (Path A)."""
    service = _get_gmail_service()
    from_addr = DELEGATED_USER_EMAIL or "me"

    msg = _build_mime_message(to, subject, body, is_html, cc, bcc, from_addr)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")

    result = service.users().messages().send(
        userId="me", body={"raw": raw}
    ).execute()

    logger.info(f"Email sent via API: {result.get('id')}")
    return {"message_id": result.get("id", ""), "status": "sent"}


def send_email_smtp(
    to: str,
    subject: str,
    body: str,
    is_html: bool = False,
    cc: Optional[str] = None,
    bcc: Optional[str] = None,
) -> dict:
    """Send an email via SMTP with App Password (Path B)."""
    if not GMAIL_ADDRESS or not GMAIL_APP_PASSWORD:
        raise RuntimeError(
            "SMTP fallback requires GMAIL_ADDRESS and GMAIL_APP_PASSWORD. "
            "Set them in Replit Secrets."
        )

    msg = _build_mime_message(to, subject, body, is_html, cc, bcc, GMAIL_ADDRESS)

    recipients = [to]
    if cc:
        recipients.extend(addr.strip() for addr in cc.split(","))
    if bcc:
        recipients.extend(addr.strip() for addr in bcc.split(","))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
        server.send_message(msg, from_addr=GMAIL_ADDRESS, to_addrs=recipients)

    logger.info(f"Email sent via SMTP to: {to}")
    return {"message_id": "smtp-sent", "status": "sent"}


def send_email(
    to: str,
    subject: str,
    body: str,
    is_html: bool = False,
    cc: Optional[str] = None,
    bcc: Optional[str] = None,
) -> dict:
    """Send an email using the configured path (API or SMTP)."""
    if USE_SMTP_FALLBACK:
        return send_email_smtp(to, subject, body, is_html, cc, bcc)
    return send_email_api(to, subject, body, is_html, cc, bcc)


# ---------------------------------------------------------------------------
# Replying
# ---------------------------------------------------------------------------

def send_reply(message_id: str, body: str, is_html: bool = False) -> dict:
    """Reply to an existing email thread.

    For SMTP fallback, this still sends via SMTP but includes In-Reply-To
    headers. For API path, it uses the Gmail API with threadId.
    """
    # First, get the original message to extract headers
    original = get_email(message_id)
    to = original.get("from_address", "")
    subject = original.get("subject", "")
    thread_id = original.get("thread_id", "")

    if not subject.lower().startswith("re:"):
        subject = f"Re: {subject}"

    if USE_SMTP_FALLBACK:
        msg = _build_mime_message(
            to=to,
            subject=subject,
            body=body,
            is_html=is_html,
            from_address=GMAIL_ADDRESS,
            in_reply_to=message_id,
            references=message_id,
            thread_subject=subject,
        )
        recipients = [to]
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
            server.send_message(msg, from_addr=GMAIL_ADDRESS, to_addrs=recipients)
        logger.info(f"Reply sent via SMTP to: {to}")
        return {"message_id": "smtp-reply-sent", "status": "sent"}

    # Gmail API reply
    service = _get_gmail_service()
    from_addr = DELEGATED_USER_EMAIL or "me"
    msg = _build_mime_message(
        to=to,
        subject=subject,
        body=body,
        is_html=is_html,
        from_address=from_addr,
        in_reply_to=message_id,
        references=message_id,
        thread_subject=subject,
    )
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")

    result = service.users().messages().send(
        userId="me",
        body={"raw": raw, "threadId": thread_id},
    ).execute()

    logger.info(f"Reply sent via API: {result.get('id')}")
    return {"message_id": result.get("id", ""), "status": "sent"}


# ---------------------------------------------------------------------------
# Drafts
# ---------------------------------------------------------------------------

def create_draft(
    to: str,
    subject: str,
    body: str,
    is_html: bool = False,
) -> dict:
    """Create a draft email without sending it (Gmail API only)."""
    if USE_SMTP_FALLBACK:
        raise RuntimeError(
            "Draft creation requires the Gmail API (Path A). "
            "SMTP fallback only supports sending. "
            "Set USE_SMTP_FALLBACK=false and configure domain-wide delegation."
        )

    service = _get_gmail_service()
    from_addr = DELEGATED_USER_EMAIL or "me"
    msg = _build_mime_message(to, subject, body, is_html, from_address=from_addr)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")

    result = service.users().drafts().create(
        userId="me",
        body={"message": {"raw": raw}},
    ).execute()

    logger.info(f"Draft created: {result.get('id')}")
    return {"draft_id": result.get("id", ""), "status": "draft_created"}


# ---------------------------------------------------------------------------
# Reading / Searching
# ---------------------------------------------------------------------------

def _parse_headers(headers: list[dict]) -> dict:
    """Extract common headers from a Gmail message's header list."""
    result = {}
    for h in headers:
        name = h.get("name", "").lower()
        if name in ("from", "to", "cc", "bcc", "subject", "date"):
            result[name] = h.get("value", "")
    return result


def _get_body_parts(payload: dict) -> tuple[str, str]:
    """Recursively extract text/plain and text/html bodies from a message payload."""
    text_body = ""
    html_body = ""

    mime_type = payload.get("mimeType", "")
    body_data = payload.get("body", {}).get("data", "")

    if mime_type == "text/plain" and body_data:
        text_body = base64.urlsafe_b64decode(body_data).decode("utf-8", errors="replace")
    elif mime_type == "text/html" and body_data:
        html_body = base64.urlsafe_b64decode(body_data).decode("utf-8", errors="replace")

    for part in payload.get("parts", []):
        t, h = _get_body_parts(part)
        if t:
            text_body = text_body or t
        if h:
            html_body = html_body or h

    return text_body, html_body


def _get_attachment_names(payload: dict) -> list[str]:
    """Extract attachment filenames from a message payload."""
    names = []
    for part in payload.get("parts", []):
        filename = part.get("filename", "")
        if filename:
            names.append(filename)
        names.extend(_get_attachment_names(part))
    return names


def search_emails(query: str, max_results: int = 10) -> list[dict]:
    """Search emails using Gmail search syntax."""
    try:
        service = _get_gmail_service()
        result = service.users().messages().list(
            userId="me", q=query, maxResults=max_results
        ).execute()

        messages = result.get("messages", [])
        if not messages:
            return []

        summaries = []
        for msg_ref in messages:
            msg = service.users().messages().get(
                userId="me",
                id=msg_ref["id"],
                format="metadata",
                metadataHeaders=["From", "To", "Subject", "Date"],
            ).execute()

            headers = _parse_headers(msg.get("payload", {}).get("headers", []))
            summaries.append({
                "message_id": msg.get("id", ""),
                "thread_id": msg.get("threadId", ""),
                "from_address": headers.get("from", ""),
                "to_address": headers.get("to", ""),
                "subject": headers.get("subject", ""),
                "date": headers.get("date", ""),
                "snippet": msg.get("snippet", ""),
            })

        return summaries

    except HttpError as e:
        if e.resp.status == 403:
            raise RuntimeError(
                "Gmail API access denied. If using a personal Gmail account, "
                "the Gmail API requires domain-wide delegation on a Google Workspace account. "
                "For personal Gmail, only SMTP sending is supported (set USE_SMTP_FALLBACK=true). "
                f"Details: {e}"
            )
        raise


def get_email(message_id: str) -> dict:
    """Get full email content by message ID."""
    try:
        service = _get_gmail_service()
        msg = service.users().messages().get(
            userId="me", id=message_id, format="full"
        ).execute()

        payload = msg.get("payload", {})
        headers = _parse_headers(payload.get("headers", []))
        text_body, html_body = _get_body_parts(payload)
        attachment_names = _get_attachment_names(payload)

        return {
            "message_id": msg.get("id", ""),
            "thread_id": msg.get("threadId", ""),
            "from_address": headers.get("from", ""),
            "to_address": headers.get("to", ""),
            "cc": headers.get("cc", ""),
            "bcc": headers.get("bcc", ""),
            "subject": headers.get("subject", ""),
            "date": headers.get("date", ""),
            "body_text": text_body,
            "body_html": html_body,
            "attachment_names": attachment_names,
        }

    except HttpError as e:
        if e.resp.status == 403:
            raise RuntimeError(
                "Gmail API access denied. Check domain-wide delegation configuration. "
                f"Details: {e}"
            )
        if e.resp.status == 404:
            raise ValueError(
                f"Email with message ID '{message_id}' not found. "
                "Use gmail_search_emails to find valid message IDs."
            )
        raise
