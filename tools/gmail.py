"""Gmail tools and CRM workflow tools for the MCP server.

5 Gmail tools: send_email, search_emails, get_email, send_reply, draft_email.
2 CRM workflow tools: log_email_to_contact, get_contact_with_emails.

All tools are wrapped with audit logging.
"""

import logging
import time
from typing import Optional

from services import gmail_client, sheets_client
from services.audit_logger import (
    new_request_id, log_request_received, log_api_call,
    log_google_validated, log_result_delivered, ApiCallTimer,
)

logger = logging.getLogger(__name__)


def register_gmail_tools(mcp):
    """Register all Gmail and CRM workflow tools on the MCP server."""

    # -----------------------------------------------------------------------
    # Gmail tools
    # -----------------------------------------------------------------------

    @mcp.tool(
        annotations={
            "title": "Send Email",
            "readOnlyHint": False,
            "destructiveHint": False,
        }
    )
    def gmail_send_email(
        to: str,
        subject: str,
        body: str,
        is_html: bool = False,
        cc: Optional[str] = None,
        bcc: Optional[str] = None,
    ) -> dict:
        """Send an email from the connected Gmail account. Supports plain text and HTML.

        Uses Gmail API (Path A, Workspace) or SMTP (Path B, personal Gmail) based on config.

        Args:
            to: Recipient email address.
            subject: Email subject line.
            body: Email body content.
            is_html: Set to true if body contains HTML (default: false, plain text).
            cc: CC recipients (comma-separated email addresses, optional).
            bcc: BCC recipients (comma-separated email addresses, optional).
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "gmail_send_email", f"to={to} subject={subject}")
        try:
            from config import USE_SMTP_FALLBACK
            svc = "smtp" if USE_SMTP_FALLBACK else "gmail_api"
            with ApiCallTimer(req_id, "gmail_send_email", svc, f"send to {to}"):
                result = gmail_client.send_email(
                    to=to, subject=subject, body=body,
                    is_html=is_html, cc=cc, bcc=bcc,
                )
            log_google_validated(req_id, "gmail_send_email", svc,
                                f"message_id={result.get('message_id', 'N/A')}")
            log_result_delivered(req_id, "gmail_send_email", detail=f"sent to {to}",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {
                "message_id": result.get("message_id", ""),
                "status": result.get("status", "sent"),
                "message": f"Email sent to {to}.",
                "_audit": {"request_id": req_id},
            }
        except Exception as e:
            logger.exception("Error sending email")
            log_result_delivered(req_id, "gmail_send_email", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to send email: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Search Emails",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def gmail_search_emails(
        query: str,
        max_results: int = 10,
    ) -> dict:
        """Search emails using Gmail search syntax (e.g., 'from:john subject:invoice').

        Args:
            query: Gmail search query (same syntax as the Gmail search box).
            max_results: Maximum number of emails to return (default 10).
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "gmail_search_emails", f"query={query} max={max_results}")
        try:
            with ApiCallTimer(req_id, "gmail_search_emails", "gmail_api", f"search: {query}"):
                results = gmail_client.search_emails(query, max_results=max_results)
            log_google_validated(req_id, "gmail_search_emails", "gmail_api", f"{len(results)} results")
            log_result_delivered(req_id, "gmail_search_emails", detail=f"{len(results)} emails",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"emails": results, "count": len(results), "query": query,
                    "_audit": {"request_id": req_id}}
        except Exception as e:
            logger.exception("Error searching emails")
            log_result_delivered(req_id, "gmail_search_emails", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to search emails: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Get Email",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def gmail_get_email(
        message_id: str,
    ) -> dict:
        """Get full email content by message ID.

        Args:
            message_id: The Gmail message ID (obtained from gmail_search_emails).
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "gmail_get_email", f"id={message_id}")
        try:
            with ApiCallTimer(req_id, "gmail_get_email", "gmail_api", f"get {message_id}"):
                email_data = gmail_client.get_email(message_id)
            log_google_validated(req_id, "gmail_get_email", "gmail_api",
                                f"subject={email_data.get('subject', 'N/A')}")
            log_result_delivered(req_id, "gmail_get_email", detail="email retrieved",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"email": email_data, "_audit": {"request_id": req_id}}
        except ValueError as e:
            log_result_delivered(req_id, "gmail_get_email", status="not_found", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": str(e), "_audit": {"request_id": req_id}}
        except Exception as e:
            logger.exception("Error getting email")
            log_result_delivered(req_id, "gmail_get_email", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to get email: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Reply to Email",
            "readOnlyHint": False,
            "destructiveHint": False,
        }
    )
    def gmail_send_reply(
        message_id: str,
        body: str,
        is_html: bool = False,
    ) -> dict:
        """Reply to an existing email thread.

        Args:
            message_id: The Gmail message ID of the email to reply to.
            body: Reply body content.
            is_html: Set to true if body contains HTML (default: false).
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "gmail_send_reply", f"reply_to={message_id}")
        try:
            from config import USE_SMTP_FALLBACK
            svc = "smtp" if USE_SMTP_FALLBACK else "gmail_api"
            with ApiCallTimer(req_id, "gmail_send_reply", svc, f"reply to {message_id}"):
                result = gmail_client.send_reply(
                    message_id=message_id, body=body, is_html=is_html,
                )
            log_google_validated(req_id, "gmail_send_reply", svc,
                                f"reply_message_id={result.get('message_id', 'N/A')}")
            log_result_delivered(req_id, "gmail_send_reply", detail="reply sent",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {
                "message_id": result.get("message_id", ""),
                "status": result.get("status", "sent"),
                "message": "Reply sent.",
                "_audit": {"request_id": req_id},
            }
        except Exception as e:
            logger.exception("Error sending reply")
            log_result_delivered(req_id, "gmail_send_reply", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to send reply: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Draft Email",
            "readOnlyHint": False,
            "destructiveHint": False,
        }
    )
    def gmail_draft_email(
        to: str,
        subject: str,
        body: str,
        is_html: bool = False,
    ) -> dict:
        """Create a draft email without sending it. Requires Gmail API (Path A).

        Args:
            to: Recipient email address.
            subject: Email subject line.
            body: Email body content.
            is_html: Set to true if body contains HTML (default: false).
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "gmail_draft_email", f"to={to} subject={subject}")
        try:
            with ApiCallTimer(req_id, "gmail_draft_email", "gmail_api", f"draft for {to}"):
                result = gmail_client.create_draft(
                    to=to, subject=subject, body=body, is_html=is_html,
                )
            log_google_validated(req_id, "gmail_draft_email", "gmail_api",
                                f"draft_id={result.get('draft_id', 'N/A')}")
            log_result_delivered(req_id, "gmail_draft_email", detail=f"draft created for {to}",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {
                "draft_id": result.get("draft_id", ""),
                "status": result.get("status", "draft_created"),
                "message": f"Draft created for {to}.",
                "_audit": {"request_id": req_id},
            }
        except Exception as e:
            logger.exception("Error creating draft")
            log_result_delivered(req_id, "gmail_draft_email", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to create draft: {e}", "_audit": {"request_id": req_id}}

    # -----------------------------------------------------------------------
    # CRM Workflow tools
    # -----------------------------------------------------------------------

    @mcp.tool(
        annotations={
            "title": "Log Email to Contact",
            "readOnlyHint": False,
            "destructiveHint": False,
        }
    )
    def crm_log_email_to_contact(
        email: str,
        subject: str,
        direction: str,
        summary: Optional[str] = None,
    ) -> dict:
        """After sending an email, log it as an interaction note on the contact's record.

        Args:
            email: Contact's email address.
            subject: Email subject line.
            direction: "sent" or "received".
            summary: Optional brief summary of the email content.
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "crm_log_email_to_contact", f"email={email} dir={direction}")
        try:
            if direction not in ("sent", "received"):
                log_result_delivered(req_id, "crm_log_email_to_contact", status="error",
                                    error="invalid direction")
                return {"error": "direction must be 'sent' or 'received'.",
                        "_audit": {"request_id": req_id}}

            with ApiCallTimer(req_id, "crm_log_email_to_contact", "sheets", "find_contact"):
                contact = sheets_client.get_contact_by_email(email)
            if contact is None:
                log_result_delivered(req_id, "crm_log_email_to_contact", status="not_found")
                return {
                    "error": f"Contact with email '{email}' not found. "
                             f"Use crm_add_contact to create the contact first, "
                             f"or use crm_search_contacts to find the right email.",
                    "_audit": {"request_id": req_id},
                }

            note_text = f"Email {direction}: \"{subject}\""
            if summary:
                note_text += f" — {summary}"

            with ApiCallTimer(req_id, "crm_log_email_to_contact", "sheets", "append_note"):
                updated_notes = sheets_client.append_note(contact["row_number"], note_text)
            log_google_validated(req_id, "crm_log_email_to_contact", "sheets",
                                f"logged to row {contact['row_number']}")
            log_result_delivered(req_id, "crm_log_email_to_contact", detail="email logged",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {
                "email": email,
                "notes": updated_notes,
                "message": f"Email interaction logged for {contact['first_name']} {contact['last_name']}.",
                "_audit": {"request_id": req_id},
            }
        except Exception as e:
            logger.exception("Error logging email to contact")
            log_result_delivered(req_id, "crm_log_email_to_contact", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to log email to contact: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Get Contact with Emails",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def crm_get_contact_with_emails(
        email: str,
        email_limit: int = 5,
    ) -> dict:
        """Get a contact's full profile including recent email history with them.

        Args:
            email: Contact's email address.
            email_limit: Maximum number of recent emails to include (default 5).
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "crm_get_contact_with_emails", f"email={email} limit={email_limit}")
        try:
            with ApiCallTimer(req_id, "crm_get_contact_with_emails", "sheets", "find_contact"):
                contact = sheets_client.get_contact_by_email(email)
            if contact is None:
                log_result_delivered(req_id, "crm_get_contact_with_emails", status="not_found")
                return {
                    "error": f"Contact with email '{email}' not found. "
                             f"Use crm_search_contacts to find the right email.",
                    "_audit": {"request_id": req_id},
                }

            recent_emails = []
            try:
                with ApiCallTimer(req_id, "crm_get_contact_with_emails", "gmail_api",
                                  f"search emails for {email}"):
                    results = gmail_client.search_emails(
                        query=f"from:{email} OR to:{email}",
                        max_results=email_limit,
                    )
                recent_emails = results
            except Exception as email_err:
                logger.warning(f"Could not fetch emails for {email}: {email_err}")
                log_api_call(req_id, "crm_get_contact_with_emails", "gmail_api",
                             detail="email fetch failed", status="error", error=str(email_err))
                recent_emails = [{"note": f"Email fetch unavailable: {email_err}"}]

            log_google_validated(req_id, "crm_get_contact_with_emails", "sheets+gmail",
                                f"contact + {len(recent_emails)} emails")
            log_result_delivered(req_id, "crm_get_contact_with_emails",
                                detail=f"contact + {len(recent_emails)} emails",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {
                "contact": contact,
                "recent_emails": recent_emails,
                "email_count": len(recent_emails),
                "_audit": {"request_id": req_id},
            }
        except Exception as e:
            logger.exception("Error getting contact with emails")
            log_result_delivered(req_id, "crm_get_contact_with_emails", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to get contact with emails: {e}", "_audit": {"request_id": req_id}}
