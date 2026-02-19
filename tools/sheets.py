"""Google Sheets CRM tools for the MCP server.

7 tools for contact management: list, get, add, update, delete, search, add_note.
"""

import logging
from typing import Optional

from services import sheets_client
from models.contact import ContactStatus

logger = logging.getLogger(__name__)


def register_sheets_tools(mcp):
    """Register all Google Sheets CRM tools on the MCP server."""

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
        logger.info(f"crm_list_contacts: filter_field={filter_field}, filter_value={filter_value}, limit={limit}")
        try:
            contacts = sheets_client.list_contacts(
                filter_field=filter_field,
                filter_value=filter_value,
                limit=limit,
            )
            return {"contacts": contacts, "count": len(contacts)}
        except ValueError as e:
            return {"error": str(e)}
        except Exception as e:
            logger.exception("Error listing contacts")
            return {"error": f"Failed to list contacts: {e}. Check that the spreadsheet is shared with the service account."}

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
        logger.info(f"crm_get_contact: email={email}, row_number={row_number}")
        try:
            if not email and not row_number:
                return {"error": "Provide either 'email' or 'row_number' to identify the contact."}

            contact = None
            if email:
                contact = sheets_client.get_contact_by_email(email)
            elif row_number:
                contact = sheets_client.get_contact_by_row(row_number)

            if contact is None:
                return {
                    "error": f"Contact not found. Use crm_search_contacts to find the right email or row number."
                }
            return {"contact": contact}
        except Exception as e:
            logger.exception("Error getting contact")
            return {"error": f"Failed to get contact: {e}"}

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
        logger.info(f"crm_add_contact: {first_name} {last_name} <{email}>")
        try:
            # Validate status
            if status:
                valid_statuses = [s.value for s in ContactStatus]
                if status not in valid_statuses:
                    return {"error": f"Invalid status '{status}'. Must be one of: {valid_statuses}"}

            # Check for duplicate email
            existing = sheets_client.get_contact_by_email(email)
            if existing:
                return {
                    "error": f"A contact with email '{email}' already exists (row {existing['row_number']}). "
                             f"Use crm_update_contact to modify it."
                }

            data = {
                "first_name": first_name,
                "last_name": last_name,
                "email": email,
                "phone": phone or "",
                "company": company or "",
                "role": role or "",
                "status": status or "lead",
                "notes": notes or "",
            }
            record = sheets_client.add_contact(data)
            return {"contact": record, "message": f"Contact added at row {record['row_number']}."}
        except Exception as e:
            logger.exception("Error adding contact")
            return {"error": f"Failed to add contact: {e}"}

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
        logger.info(f"crm_update_contact: email={email}, row_number={row_number}")
        try:
            if not email and not row_number:
                return {"error": "Provide either 'email' or 'row_number' to identify the contact."}

            # Validate status if provided
            if status:
                valid_statuses = [s.value for s in ContactStatus]
                if status not in valid_statuses:
                    return {"error": f"Invalid status '{status}'. Must be one of: {valid_statuses}"}

            # Find the contact
            contact = None
            if email:
                contact = sheets_client.get_contact_by_email(email)
            elif row_number:
                contact = sheets_client.get_contact_by_row(row_number)

            if contact is None:
                return {
                    "error": "Contact not found. Use crm_search_contacts to find the right email or row number."
                }

            # Build updates dict (only non-None values)
            updates = {}
            if first_name is not None:
                updates["first_name"] = first_name
            if last_name is not None:
                updates["last_name"] = last_name
            if new_email is not None:
                updates["email"] = new_email
            if phone is not None:
                updates["phone"] = phone
            if company is not None:
                updates["company"] = company
            if role is not None:
                updates["role"] = role
            if status is not None:
                updates["status"] = status
            if notes is not None:
                updates["notes"] = notes

            if not updates:
                return {"contact": contact, "message": "No fields to update."}

            updated = sheets_client.update_contact(contact["row_number"], updates)
            return {"contact": updated, "message": "Contact updated successfully."}
        except Exception as e:
            logger.exception("Error updating contact")
            return {"error": f"Failed to update contact: {e}"}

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
        logger.info(f"crm_delete_contact: email={email}, row_number={row_number}, confirm={confirm}")
        try:
            if not confirm:
                return {"error": "You must set confirm=true to delete a contact. This is a safety check."}

            if not email and not row_number:
                return {"error": "Provide either 'email' or 'row_number' to identify the contact."}

            contact = None
            if email:
                contact = sheets_client.get_contact_by_email(email)
            elif row_number:
                contact = sheets_client.get_contact_by_row(row_number)

            if contact is None:
                return {
                    "error": "Contact not found. Use crm_search_contacts to find the right email or row number."
                }

            deleted = sheets_client.delete_contact(contact["row_number"])
            return {
                "deleted_contact": deleted,
                "message": f"Contact '{deleted.get('first_name', '')} {deleted.get('last_name', '')}' "
                           f"moved to 'Deleted' sheet. Row {contact['row_number']} has been cleared.",
            }
        except Exception as e:
            logger.exception("Error deleting contact")
            return {"error": f"Failed to delete contact: {e}"}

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
        logger.info(f"crm_search_contacts: query={query}, limit={limit}")
        try:
            results = sheets_client.search_contacts(query, limit=limit)
            return {"contacts": results, "count": len(results), "query": query}
        except Exception as e:
            logger.exception("Error searching contacts")
            return {"error": f"Failed to search contacts: {e}"}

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
        logger.info(f"crm_add_note: email={email}")
        try:
            contact = sheets_client.get_contact_by_email(email)
            if contact is None:
                return {
                    "error": f"Contact with email '{email}' not found. "
                             f"Use crm_search_contacts to find the right email."
                }

            updated_notes = sheets_client.append_note(contact["row_number"], note)
            return {
                "email": email,
                "notes": updated_notes,
                "message": "Note added successfully.",
            }
        except Exception as e:
            logger.exception("Error adding note")
            return {"error": f"Failed to add note: {e}"}
