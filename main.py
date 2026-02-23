"""MCP server entry point — Google Workspace CRM.

Starts a combined server with:
- Settings/admin UI at /
- MCP Streamable HTTP endpoint at /mcp
- OAuth2 callback handlers for Gmail authorization
- API endpoints for settings management
"""

import os
import sys
import logging

import uvicorn
from starlette.applications import Starlette
from starlette.routing import Route, Mount
from starlette.middleware import Middleware
from starlette.responses import JSONResponse

from mcp.server.fastmcp import FastMCP

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)

from config import MCP_SERVER_PORT

mcp = FastMCP(
    "Google Workspace CRM",
    instructions=(
        "A CRM system powered by Google Sheets (contact management), "
        "Gmail (email communication), and Google Docs (document creation). "
        "Provides 25 tools for managing contacts, reading/writing spreadsheets, "
        "sending/searching/reading emails, creating documents, and full audit logging. "
        "Every tool response includes a request_id for end-to-end traceability."
    ),
    host="0.0.0.0",
    port=MCP_SERVER_PORT,
)

from tools.sheets import register_sheets_tools
from tools.gmail import register_gmail_tools
from tools.workspace import register_workspace_tools

register_sheets_tools(mcp)
register_gmail_tools(mcp)
register_workspace_tools(mcp)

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
    """
    return run_all_checks()


logger.info("All 25 MCP tools registered.")

from web.routes import (
    settings_page,
    api_status,
    api_save_oauth_client,
    auth_gmail_start,
    auth_callback,
    api_gmail_disconnect,
    api_list_sheets,
    api_select_sheet,
    api_sheet_tabs,
)

routes = [
    Route("/", settings_page, methods=["GET"]),
    Route("/api/status", api_status, methods=["GET"]),
    Route("/api/oauth-client", api_save_oauth_client, methods=["POST"]),
    Route("/auth/gmail", auth_gmail_start, methods=["GET"]),
    Route("/auth/callback", auth_callback, methods=["GET"]),
    Route("/api/gmail-disconnect", api_gmail_disconnect, methods=["POST"]),
    Route("/api/sheets", api_list_sheets, methods=["GET"]),
    Route("/api/select-sheet", api_select_sheet, methods=["POST"]),
    Route("/api/sheet-tabs", api_sheet_tabs, methods=["GET"]),
]

mcp_app = mcp.streamable_http_app()

app = Starlette(
    routes=[
        *routes,
        Mount("/mcp", app=mcp_app),
    ],
)


if __name__ == "__main__":
    logger.info(f"Starting Google Workspace CRM server on port {MCP_SERVER_PORT}...")

    from config import validate_config_soft
    issues = validate_config_soft()
    if issues:
        for issue in issues:
            logger.warning(f"Config: {issue}")
        logger.info("Some configuration is missing. Use the Settings UI at / to configure.")
    else:
        startup_check()

    uvicorn.run(app, host="0.0.0.0", port=MCP_SERVER_PORT)
