"""Pydantic models for CRM contacts and email records."""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class ContactStatus(str, Enum):
    LEAD = "lead"
    PROSPECT = "prospect"
    CUSTOMER = "customer"
    CHURNED = "churned"


class ContactCreate(BaseModel):
    """Input model for creating a new contact."""
    first_name: str = Field(..., min_length=1, description="Contact's first name")
    last_name: str = Field(..., min_length=1, description="Contact's last name")
    email: str = Field(..., min_length=1, description="Contact's email address")
    phone: Optional[str] = Field(None, description="Phone number")
    company: Optional[str] = Field(None, description="Company name")
    role: Optional[str] = Field(None, description="Job title or role")
    status: Optional[ContactStatus] = Field(
        ContactStatus.LEAD, description="Contact status: lead, prospect, customer, or churned"
    )
    notes: Optional[str] = Field(None, description="Initial notes")


class ContactUpdate(BaseModel):
    """Input model for updating a contact. All fields optional."""
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    role: Optional[str] = None
    status: Optional[ContactStatus] = None
    notes: Optional[str] = None


class ContactRecord(BaseModel):
    """A full contact record as stored in the sheet."""
    row_number: int = Field(..., description="Row number in the spreadsheet (1-indexed, excluding header)")
    first_name: str = ""
    last_name: str = ""
    email: str = ""
    phone: str = ""
    company: str = ""
    role: str = ""
    status: str = ""
    notes: str = ""
    created_at: str = ""
    updated_at: str = ""


class EmailSummary(BaseModel):
    """Summary of an email message."""
    message_id: str
    thread_id: str = ""
    from_address: str = ""
    to_address: str = ""
    subject: str = ""
    date: str = ""
    snippet: str = ""


class EmailFull(BaseModel):
    """Full email message content."""
    message_id: str
    thread_id: str = ""
    from_address: str = ""
    to_address: str = ""
    cc: str = ""
    bcc: str = ""
    subject: str = ""
    date: str = ""
    body_text: str = ""
    body_html: str = ""
    attachment_names: list[str] = Field(default_factory=list)


class EmailDirection(str, Enum):
    SENT = "sent"
    RECEIVED = "received"
