"""Gmail tools and CRM workflow tools for the MCP server.

5 Gmail tools: send_email, search_emails, get_email, send_reply, draft_email.
2 CRM workflow tools: log_email_to_contact, get_contact_with_emails.
"""

import logging
from typing import Optional

from services import gmail_client, sheets_client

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
        logger.info(f"gmail_send_email: to={to}, subject={subject}")
        try:
            result = gmail_client.send_email(
                to=to, subject=subject, body=body,
                is_html=is_html, cc=cc, bcc=bcc,
            )
            return {
                "message_id": result.get("message_id", ""),
                "status": result.get("status", "sent"),
                "message": f"Email sent to {to}.",
            }
        except Exception as e:
            logger.exception("Error sending email")
            return {"error": f"Failed to send email: {e}"}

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
        logger.info(f"gmail_search_emails: query={query}, max_results={max_results}")
        try:
            results = gmail_client.search_emails(query, max_results=max_results)
            return {"emails": results, "count": len(results), "query": query}
        except Exception as e:
            logger.exception("Error searching emails")
            return {"error": f"Failed to search emails: {e}"}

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
        logger.info(f"gmail_get_email: message_id={message_id}")
        try:
            email = gmail_client.get_email(message_id)
            return {"email": email}
        except ValueError as e:
            return {"error": str(e)}
        except Exception as e:
            logger.exception("Error getting email")
            return {"error": f"Failed to get email: {e}"}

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
        logger.info(f"gmail_send_reply: message_id={message_id}")
        try:
            result = gmail_client.send_reply(
                message_id=message_id, body=body, is_html=is_html,
            )
            return {
                "message_id": result.get("message_id", ""),
                "status": result.get("status", "sent"),
                "message": "Reply sent.",
            }
        except Exception as e:
            logger.exception("Error sending reply")
            return {"error": f"Failed to send reply: {e}"}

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
        logger.info(f"gmail_draft_email: to={to}, subject={subject}")
        try:
            result = gmail_client.create_draft(
                to=to, subject=subject, body=body, is_html=is_html,
            )
            return {
                "draft_id": result.get("draft_id", ""),
                "status": result.get("status", "draft_created"),
                "message": f"Draft created for {to}.",
            }
        except Exception as e:
            logger.exception("Error creating draft")
            return {"error": f"Failed to create draft: {e}"}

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
        logger.info(f"crm_log_email_to_contact: email={email}, direction={direction}")
        try:
            if direction not in ("sent", "received"):
                return {"error": "direction must be 'sent' or 'received'."}

            contact = sheets_client.get_contact_by_email(email)
            if contact is None:
                return {
                    "error": f"Contact with email '{email}' not found. "
                             f"Use crm_add_contact to create the contact first, "
                             f"or use crm_search_contacts to find the right email."
                }

            note_text = f"Email {direction}: \"{subject}\""
            if summary:
                note_text += f" — {summary}"

            updated_notes = sheets_client.append_note(contact["row_number"], note_text)
            return {
                "email": email,
                "notes": updated_notes,
                "message": f"Email interaction logged for {contact['first_name']} {contact['last_name']}.",
            }
        except Exception as e:
            logger.exception("Error logging email to contact")
            return {"error": f"Failed to log email to contact: {e}"}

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
        logger.info(f"crm_get_contact_with_emails: email={email}, email_limit={email_limit}")
        try:
            # Get the contact record
            contact = sheets_client.get_contact_by_email(email)
            if contact is None:
                return {
                    "error": f"Contact with email '{email}' not found. "
                             f"Use crm_search_contacts to find the right email."
                }

            # Try to get recent emails with this contact
            recent_emails = []
            try:
                results = gmail_client.search_emails(
                    query=f"from:{email} OR to:{email}",
                    max_results=email_limit,
                )
                recent_emails = results
            except Exception as email_err:
                logger.warning(f"Could not fetch emails for {email}: {email_err}")
                recent_emails = [{"note": f"Email fetch unavailable: {email_err}"}]

            return {
                "contact": contact,
                "recent_emails": recent_emails,
                "email_count": len(recent_emails),
            }
        except Exception as e:
            logger.exception("Error getting contact with emails")
            return {"error": f"Failed to get contact with emails: {e}"}
