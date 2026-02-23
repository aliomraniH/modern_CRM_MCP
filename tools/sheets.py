"""Google Sheets CRM tools + generic sheet tools for the MCP server.

CRM tools (7): list, get, add, update, delete, search, add_note.
Sheet tools (7): read_range, write_range, append_rows, read_all, list_tabs, create_tab, delete_tab.

All tools are wrapped with audit logging that tracks:
  REQUEST_RECEIVED → API_CALL → GOOGLE_VALIDATED → RESULT_DELIVERED
"""

import logging
import time
from typing import Optional

from services import sheets_client
from services.audit_logger import (
    new_request_id, log_request_received, log_api_call,
    log_google_validated, log_result_delivered, ApiCallTimer,
)
from models.contact import ContactStatus

logger = logging.getLogger(__name__)


def register_sheets_tools(mcp):
    """Register all Google Sheets CRM tools and generic sheet tools on the MCP server."""

    # ===================================================================
    # CRM Contact Tools
    # ===================================================================

    @mcp.tool(
        annotations={
            "title": "List CRM Contacts",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def crm_list_contacts(
        filter_field: Optional[str] = None,
        filter_value: Optional[str] = None,
        limit: int = 50,
    ) -> dict:
        """List all contacts from the CRM spreadsheet. Supports optional filtering by any field.

        Args:
            filter_field: Field name to filter on (e.g., "status", "company", "role").
                          Valid fields: first_name, last_name, email, phone, company, role, status, notes.
            filter_value: Value to filter for (case-insensitive partial match).
            limit: Maximum number of contacts to return (default 50).
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "crm_list_contacts", f"filter={filter_field}:{filter_value} limit={limit}")
        try:
            with ApiCallTimer(req_id, "crm_list_contacts", "sheets", "list_contacts"):
                contacts = sheets_client.list_contacts(
                    filter_field=filter_field,
                    filter_value=filter_value,
                    limit=limit,
                )
            log_google_validated(req_id, "crm_list_contacts", "sheets", f"returned {len(contacts)} contacts")
            result = {"contacts": contacts, "count": len(contacts), "_audit": {"request_id": req_id}}
            log_result_delivered(req_id, "crm_list_contacts", detail=f"{len(contacts)} contacts",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return result
        except ValueError as e:
            log_result_delivered(req_id, "crm_list_contacts", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": str(e), "_audit": {"request_id": req_id}}
        except Exception as e:
            logger.exception("Error listing contacts")
            log_result_delivered(req_id, "crm_list_contacts", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to list contacts: {e}. Check that the spreadsheet is shared with the service account.",
                    "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Get CRM Contact",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def crm_get_contact(
        email: Optional[str] = None,
        row_number: Optional[int] = None,
    ) -> dict:
        """Get a single contact by row number or by searching a unique field like email.

        Args:
            email: Contact's email address to look up.
            row_number: Row number in the spreadsheet (2 = first data row).
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "crm_get_contact", f"email={email} row={row_number}")
        try:
            if not email and not row_number:
                log_result_delivered(req_id, "crm_get_contact", status="error", error="missing identifier")
                return {"error": "Provide either 'email' or 'row_number' to identify the contact.",
                        "_audit": {"request_id": req_id}}

            with ApiCallTimer(req_id, "crm_get_contact", "sheets", "get_contact"):
                contact = None
                if email:
                    contact = sheets_client.get_contact_by_email(email)
                elif row_number:
                    contact = sheets_client.get_contact_by_row(row_number)

            if contact is None:
                log_result_delivered(req_id, "crm_get_contact", status="not_found",
                                    duration_ms=(time.monotonic() - t_start) * 1000)
                return {"error": "Contact not found. Use crm_search_contacts to find the right email or row number.",
                        "_audit": {"request_id": req_id}}

            log_google_validated(req_id, "crm_get_contact", "sheets", f"found row {contact['row_number']}")
            log_result_delivered(req_id, "crm_get_contact", detail=f"row {contact['row_number']}",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"contact": contact, "_audit": {"request_id": req_id}}
        except Exception as e:
            logger.exception("Error getting contact")
            log_result_delivered(req_id, "crm_get_contact", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to get contact: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Add CRM Contact",
            "readOnlyHint": False,
            "destructiveHint": False,
        }
    )
    def crm_add_contact(
        first_name: str,
        last_name: str,
        email: str,
        phone: Optional[str] = None,
        company: Optional[str] = None,
        role: Optional[str] = None,
        status: Optional[str] = "lead",
        notes: Optional[str] = None,
    ) -> dict:
        """Add a new contact to the CRM spreadsheet.

        Args:
            first_name: Contact's first name.
            last_name: Contact's last name.
            email: Contact's email address.
            phone: Phone number (optional).
            company: Company name (optional).
            role: Job title or role (optional).
            status: Contact status — one of: lead, prospect, customer, churned (default: lead).
            notes: Initial notes (optional).
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "crm_add_contact", f"{first_name} {last_name} <{email}>")
        try:
            if status:
                valid_statuses = [s.value for s in ContactStatus]
                if status not in valid_statuses:
                    log_result_delivered(req_id, "crm_add_contact", status="error",
                                        error=f"invalid status: {status}")
                    return {"error": f"Invalid status '{status}'. Must be one of: {valid_statuses}",
                            "_audit": {"request_id": req_id}}

            with ApiCallTimer(req_id, "crm_add_contact", "sheets", "check_duplicate"):
                existing = sheets_client.get_contact_by_email(email)
            if existing:
                log_result_delivered(req_id, "crm_add_contact", status="error", error="duplicate email")
                return {"error": f"A contact with email '{email}' already exists (row {existing['row_number']}). "
                                 f"Use crm_update_contact to modify it.", "_audit": {"request_id": req_id}}

            data = {
                "first_name": first_name, "last_name": last_name, "email": email,
                "phone": phone or "", "company": company or "", "role": role or "",
                "status": status or "lead", "notes": notes or "",
            }
            with ApiCallTimer(req_id, "crm_add_contact", "sheets", "append_row"):
                record = sheets_client.add_contact(data)
            log_google_validated(req_id, "crm_add_contact", "sheets", f"added at row {record['row_number']}")
            log_result_delivered(req_id, "crm_add_contact", detail=f"row {record['row_number']}",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"contact": record, "message": f"Contact added at row {record['row_number']}.",
                    "_audit": {"request_id": req_id}}
        except Exception as e:
            logger.exception("Error adding contact")
            log_result_delivered(req_id, "crm_add_contact", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to add contact: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Update CRM Contact",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
        }
    )
    def crm_update_contact(
        email: Optional[str] = None,
        row_number: Optional[int] = None,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        new_email: Optional[str] = None,
        phone: Optional[str] = None,
        company: Optional[str] = None,
        role: Optional[str] = None,
        status: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> dict:
        """Update an existing contact's fields. Identify contact by email or row number.

        Args:
            email: Current email address to identify the contact.
            row_number: Row number to identify the contact.
            first_name: New first name (optional).
            last_name: New last name (optional).
            new_email: New email address (optional, use this to change the contact's email).
            phone: New phone number (optional).
            company: New company name (optional).
            role: New role/title (optional).
            status: New status — one of: lead, prospect, customer, churned (optional).
            notes: Replace entire notes field (optional). To append, use crm_add_note instead.
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "crm_update_contact", f"email={email} row={row_number}")
        try:
            if not email and not row_number:
                log_result_delivered(req_id, "crm_update_contact", status="error", error="missing identifier")
                return {"error": "Provide either 'email' or 'row_number' to identify the contact.",
                        "_audit": {"request_id": req_id}}

            if status:
                valid_statuses = [s.value for s in ContactStatus]
                if status not in valid_statuses:
                    log_result_delivered(req_id, "crm_update_contact", status="error",
                                        error=f"invalid status: {status}")
                    return {"error": f"Invalid status '{status}'. Must be one of: {valid_statuses}",
                            "_audit": {"request_id": req_id}}

            with ApiCallTimer(req_id, "crm_update_contact", "sheets", "find_contact"):
                contact = None
                if email:
                    contact = sheets_client.get_contact_by_email(email)
                elif row_number:
                    contact = sheets_client.get_contact_by_row(row_number)

            if contact is None:
                log_result_delivered(req_id, "crm_update_contact", status="not_found")
                return {"error": "Contact not found. Use crm_search_contacts to find the right email or row number.",
                        "_audit": {"request_id": req_id}}

            updates = {}
            if first_name is not None: updates["first_name"] = first_name
            if last_name is not None: updates["last_name"] = last_name
            if new_email is not None: updates["email"] = new_email
            if phone is not None: updates["phone"] = phone
            if company is not None: updates["company"] = company
            if role is not None: updates["role"] = role
            if status is not None: updates["status"] = status
            if notes is not None: updates["notes"] = notes

            if not updates:
                log_result_delivered(req_id, "crm_update_contact", detail="no changes")
                return {"contact": contact, "message": "No fields to update.", "_audit": {"request_id": req_id}}

            with ApiCallTimer(req_id, "crm_update_contact", "sheets", f"update row {contact['row_number']}"):
                updated = sheets_client.update_contact(contact["row_number"], updates)
            log_google_validated(req_id, "crm_update_contact", "sheets",
                                f"updated row {contact['row_number']}, fields: {list(updates.keys())}")
            log_result_delivered(req_id, "crm_update_contact", detail=f"updated {len(updates)} fields",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"contact": updated, "message": "Contact updated successfully.",
                    "_audit": {"request_id": req_id}}
        except Exception as e:
            logger.exception("Error updating contact")
            log_result_delivered(req_id, "crm_update_contact", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to update contact: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Delete CRM Contact",
            "readOnlyHint": False,
            "destructiveHint": True,
        }
    )
    def crm_delete_contact(
        confirm: bool,
        email: Optional[str] = None,
        row_number: Optional[int] = None,
    ) -> dict:
        """Delete a contact by email or row number. Moves data to a 'Deleted' sheet for safety.

        Args:
            confirm: Must be true to proceed with deletion.
            email: Email address to identify the contact.
            row_number: Row number to identify the contact.
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "crm_delete_contact", f"email={email} row={row_number} confirm={confirm}")
        try:
            if not confirm:
                log_result_delivered(req_id, "crm_delete_contact", status="error", error="not confirmed")
                return {"error": "You must set confirm=true to delete a contact. This is a safety check.",
                        "_audit": {"request_id": req_id}}
            if not email and not row_number:
                log_result_delivered(req_id, "crm_delete_contact", status="error", error="missing identifier")
                return {"error": "Provide either 'email' or 'row_number' to identify the contact.",
                        "_audit": {"request_id": req_id}}

            with ApiCallTimer(req_id, "crm_delete_contact", "sheets", "find_contact"):
                contact = None
                if email:
                    contact = sheets_client.get_contact_by_email(email)
                elif row_number:
                    contact = sheets_client.get_contact_by_row(row_number)

            if contact is None:
                log_result_delivered(req_id, "crm_delete_contact", status="not_found")
                return {"error": "Contact not found. Use crm_search_contacts to find the right email or row number.",
                        "_audit": {"request_id": req_id}}

            with ApiCallTimer(req_id, "crm_delete_contact", "sheets", f"soft_delete row {contact['row_number']}"):
                deleted = sheets_client.delete_contact(contact["row_number"])
            log_google_validated(req_id, "crm_delete_contact", "sheets",
                                f"moved row {contact['row_number']} to Deleted sheet")
            name = f"{deleted.get('first_name', '')} {deleted.get('last_name', '')}"
            log_result_delivered(req_id, "crm_delete_contact", detail=f"deleted {name}",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {
                "deleted_contact": deleted,
                "message": f"Contact '{name}' moved to 'Deleted' sheet. Row {contact['row_number']} has been cleared.",
                "_audit": {"request_id": req_id},
            }
        except Exception as e:
            logger.exception("Error deleting contact")
            log_result_delivered(req_id, "crm_delete_contact", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to delete contact: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Search CRM Contacts",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def crm_search_contacts(
        query: str,
        limit: int = 20,
    ) -> dict:
        """Full-text search across all contact fields.

        Args:
            query: Search query — matches against all fields (name, email, company, notes, etc.).
            limit: Maximum number of results to return (default 20).
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "crm_search_contacts", f"query={query} limit={limit}")
        try:
            with ApiCallTimer(req_id, "crm_search_contacts", "sheets", "search"):
                results = sheets_client.search_contacts(query, limit=limit)
            log_google_validated(req_id, "crm_search_contacts", "sheets", f"{len(results)} matches")
            log_result_delivered(req_id, "crm_search_contacts", detail=f"{len(results)} results",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"contacts": results, "count": len(results), "query": query,
                    "_audit": {"request_id": req_id}}
        except Exception as e:
            logger.exception("Error searching contacts")
            log_result_delivered(req_id, "crm_search_contacts", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to search contacts: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Add Note to Contact",
            "readOnlyHint": False,
            "destructiveHint": False,
        }
    )
    def crm_add_note(
        email: str,
        note: str,
    ) -> dict:
        """Append a timestamped note to a contact's notes field.

        Args:
            email: Contact's email address.
            note: The note text to append (will be prefixed with a timestamp automatically).
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "crm_add_note", f"email={email}")
        try:
            with ApiCallTimer(req_id, "crm_add_note", "sheets", "find_contact"):
                contact = sheets_client.get_contact_by_email(email)
            if contact is None:
                log_result_delivered(req_id, "crm_add_note", status="not_found")
                return {"error": f"Contact with email '{email}' not found. "
                                 f"Use crm_search_contacts to find the right email.",
                        "_audit": {"request_id": req_id}}

            with ApiCallTimer(req_id, "crm_add_note", "sheets", "append_note"):
                updated_notes = sheets_client.append_note(contact["row_number"], note)
            log_google_validated(req_id, "crm_add_note", "sheets", f"note appended to row {contact['row_number']}")
            log_result_delivered(req_id, "crm_add_note", detail="note appended",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"email": email, "notes": updated_notes, "message": "Note added successfully.",
                    "_audit": {"request_id": req_id}}
        except Exception as e:
            logger.exception("Error adding note")
            log_result_delivered(req_id, "crm_add_note", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to add note: {e}", "_audit": {"request_id": req_id}}

    # ===================================================================
    # Generic Sheet Tools
    # ===================================================================

    @mcp.tool(
        annotations={
            "title": "Read Sheet Range",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def sheets_read_range(
        range_notation: str,
        sheet_name: str = "Sheet1",
    ) -> dict:
        """Read data from a specific range in a Google Sheet tab using A1 notation.

        Args:
            range_notation: A1 notation range (e.g. "A1:D10", "A:C", "1:5").
            sheet_name: Name of the worksheet tab to read from (default "Sheet1").
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "sheets_read_range", f"range={range_notation} tab={sheet_name}")
        try:
            with ApiCallTimer(req_id, "sheets_read_range", "sheets", f"get {range_notation}"):
                data = sheets_client.read_range(range_notation, sheet_name)
            rows = len(data)
            log_google_validated(req_id, "sheets_read_range", "sheets", f"{rows} rows read")
            log_result_delivered(req_id, "sheets_read_range", detail=f"{rows} rows",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"data": data, "rows": rows, "range": range_notation, "sheet_name": sheet_name,
                    "_audit": {"request_id": req_id}}
        except Exception as e:
            logger.exception("Error reading range")
            log_result_delivered(req_id, "sheets_read_range", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to read range: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Write Sheet Range",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
        }
    )
    def sheets_write_range(
        range_notation: str,
        values: list[list[str]],
        sheet_name: str = "Sheet1",
    ) -> dict:
        """Write a 2D array of values to a specific range in a Google Sheet tab.

        Args:
            range_notation: A1 notation range (e.g. "A1:D3").
            values: 2D array of values to write (list of rows, each row is a list of cell values).
            sheet_name: Name of the worksheet tab to write to (default "Sheet1").
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "sheets_write_range",
                             f"range={range_notation} tab={sheet_name} rows={len(values)}")
        try:
            with ApiCallTimer(req_id, "sheets_write_range", "sheets", f"update {range_notation}"):
                result = sheets_client.write_range(range_notation, values, sheet_name)
            log_google_validated(req_id, "sheets_write_range", "sheets",
                                f"wrote {result['updated_cells']} cells")
            log_result_delivered(req_id, "sheets_write_range", detail=f"{result['updated_cells']} cells",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            result["_audit"] = {"request_id": req_id}
            return result
        except Exception as e:
            logger.exception("Error writing range")
            log_result_delivered(req_id, "sheets_write_range", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to write range: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Append Rows to Sheet",
            "readOnlyHint": False,
            "destructiveHint": False,
        }
    )
    def sheets_append_rows(
        values: list[list[str]],
        sheet_name: str = "Sheet1",
    ) -> dict:
        """Append one or more rows of data to the end of a Google Sheet tab.

        Args:
            values: 2D array — each inner list is a row to append.
            sheet_name: Name of the worksheet tab (default "Sheet1").
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "sheets_append_rows", f"tab={sheet_name} rows={len(values)}")
        try:
            with ApiCallTimer(req_id, "sheets_append_rows", "sheets", f"append {len(values)} rows"):
                result = sheets_client.append_rows(values, sheet_name)
            log_google_validated(req_id, "sheets_append_rows", "sheets",
                                f"appended {result['appended_rows']} rows")
            log_result_delivered(req_id, "sheets_append_rows", detail=f"{result['appended_rows']} rows",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            result["_audit"] = {"request_id": req_id}
            return result
        except Exception as e:
            logger.exception("Error appending rows")
            log_result_delivered(req_id, "sheets_append_rows", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to append rows: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Read Entire Sheet Tab",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def sheets_read_all(
        sheet_name: str = "Sheet1",
    ) -> dict:
        """Read all data from an entire Google Sheet tab (including headers).

        Args:
            sheet_name: Name of the worksheet tab (default "Sheet1").
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "sheets_read_all", f"tab={sheet_name}")
        try:
            with ApiCallTimer(req_id, "sheets_read_all", "sheets", "get_all_values"):
                data = sheets_client.read_sheet_all(sheet_name)
            rows = len(data)
            log_google_validated(req_id, "sheets_read_all", "sheets", f"{rows} rows")
            log_result_delivered(req_id, "sheets_read_all", detail=f"{rows} rows",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"data": data, "rows": rows, "sheet_name": sheet_name,
                    "_audit": {"request_id": req_id}}
        except Exception as e:
            logger.exception("Error reading all sheet data")
            log_result_delivered(req_id, "sheets_read_all", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to read sheet: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "List Sheet Tabs",
            "readOnlyHint": True,
            "destructiveHint": False,
        }
    )
    def sheets_list_tabs() -> dict:
        """List all worksheet tabs in the CRM spreadsheet with their dimensions."""
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "sheets_list_tabs", "")
        try:
            with ApiCallTimer(req_id, "sheets_list_tabs", "sheets", "list_worksheets"):
                tabs = sheets_client.list_tabs()
            log_google_validated(req_id, "sheets_list_tabs", "sheets", f"{len(tabs)} tabs")
            log_result_delivered(req_id, "sheets_list_tabs", detail=f"{len(tabs)} tabs",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"tabs": tabs, "count": len(tabs), "_audit": {"request_id": req_id}}
        except Exception as e:
            logger.exception("Error listing tabs")
            log_result_delivered(req_id, "sheets_list_tabs", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to list tabs: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Create Sheet Tab",
            "readOnlyHint": False,
            "destructiveHint": False,
        }
    )
    def sheets_create_tab(
        name: str,
        rows: int = 1000,
        cols: int = 26,
        headers: Optional[list[str]] = None,
    ) -> dict:
        """Create a new worksheet tab in the CRM spreadsheet.

        Args:
            name: Name for the new tab.
            rows: Number of rows (default 1000).
            cols: Number of columns (default 26, i.e. A-Z).
            headers: Optional list of column header values for the first row.
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "sheets_create_tab", f"name={name}")
        try:
            with ApiCallTimer(req_id, "sheets_create_tab", "sheets", f"create tab '{name}'"):
                result = sheets_client.create_tab(name, rows, cols, headers)
            log_google_validated(req_id, "sheets_create_tab", "sheets", f"tab '{name}' created")
            log_result_delivered(req_id, "sheets_create_tab", detail=f"created '{name}'",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            result["_audit"] = {"request_id": req_id}
            result["message"] = f"Tab '{name}' created successfully."
            return result
        except ValueError as e:
            log_result_delivered(req_id, "sheets_create_tab", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": str(e), "_audit": {"request_id": req_id}}
        except Exception as e:
            logger.exception("Error creating tab")
            log_result_delivered(req_id, "sheets_create_tab", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to create tab: {e}", "_audit": {"request_id": req_id}}

    @mcp.tool(
        annotations={
            "title": "Delete Sheet Tab",
            "readOnlyHint": False,
            "destructiveHint": True,
        }
    )
    def sheets_delete_tab(
        name: str,
        confirm: bool = False,
    ) -> dict:
        """Delete a worksheet tab from the CRM spreadsheet. This permanently removes the tab and its data.

        Args:
            name: Name of the tab to delete.
            confirm: Must be true to proceed with deletion.
        """
        req_id = new_request_id()
        t_start = time.monotonic()
        log_request_received(req_id, "sheets_delete_tab", f"name={name} confirm={confirm}")
        try:
            if not confirm:
                log_result_delivered(req_id, "sheets_delete_tab", status="error", error="not confirmed")
                return {"error": "Set confirm=true to delete the tab. This is permanent.",
                        "_audit": {"request_id": req_id}}

            with ApiCallTimer(req_id, "sheets_delete_tab", "sheets", f"delete tab '{name}'"):
                result = sheets_client.delete_tab(name)
            log_google_validated(req_id, "sheets_delete_tab", "sheets", f"tab '{name}' deleted")
            log_result_delivered(req_id, "sheets_delete_tab", detail=f"deleted '{name}'",
                                duration_ms=(time.monotonic() - t_start) * 1000)
            result["_audit"] = {"request_id": req_id}
            result["message"] = f"Tab '{name}' deleted permanently."
            return result
        except ValueError as e:
            log_result_delivered(req_id, "sheets_delete_tab", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": str(e), "_audit": {"request_id": req_id}}
        except Exception as e:
            logger.exception("Error deleting tab")
            log_result_delivered(req_id, "sheets_delete_tab", status="error", error=str(e),
                                duration_ms=(time.monotonic() - t_start) * 1000)
            return {"error": f"Failed to delete tab: {e}", "_audit": {"request_id": req_id}}
