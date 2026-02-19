"""Google Sheets client wrapper with caching and rate limiting.

Uses gspread with service account credentials. Caches sheet data for 30 seconds
to reduce API calls. Implements a simple token-bucket rate limiter to stay within
the gspread/Sheets API 60 requests/minute limit.
"""

import logging
import time
import threading
from datetime import datetime, timezone
from typing import Optional

import gspread

from config import get_spreadsheet_id
from services.google_auth import get_sheets_credentials
from models.contact import ContactRecord

logger = logging.getLogger(__name__)

# Column mapping (0-indexed for list operations)
HEADERS = [
    "first_name", "last_name", "email", "phone",
    "company", "role", "status", "notes",
    "created_at", "updated_at",
]


class RateLimiter:
    """Simple token-bucket rate limiter for Google API calls."""

    def __init__(self, max_requests: int = 55, window_seconds: float = 60.0):
        self._max = max_requests
        self._window = window_seconds
        self._timestamps: list[float] = []
        self._lock = threading.Lock()

    def wait(self):
        """Block until a request slot is available."""
        with self._lock:
            now = time.monotonic()
            # Remove timestamps outside the window
            self._timestamps = [t for t in self._timestamps if now - t < self._window]
            if len(self._timestamps) >= self._max:
                sleep_time = self._window - (now - self._timestamps[0])
                if sleep_time > 0:
                    logger.debug(f"Rate limiter: sleeping {sleep_time:.1f}s")
                    time.sleep(sleep_time)
            self._timestamps.append(time.monotonic())


class CachedData:
    """Simple TTL cache for sheet records."""

    def __init__(self, ttl_seconds: float = 30.0):
        self._ttl = ttl_seconds
        self._data: Optional[list[dict]] = None
        self._fetched_at: float = 0
        self._lock = threading.Lock()

    def get(self) -> Optional[list[dict]]:
        with self._lock:
            if self._data is not None and (time.monotonic() - self._fetched_at) < self._ttl:
                return self._data
        return None

    def set(self, data: list[dict]):
        with self._lock:
            self._data = data
            self._fetched_at = time.monotonic()

    def invalidate(self):
        with self._lock:
            self._data = None


# Module-level singletons
_rate_limiter = RateLimiter()
_cache = CachedData(ttl_seconds=30.0)
_client: Optional[gspread.Client] = None
_spreadsheet: Optional[gspread.Spreadsheet] = None


def _get_client() -> gspread.Client:
    global _client
    if _client is None:
        creds = get_sheets_credentials()
        _client = gspread.authorize(creds)
        logger.info("gspread client authorized")
    return _client


def _get_spreadsheet() -> gspread.Spreadsheet:
    global _spreadsheet
    if _spreadsheet is None:
        client = _get_client()
        _rate_limiter.wait()
        _spreadsheet = client.open_by_key(get_spreadsheet_id())
        logger.info(f"Opened spreadsheet: {_spreadsheet.title}")
    return _spreadsheet


def _get_worksheet(name: str = "Sheet1") -> gspread.Worksheet:
    """Get a worksheet by name, creating it if needed (for 'Deleted' sheet)."""
    ss = _get_spreadsheet()
    _rate_limiter.wait()
    try:
        return ss.worksheet(name)
    except gspread.WorksheetNotFound:
        if name == "Deleted":
            _rate_limiter.wait()
            ws = ss.add_worksheet(title="Deleted", rows=1000, cols=len(HEADERS))
            _rate_limiter.wait()
            ws.append_row(HEADERS)
            logger.info("Created 'Deleted' worksheet")
            return ws
        raise


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _row_to_record(row_values: list[str], row_number: int) -> dict:
    """Convert a row's values to a dict, padding missing columns."""
    record = {"row_number": row_number}
    for i, header in enumerate(HEADERS):
        record[header] = row_values[i] if i < len(row_values) else ""
    return record


def get_all_contacts() -> list[dict]:
    """Get all contacts, using cache if available."""
    cached = _cache.get()
    if cached is not None:
        logger.debug("Returning cached contacts")
        return cached

    ws = _get_worksheet()
    _rate_limiter.wait()
    all_values = ws.get_all_values()

    if len(all_values) <= 1:
        _cache.set([])
        return []

    # Skip header row (index 0); row_number is sheet row (2 = first data row)
    records = []
    for i, row in enumerate(all_values[1:], start=2):
        records.append(_row_to_record(row, i))

    _cache.set(records)
    return records


def list_contacts(
    filter_field: Optional[str] = None,
    filter_value: Optional[str] = None,
    limit: int = 50,
) -> list[dict]:
    """List contacts with optional field filtering."""
    contacts = get_all_contacts()

    if filter_field and filter_value:
        if filter_field not in HEADERS:
            raise ValueError(
                f"Invalid filter_field '{filter_field}'. Valid fields: {HEADERS}"
            )
        contacts = [
            c for c in contacts
            if filter_value.lower() in c.get(filter_field, "").lower()
        ]

    return contacts[:limit]


def get_contact_by_email(email: str) -> Optional[dict]:
    """Find a contact by exact email match."""
    contacts = get_all_contacts()
    for c in contacts:
        if c["email"].lower() == email.lower():
            return c
    return None


def get_contact_by_row(row_number: int) -> Optional[dict]:
    """Get a contact by spreadsheet row number."""
    contacts = get_all_contacts()
    for c in contacts:
        if c["row_number"] == row_number:
            return c
    return None


def search_contacts(query: str, limit: int = 20) -> list[dict]:
    """Full-text search across all contact fields."""
    contacts = get_all_contacts()
    query_lower = query.lower()
    results = []
    for c in contacts:
        # Search across all string values
        text = " ".join(str(v) for v in c.values() if isinstance(v, str))
        if query_lower in text.lower():
            results.append(c)
        if len(results) >= limit:
            break
    return results


def add_contact(data: dict) -> dict:
    """Add a new contact row to the sheet."""
    ws = _get_worksheet()
    now = _now_iso()

    row = [
        data.get("first_name", ""),
        data.get("last_name", ""),
        data.get("email", ""),
        data.get("phone", ""),
        data.get("company", ""),
        data.get("role", ""),
        data.get("status", "lead"),
        data.get("notes", ""),
        now,  # created_at
        now,  # updated_at
    ]

    _rate_limiter.wait()
    ws.append_row(row, value_input_option="USER_ENTERED")
    _cache.invalidate()

    # Get the new row number
    _rate_limiter.wait()
    all_values = ws.get_all_values()
    row_number = len(all_values)

    return _row_to_record(row, row_number)


def update_contact(row_number: int, updates: dict) -> dict:
    """Update specific fields of a contact by row number."""
    ws = _get_worksheet()

    # Read current row
    _rate_limiter.wait()
    current_values = ws.row_values(row_number)
    current = _row_to_record(current_values, row_number)

    # Apply updates
    for field, value in updates.items():
        if field in HEADERS and value is not None:
            current[field] = value

    current["updated_at"] = _now_iso()

    # Build the updated row
    updated_row = [current.get(h, "") for h in HEADERS]

    # Write back (columns A through J)
    _rate_limiter.wait()
    cell_range = f"A{row_number}:J{row_number}"
    ws.update(cell_range, [updated_row], value_input_option="USER_ENTERED")
    _cache.invalidate()

    return _row_to_record(updated_row, row_number)


def delete_contact(row_number: int) -> dict:
    """Soft-delete: move the contact row to the 'Deleted' sheet, then clear the row."""
    ws = _get_worksheet()

    # Read the row to be deleted
    _rate_limiter.wait()
    row_values = ws.row_values(row_number)
    record = _row_to_record(row_values, row_number)

    # Copy to Deleted sheet
    deleted_ws = _get_worksheet("Deleted")
    _rate_limiter.wait()
    deleted_ws.append_row(row_values, value_input_option="USER_ENTERED")

    # Clear the row in the main sheet (don't delete to preserve row numbering)
    _rate_limiter.wait()
    empty_row = [""] * len(HEADERS)
    cell_range = f"A{row_number}:J{row_number}"
    ws.update(cell_range, [empty_row])
    _cache.invalidate()

    return record


def append_note(row_number: int, note: str) -> str:
    """Append a timestamped note to the contact's notes field."""
    ws = _get_worksheet()

    # Read current notes (column H = index 8)
    _rate_limiter.wait()
    current_values = ws.row_values(row_number)
    current_notes = current_values[7] if len(current_values) > 7 else ""

    timestamp = _now_iso()
    new_entry = f"[{timestamp}] {note}"
    updated_notes = f"{current_notes}\n{new_entry}" if current_notes else new_entry

    # Update notes column (H) and updated_at column (J)
    _rate_limiter.wait()
    ws.update_cell(row_number, 8, updated_notes)  # H = column 8
    _rate_limiter.wait()
    ws.update_cell(row_number, 10, _now_iso())  # J = column 10
    _cache.invalidate()

    return updated_notes


# ---------------------------------------------------------------------------
# Generic Sheet Operations (read/write any range, manage tabs)
# ---------------------------------------------------------------------------

def read_range(range_notation: str, sheet_name: str = "Sheet1") -> list[list[str]]:
    """Read an arbitrary range from a worksheet.

    Args:
        range_notation: A1 notation, e.g. "A1:D10", "A:C", "1:5".
        sheet_name: Worksheet/tab name.

    Returns:
        2D list of cell values.
    """
    ws = _get_worksheet(sheet_name)
    _rate_limiter.wait()
    return ws.get(range_notation)


def write_range(range_notation: str, values: list[list[str]], sheet_name: str = "Sheet1") -> dict:
    """Write a 2D array of values to a range.

    Args:
        range_notation: A1 notation, e.g. "A1:D3".
        values: 2D list of values to write.
        sheet_name: Worksheet/tab name.

    Returns:
        dict with updated_cells count and range.
    """
    ws = _get_worksheet(sheet_name)
    _rate_limiter.wait()
    result = ws.update(range_notation, values, value_input_option="USER_ENTERED")
    _cache.invalidate()
    return {
        "updated_range": range_notation,
        "updated_rows": result.get("updatedRows", len(values)),
        "updated_cols": result.get("updatedColumns", len(values[0]) if values else 0),
        "updated_cells": result.get("updatedCells", sum(len(r) for r in values)),
        "sheet_name": sheet_name,
    }


def append_rows(values: list[list[str]], sheet_name: str = "Sheet1") -> dict:
    """Append rows to the end of a worksheet.

    Args:
        values: 2D list — each inner list is a row.
        sheet_name: Worksheet/tab name.

    Returns:
        dict with info about the appended data.
    """
    ws = _get_worksheet(sheet_name)
    _rate_limiter.wait()
    result = ws.append_rows(values, value_input_option="USER_ENTERED")
    _cache.invalidate()
    updates = result.get("updates", {})
    return {
        "appended_rows": len(values),
        "updated_range": updates.get("updatedRange", ""),
        "sheet_name": sheet_name,
    }


def read_sheet_all(sheet_name: str = "Sheet1") -> list[list[str]]:
    """Read all data from a worksheet tab.

    Returns:
        2D list of all cell values (including headers).
    """
    ws = _get_worksheet(sheet_name)
    _rate_limiter.wait()
    return ws.get_all_values()


def list_tabs() -> list[dict]:
    """List all worksheet tabs in the CRM spreadsheet.

    Returns:
        List of dicts with tab name, index, row_count, col_count.
    """
    ss = _get_spreadsheet()
    _rate_limiter.wait()
    worksheets = ss.worksheets()
    return [
        {
            "name": ws.title,
            "index": ws.index,
            "row_count": ws.row_count,
            "col_count": ws.col_count,
        }
        for ws in worksheets
    ]


def create_tab(name: str, rows: int = 1000, cols: int = 26, headers: Optional[list[str]] = None) -> dict:
    """Create a new worksheet tab in the CRM spreadsheet.

    Args:
        name: Tab name.
        rows: Number of rows (default 1000).
        cols: Number of columns (default 26).
        headers: Optional list of header values for row 1.

    Returns:
        dict with tab info.
    """
    ss = _get_spreadsheet()
    _rate_limiter.wait()

    # Check if tab already exists
    existing = [ws.title for ws in ss.worksheets()]
    if name in existing:
        raise ValueError(f"Tab '{name}' already exists. Existing tabs: {existing}")

    ws = ss.add_worksheet(title=name, rows=rows, cols=cols)
    logger.info(f"Created tab: {name}")

    if headers:
        _rate_limiter.wait()
        ws.append_row(headers, value_input_option="USER_ENTERED")

    return {
        "name": ws.title,
        "index": ws.index,
        "row_count": ws.row_count,
        "col_count": ws.col_count,
        "headers": headers or [],
    }


def delete_tab(name: str) -> dict:
    """Delete a worksheet tab from the CRM spreadsheet.

    Args:
        name: Tab name to delete.

    Returns:
        dict confirming deletion.
    """
    ss = _get_spreadsheet()
    _rate_limiter.wait()
    try:
        ws = ss.worksheet(name)
    except gspread.WorksheetNotFound:
        raise ValueError(f"Tab '{name}' not found. Use sheets_list_tabs to see available tabs.")

    _rate_limiter.wait()
    ss.del_worksheet(ws)
    logger.info(f"Deleted tab: {name}")
    return {"deleted_tab": name}


def clear_range(range_notation: str, sheet_name: str = "Sheet1") -> dict:
    """Clear values in a range without deleting cells.

    Args:
        range_notation: A1 notation to clear.
        sheet_name: Worksheet/tab name.

    Returns:
        dict confirming the clear.
    """
    ws = _get_worksheet(sheet_name)
    _rate_limiter.wait()
    ws.batch_clear([range_notation])
    _cache.invalidate()
    return {"cleared_range": range_notation, "sheet_name": sheet_name}
