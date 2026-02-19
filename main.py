"""MCP server entry point — Google Workspace CRM.

Starts a FastMCP server with Streamable HTTP transport on the configured port.
All 24 tools are registered from the tools/ modules.

On startup, runs connectivity checks against all Google services to verify
the server can function before accepting tool calls.
"""

import os
import sys
import logging

from mcp.server.fastmcp import FastMCP

# Configure logging before importing anything else
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)

# Import config
from config import MCP_SERVER_PORT, validate_config

# Create the MCP server
mcp = FastMCP(
    "Google Workspace CRM",
    description=(
        "A CRM system powered by Google Sheets (contact management), "
        "Gmail (email communication), and Google Docs (document creation). "
        "Provides 24 tools for managing contacts, reading/writing spreadsheets, "
        "sending/searching/reading emails, creating documents, and full audit logging. "
        "Every tool response includes a request_id for end-to-end traceability."
    ),
    host="0.0.0.0",
    port=MCP_SERVER_PORT,
)

# Register all tools
from tools.sheets import register_sheets_tools      # 14 tools (7 CRM + 7 sheet ops)
from tools.gmail import register_gmail_tools         # 7 tools (5 Gmail + 2 workflow)
from tools.workspace import register_workspace_tools # 7 tools (1 spreadsheet + 3 docs + 3 audit)

register_sheets_tools(mcp)
register_gmail_tools(mcp)
register_workspace_tools(mcp)

# Register the health check tool directly on main
from services.health_check import run_all_checks, startup_check


@mcp.tool(
    annotations={
        "title": "System Health Check",
        "readOnlyHint": True,
        "destructiveHint": False,
    }
)
def system_health_check() -> dict:
    """Run connectivity tests against all Google services (Sheets, Drive, Docs, Gmail, SMTP).

    Returns the status of each service with detailed error messages for any failures.
    Use this to diagnose connection issues before running other tools.

    Services checked:
    - service_account: JSON key is valid and parseable
    - google_sheets: Can open and read the configured spreadsheet
    - google_drive: Drive API is reachable
    - google_docs: Docs API is reachable
    - gmail_api: Gmail API works (if Path A / domain-wide delegation)
    - smtp: SMTP login works (if Path B / SMTP fallback)
    """
    return run_all_checks()


logger.info("All 25 MCP tools registered.")


if __name__ == "__main__":
    logger.info(f"Starting Google Workspace CRM MCP server on port {MCP_SERVER_PORT}...")

    # Validate configuration on startup
    try:
        validate_config()
    except EnvironmentError as e:
        logger.error(f"Configuration error: {e}")
        logger.error("Fix the configuration issues above and restart.")
        sys.exit(1)

    # Run connectivity checks (warns but does not block startup)
    startup_check()

    # Run with Streamable HTTP transport for remote access
    mcp.run(transport="streamable-http")
