"""Structured audit logger for tracking the full lifecycle of every MCP tool call.

Tracks five stages for each request:
  1. REQUEST_RECEIVED  — incoming tool invocation from the chat agent
  2. API_CALL          — each Google API / SMTP call made by the server
  3. GOOGLE_VALIDATED   — confirmation that the action landed on the Google side
  4. RESULT_DELIVERED   — the response payload returned to the chat agent
  5. DELIVERY_CONFIRMED — (optional) acknowledgement from the chat client

Entries are written to:
  - Python logging (always)
  - An in-memory ring buffer (last 500 entries, queryable via the audit_get_logs tool)
  - Optionally a Google Sheet tab called "_audit_log" if AUDIT_LOG_TO_SHEET=true
"""

import json
import logging
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

logger = logging.getLogger("audit")


class AuditStage(str, Enum):
    REQUEST_RECEIVED = "REQUEST_RECEIVED"
    API_CALL = "API_CALL"
    GOOGLE_VALIDATED = "GOOGLE_VALIDATED"
    RESULT_DELIVERED = "RESULT_DELIVERED"
    DELIVERY_CONFIRMED = "DELIVERY_CONFIRMED"


class AuditEntry:
    """A single audit log entry."""

    __slots__ = (
        "request_id", "timestamp", "stage", "tool_name",
        "service", "detail", "status", "duration_ms", "error",
    )

    def __init__(
        self,
        request_id: str,
        stage: AuditStage,
        tool_name: str,
        service: str = "",
        detail: str = "",
        status: str = "ok",
        duration_ms: Optional[float] = None,
        error: Optional[str] = None,
    ):
        self.request_id = request_id
        self.timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        self.stage = stage
        self.tool_name = tool_name
        self.service = service
        self.detail = detail
        self.status = status
        self.duration_ms = duration_ms
        self.error = error

    def to_dict(self) -> dict:
        d = {
            "request_id": self.request_id,
            "timestamp": self.timestamp,
            "stage": self.stage.value,
            "tool_name": self.tool_name,
            "service": self.service,
            "detail": self.detail,
            "status": self.status,
        }
        if self.duration_ms is not None:
            d["duration_ms"] = round(self.duration_ms, 2)
        if self.error:
            d["error"] = self.error
        return d

    def __str__(self) -> str:
        parts = [
            f"[{self.stage.value}]",
            f"req={self.request_id[:8]}",
            f"tool={self.tool_name}",
        ]
        if self.service:
            parts.append(f"svc={self.service}")
        if self.detail:
            parts.append(f"detail={self.detail}")
        parts.append(f"status={self.status}")
        if self.duration_ms is not None:
            parts.append(f"dur={self.duration_ms:.1f}ms")
        if self.error:
            parts.append(f"err={self.error}")
        return " | ".join(parts)


# ---------------------------------------------------------------------------
# Ring buffer for in-memory log storage
# ---------------------------------------------------------------------------

_MAX_ENTRIES = 500
_log_buffer: deque[dict] = deque(maxlen=_MAX_ENTRIES)
_lock = threading.Lock()


def _store(entry: AuditEntry):
    """Store an entry in the ring buffer and emit to Python logging."""
    d = entry.to_dict()
    with _lock:
        _log_buffer.append(d)

    # Emit to Python logging at appropriate level
    if entry.error:
        logger.error(str(entry))
    elif entry.stage == AuditStage.API_CALL:
        logger.info(str(entry))
    else:
        logger.info(str(entry))


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def new_request_id() -> str:
    """Generate a unique request ID for tracking a tool invocation end-to-end."""
    return uuid.uuid4().hex


def log_request_received(request_id: str, tool_name: str, params_summary: str = ""):
    """Stage 1: A tool invocation was received from the chat agent."""
    _store(AuditEntry(
        request_id=request_id,
        stage=AuditStage.REQUEST_RECEIVED,
        tool_name=tool_name,
        service="mcp",
        detail=params_summary,
    ))


def log_api_call(
    request_id: str,
    tool_name: str,
    service: str,
    detail: str = "",
    status: str = "ok",
    duration_ms: Optional[float] = None,
    error: Optional[str] = None,
):
    """Stage 2: An API call was made to a Google service (Sheets, Gmail, Drive, Docs, SMTP)."""
    _store(AuditEntry(
        request_id=request_id,
        stage=AuditStage.API_CALL,
        tool_name=tool_name,
        service=service,
        detail=detail,
        status="error" if error else status,
        duration_ms=duration_ms,
        error=error,
    ))


def log_google_validated(
    request_id: str,
    tool_name: str,
    service: str,
    detail: str = "",
):
    """Stage 3: The action was validated/confirmed on the Google side."""
    _store(AuditEntry(
        request_id=request_id,
        stage=AuditStage.GOOGLE_VALIDATED,
        tool_name=tool_name,
        service=service,
        detail=detail,
    ))


def log_result_delivered(
    request_id: str,
    tool_name: str,
    status: str = "ok",
    detail: str = "",
    duration_ms: Optional[float] = None,
    error: Optional[str] = None,
):
    """Stage 4: The result was packaged and returned to the chat agent."""
    _store(AuditEntry(
        request_id=request_id,
        stage=AuditStage.RESULT_DELIVERED,
        tool_name=tool_name,
        service="mcp",
        detail=detail,
        status="error" if error else status,
        duration_ms=duration_ms,
        error=error,
    ))


def log_delivery_confirmed(request_id: str, tool_name: str):
    """Stage 5: The chat agent confirmed receipt of the result."""
    _store(AuditEntry(
        request_id=request_id,
        stage=AuditStage.DELIVERY_CONFIRMED,
        tool_name=tool_name,
        service="mcp",
        detail="client confirmed receipt",
    ))


def get_recent_logs(
    limit: int = 50,
    tool_name: Optional[str] = None,
    stage: Optional[str] = None,
    request_id: Optional[str] = None,
    errors_only: bool = False,
) -> list[dict]:
    """Query the in-memory audit log buffer.

    Args:
        limit: Max entries to return.
        tool_name: Filter by tool name.
        stage: Filter by stage (e.g. "API_CALL").
        request_id: Filter by request ID (or prefix).
        errors_only: If True, only return entries with errors.
    """
    with _lock:
        entries = list(_log_buffer)

    # Apply filters
    if tool_name:
        entries = [e for e in entries if e.get("tool_name") == tool_name]
    if stage:
        entries = [e for e in entries if e.get("stage") == stage]
    if request_id:
        entries = [e for e in entries if e.get("request_id", "").startswith(request_id)]
    if errors_only:
        entries = [e for e in entries if e.get("error")]

    # Return most recent first
    entries.reverse()
    return entries[:limit]


def get_request_trace(request_id: str) -> list[dict]:
    """Get all audit entries for a specific request ID, in chronological order."""
    with _lock:
        entries = list(_log_buffer)
    return [e for e in entries if e.get("request_id", "").startswith(request_id)]


class ApiCallTimer:
    """Context manager for timing and logging an API call.

    Usage:
        with ApiCallTimer(req_id, tool, "sheets", "get_all_values") as t:
            result = ws.get_all_values()
        # Automatically logs duration and any errors
    """

    def __init__(self, request_id: str, tool_name: str, service: str, detail: str = ""):
        self.request_id = request_id
        self.tool_name = tool_name
        self.service = service
        self.detail = detail
        self._start: float = 0

    def __enter__(self):
        self._start = time.monotonic()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = (time.monotonic() - self._start) * 1000
        error = str(exc_val) if exc_val else None
        log_api_call(
            request_id=self.request_id,
            tool_name=self.tool_name,
            service=self.service,
            detail=self.detail,
            duration_ms=duration,
            error=error,
        )
        return False  # Don't suppress exceptions
