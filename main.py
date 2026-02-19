"""MCP server entry point — Google Workspace CRM.

Starts a FastMCP server with Streamable HTTP transport on the configured port.
All 14 CRM and Gmail tools are registered from the tools/ modules.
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

# Import config and validate
from config import MCP_SERVER_PORT, validate_config

# Create the MCP server
mcp = FastMCP(
    "Google Workspace CRM",
    description=(
        "A lightweight CRM system powered by Google Sheets (contact management) "
        "and Gmail (email communication). Provides 14 tools for managing contacts, "
        "sending/searching/reading emails, and tracking interactions."
    ),
    host="0.0.0.0",
    port=MCP_SERVER_PORT,
)

# Register all tools
from tools.sheets import register_sheets_tools
from tools.gmail import register_gmail_tools

register_sheets_tools(mcp)
register_gmail_tools(mcp)

logger.info("All 14 MCP tools registered.")


if __name__ == "__main__":
    logger.info(f"Starting Google Workspace CRM MCP server on port {MCP_SERVER_PORT}...")

    # Validate configuration on startup
    try:
        validate_config()
    except EnvironmentError as e:
        logger.error(f"Configuration error: {e}")
        logger.error("Fix the configuration issues above and restart.")
        sys.exit(1)

    # Run with Streamable HTTP transport for remote access
    mcp.run(transport="streamable-http")
