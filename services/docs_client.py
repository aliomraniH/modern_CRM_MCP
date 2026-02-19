"""Google Docs client for creating and writing documents.

Uses the Google Docs API and Drive API via the service account.
Created documents are owned by the service account — share them
with your user account or a shared Drive for access.
"""

import logging
from typing import Optional

from googleapiclient.discovery import build

from services.google_auth import get_sheets_credentials

logger = logging.getLogger(__name__)

_docs_service = None
_drive_service = None


def _get_docs_service():
    global _docs_service
    if _docs_service is None:
        creds = get_sheets_credentials()
        _docs_service = build("docs", "v1", credentials=creds)
        logger.info("Google Docs API service created")
    return _docs_service


def _get_drive_service():
    global _drive_service
    if _drive_service is None:
        creds = get_sheets_credentials()
        _drive_service = build("drive", "v3", credentials=creds)
        logger.info("Google Drive API service created")
    return _drive_service


def create_document(title: str, body_text: Optional[str] = None, share_with: Optional[str] = None) -> dict:
    """Create a new Google Doc.

    Args:
        title: Document title.
        body_text: Optional initial plain text content to insert.
        share_with: Optional email to share the doc with (as writer).

    Returns:
        dict with document_id, title, and url.
    """
    docs = _get_docs_service()

    doc = docs.documents().create(body={"title": title}).execute()
    doc_id = doc["documentId"]
    logger.info(f"Created Google Doc: {doc_id} ({title})")

    # Insert body text if provided
    if body_text:
        requests = [{
            "insertText": {
                "location": {"index": 1},
                "text": body_text,
            }
        }]
        docs.documents().batchUpdate(
            documentId=doc_id, body={"requests": requests}
        ).execute()
        logger.info(f"Inserted text into doc {doc_id}")

    # Share if requested
    if share_with:
        _share_file(doc_id, share_with)

    return {
        "document_id": doc_id,
        "title": title,
        "url": f"https://docs.google.com/document/d/{doc_id}/edit",
    }


def append_to_document(document_id: str, text: str) -> dict:
    """Append text to the end of an existing Google Doc.

    Args:
        document_id: The document ID.
        text: Text to append at the end.

    Returns:
        dict with document_id and status.
    """
    docs = _get_docs_service()

    # Get current document to find end index
    doc = docs.documents().get(documentId=document_id).execute()
    end_index = doc["body"]["content"][-1]["endIndex"] - 1

    requests = [{
        "insertText": {
            "location": {"index": end_index},
            "text": text,
        }
    }]
    docs.documents().batchUpdate(
        documentId=document_id, body={"requests": requests}
    ).execute()

    logger.info(f"Appended text to doc {document_id}")
    return {
        "document_id": document_id,
        "status": "text_appended",
        "url": f"https://docs.google.com/document/d/{document_id}/edit",
    }


def read_document(document_id: str) -> dict:
    """Read the full text content of a Google Doc.

    Args:
        document_id: The document ID.

    Returns:
        dict with document_id, title, and body_text.
    """
    docs = _get_docs_service()
    doc = docs.documents().get(documentId=document_id).execute()

    title = doc.get("title", "")
    # Extract all text from structural elements
    text_parts = []
    for element in doc.get("body", {}).get("content", []):
        if "paragraph" in element:
            for pe in element["paragraph"].get("elements", []):
                text_run = pe.get("textRun", {})
                if "content" in text_run:
                    text_parts.append(text_run["content"])

    return {
        "document_id": document_id,
        "title": title,
        "body_text": "".join(text_parts),
        "url": f"https://docs.google.com/document/d/{document_id}/edit",
    }


def create_spreadsheet(title: str, sheet_names: Optional[list[str]] = None, share_with: Optional[str] = None) -> dict:
    """Create a brand new Google Sheets file via the Drive API.

    Args:
        title: Spreadsheet title.
        sheet_names: Optional list of sheet/tab names. Defaults to ["Sheet1"].
        share_with: Optional email to share with (as writer).

    Returns:
        dict with spreadsheet_id, title, url.
    """
    from googleapiclient.discovery import build as build_svc
    creds = get_sheets_credentials()
    sheets_svc = build_svc("sheets", "v4", credentials=creds)

    sheets_body = []
    for i, name in enumerate(sheet_names or ["Sheet1"]):
        sheets_body.append({
            "properties": {"title": name, "index": i}
        })

    body = {
        "properties": {"title": title},
        "sheets": sheets_body,
    }

    result = sheets_svc.spreadsheets().create(body=body).execute()
    ss_id = result["spreadsheetId"]
    logger.info(f"Created new spreadsheet: {ss_id} ({title})")

    if share_with:
        _share_file(ss_id, share_with)

    return {
        "spreadsheet_id": ss_id,
        "title": title,
        "url": f"https://docs.google.com/spreadsheets/d/{ss_id}/edit",
        "sheets": [s["properties"]["title"] for s in result.get("sheets", [])],
    }


def _share_file(file_id: str, email: str, role: str = "writer"):
    """Share a Drive file with an email address."""
    drive = _get_drive_service()
    permission = {
        "type": "user",
        "role": role,
        "emailAddress": email,
    }
    drive.permissions().create(
        fileId=file_id,
        body=permission,
        sendNotificationEmail=False,
    ).execute()
    logger.info(f"Shared {file_id} with {email} as {role}")
