"""Google Workspace tools: create spreadsheets, create docs, and query audit logs.

Workspace tools (4): create_spreadsheet, create_document, append_to_document, read_document.
Audit tools (2): get_audit_logs, confirm_delivery.
"""

import logging
import time
from typing import Optional

from services import docs_client
from services.audit_logger import (
    new_request_id, log_request_received, log_api_call,
    log_google_validated, log_result_delivered, log_delivery_confirmed,
    get_recent_logs, get_request_trace, ApiCallTimer,
)

logger = logging.getLogger(__name__)


def register_workspace_tools(mcp):
    """Register Google Workspace file tools and audit tools on the MCP server."""

    # ===================================================================
    # Google Sheets File Creation
    # ===================================================================

    @mcp.tool(
        annotations={
            "title": "Create New Spreadsheet",
            "readOnlyHint": False,
            "destructiveHint": False,
        }
    )
    def sheets_create_spreadsheet(
        title: str,
        sheet_names: Optional[list[str]] = None,
        share_with: Optional[str] = None,
    ) -> dict:
        """Create a brand new Google Sheets file (not a tab — a whole new spreadsheet).

        Args:
            title: Title for the new spreadsheet.
            sheet_names: Optional list of tab names to create (default: ["Sheet1"]).
            share_with: Optional email address to share the new spreadsheet with (as editor).
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "sheets_create_spreadsheet", f"title={title}")
        try:
            with ApiCallTimer(req_id, "sheets_create_spreadsheet", "sheets_api", f"create '{title}'"):
                result = docs_client.create_spreadsheet(title, sheet_names, share_with)
            log_google_validated(req_id, "sheets_create_spreadsheet", "sheets_api",
                                f"id={result['spreadsheet_id']}")
            if share_with:
                log_api_call(req_id, "sheets_create_spreadsheet", "drive_api",
                             detail=f"shared with {share_with}", status="ok")
            log_result_delivered(req_id, "sheets_create_spreadsheet",
                                detail=f"created {result['spreadsheet_id']}",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            result["message"] = f"Spreadsheet '{title}' created successfully."
            result["_audit"] = {"request_id": req_id}
            return result
        except Exception as e:
            logger.exception("Error creating spreadsheet")
            log_result_delivered(req_id, "sheets_create_spreadsheet", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to create spreadsheet: {e}", "_audit": {"request_id": req_id}}

    # ===================================================================
    # Google Docs
    # ===================================================================

    @mcp.tool(
        annotations={
            "title": "Create Google Doc",
            "readOnlyHint": False,
            "destructiveHint": False,
        }
    )
    def docs_create_document(
        title: str,
        body_text: Optional[str] = None,
        share_with: Optional[str] = None,
    ) -> dict:
        """Create a new Google Doc, optionally with initial text content.

        Args:
            title: Document title.
            body_text: Optional initial plain text to insert into the document.
            share_with: Optional email address to share the document with (as editor).
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "docs_create_document", f"title={title}")
        try:
            with ApiCallTimer(req_id, "docs_create_document", "docs_api", f"create '{title}'"):
                result = docs_client.create_document(title, body_text, share_with)
            log_google_validated(req_id, "docs_create_document", "docs_api",
                                f"id={result['document_id']}")
            if share_with:
                log_api_call(req_id, "docs_create_document", "drive_api",
                             detail=f"shared with {share_with}", status="ok")
            log_result_delivered(req_id, "docs_create_document",
                                detail=f"created {result['document_id']}",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            result["message"] = f"Document '{title}' created successfully."
            result["_audit"] = {"request_id": req_id}
            return result
        except Exception as e:
            logger.exception("Error creating document")
            log_result_delivered(req_id, "docs_create_document", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to create document: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Append to Google Doc",
            "readOnlyHint": False,
            "destructiveHint": False,
        }
    )
    def docs_append_text(
        document_id: str,
        text: str,
    ) -> dict:
        """Append text to the end of an existing Google Doc.

        Args:
            document_id: The Google Doc document ID.
            text: Text to append at the end of the document.
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "docs_append_text", f"doc={document_id}")
        try:
            with ApiCallTimer(req_id, "docs_append_text", "docs_api", f"append to {document_id}"):
                result = docs_client.append_to_document(document_id, text)
            log_google_validated(req_id, "docs_append_text", "docs_api", "text appended")
            log_result_delivered(req_id, "docs_append_text", detail="text appended",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            result["message"] = "Text appended to document."
            result["_audit"] = {"request_id": req_id}
            return result
        except Exception as e:
            logger.exception("Error appending to document")
            log_result_delivered(req_id, "docs_append_text", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to append to document: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Read Google Doc",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def docs_read_document(
        document_id: str,
    ) -> dict:
        """Read the full text content of a Google Doc.

        Args:
            document_id: The Google Doc document ID.
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "docs_read_document", f"doc={document_id}")
        try:
            with ApiCallTimer(req_id, "docs_read_document", "docs_api", f"read {document_id}"):
                result = docs_client.read_document(document_id)
            log_google_validated(req_id, "docs_read_document", "docs_api",
                                f"title={result.get('title', 'N/A')}")
            log_result_delivered(req_id, "docs_read_document", detail="document read",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            result["_audit"] = {"request_id": req_id}
            return result
        except Exception as e:
            logger.exception("Error reading document")
            log_result_delivered(req_id, "docs_read_document", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to read document: {e}", "_audit": {"request_id": req_id}}

    # ===================================================================
    # Audit Log Tools
    # ===================================================================

    @mcp.tool(
        annotations={
            "title": "Get Audit Logs",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def audit_get_logs(
        limit: int = 50,
        tool_name: Optional[str] = None,
        stage: Optional[str] = None,
        request_id: Optional[str] = None,
        errors_only: bool = False,
    ) -> dict:
        """Query the server's audit log. Shows request lifecycle tracking for all tool calls.

        Every tool call is tracked through 5 stages:
        1. REQUEST_RECEIVED — incoming tool invocation
        2. API_CALL — each Google API / SMTP call
        3. GOOGLE_VALIDATED — action confirmed on Google side
        4. RESULT_DELIVERED — response sent back to chat agent
        5. DELIVERY_CONFIRMED — (optional) chat agent acknowledged receipt

        Args:
            limit: Maximum number of log entries to return (default 50).
            tool_name: Filter by tool name (e.g. "crm_add_contact", "gmail_send_email").
            stage: Filter by stage (e.g. "API_CALL", "GOOGLE_VALIDATED").
            request_id: Filter by request ID or prefix (first 8 chars is enough).
            errors_only: If true, only return entries that have errors.
        """
        entries = get_recent_logs(
            limit=limit,
            tool_name=tool_name,
            stage=stage,
            request_id=request_id,
            errors_only=errors_only,
        )
        return {
            "entries": entries,
            "count": len(entries),
            "filters": {
                "tool_name": tool_name,
                "stage": stage,
                "request_id": request_id,
                "errors_only": errors_only,
            },
        }

    @mcp.tool(
        annotations={
            "title": "Trace Request",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def audit_trace_request(
        request_id: str,
    ) -> dict:
        """Get the full lifecycle trace of a specific request by its ID.

        Shows all stages (received, API calls, validation, delivery) for one tool invocation.
        The request_id is returned in the _audit field of every tool response.

        Args:
            request_id: The request ID (full or prefix, at least 8 characters).
        """
        entries = get_request_trace(request_id)
        return {
            "request_id": request_id,
            "entries": entries,
            "count": len(entries),
        }

    @mcp.tool(
        annotations={
            "title": "Confirm Delivery",
            "readOnlyHint": False,
            "destructiveHint": False,
        }
    )
    def audit_confirm_delivery(
        request_id: str,
    ) -> dict:
        """Confirm that the chat agent received and processed a tool result.

        Call this after receiving a tool result to complete the audit trail.
        The request_id is found in the _audit field of every tool response.

        Args:
            request_id: The request ID from the _audit field of the tool response.
        """
        # Determine the tool name from the trace
        entries = get_request_trace(request_id)
        tool_name = "unknown"
        if entries:
            tool_name = entries[0].get("tool_name", "unknown")

        log_delivery_confirmed(request_id, tool_name)
        return {
            "request_id": request_id,
            "tool_name": tool_name,
            "status": "delivery_confirmed",
            "message": f"Delivery of {tool_name} result confirmed.",
        }
