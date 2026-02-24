# Google Workspace CRM MCP Server

## Overview
This project is a Python-based Model Context Protocol (MCP) server designed to function as a lightweight Customer Relationship Management (CRM) system. Its primary purpose is to integrate with Google Workspace services—specifically Google Sheets for contact management and spreadsheet operations, Gmail for email communication, and Google Docs for document creation. It offers a web-based Settings dashboard for configuration, including OAuth2 authorization for Gmail and Google Sheets selection. The server exposes 30 MCP tools, allowing AI agents like Claude and ChatGPT to interact with Google Workspace functionalities through a standardized, streamable HTTP interface.

## User Preferences
I prefer clear, concise explanations and direct answers. For development, I favor an iterative approach, making small, testable changes. Please ask for confirmation before implementing significant architectural changes or adding new external dependencies. I also want to be informed about any potential breaking changes or security implications of proposed solutions.

## System Architecture

### Tech Stack
- **Language**: Python 3.11
- **Framework**: FastMCP (from the `mcp` library), Starlette, Uvicorn
- **Transport**: Streamable HTTP
- **Database**: PostgreSQL (for credential, token, and settings storage)
- **APIs**: Google Sheets, Gmail, Google Drive, Google Docs
- **Authentication**: Google Service Account, OAuth2 for Gmail (with optional SMTP fallback), OAuth2 Client Credentials for MCP endpoint protection

### Core Components and Design
- **MCP Server**: Implemented using FastMCP and Starlette, running on Uvicorn. It exposes a single `POST /mcp` endpoint for Streamable HTTP transport, enabling session-based communication with AI agents. The endpoint is protected by OAuth2 Client Credentials authentication (`services/mcp_auth.py`) when `MCP_CLIENT_ID` and `MCP_CLIENT_SECRET` environment secrets are configured. Includes `/.well-known/oauth-authorization-server` metadata and `/token` endpoints for standard OAuth2 discovery and token issuance.
- **Settings Dashboard**: A web-based UI accessible at the root path (`GET /`) for server configuration, Google Workspace authentication (OAuth2 for Gmail), and Google Sheets selection.
- **Tool Modules**: Tools are organized into `sheets.py` (CRM and generic sheets), `gmail.py` (email communication), `workspace.py` (document/spreadsheet creation and auditing), `cache.py` (agent cache operations), and `main.py` (system health).
- **Credential Management**: All sensitive credentials, tokens, and settings are stored securely in a PostgreSQL database (`app_settings` table) rather than local files. This includes service account JSON, OAuth client configurations, and Gmail OAuth tokens.
- **Google API Clients**: Dedicated client wrappers (`sheets_client.py`, `gmail_client.py`, `docs_client.py`) handle interactions with Google APIs, incorporating features like caching and rate limiting.
- **Authentication Flows**: Supports various Gmail authentication methods including OAuth2 (Path C), domain-wide delegation (Path A), and SMTP fallback (Path B). OAuth2 flow is fully database-backed, avoiding file dependencies.
- **Audit Logging**: A 5-stage audit log with an in-memory ring buffer (`audit_logger.py`) tracks tool executions and system events.
- **Agent Cache**: Thread-safe in-memory cache (`services/cache.py`) with TTL expiration (30min default), LRU eviction (10,000 entry max), namespace support, and bulk operations. Global singleton shared across all MCP tool calls for cross-request persistence.
- **Health Checks**: Comprehensive test endpoints (`/api/service-account/test`, `/api/mcp-tools/test`, `/api/gmail-test`, `/api/gmail-test/full`, `/api/cache/test`, `/api/crm-contacts/test`) are available to verify connectivity and functionality of integrated Google services, MCP tools, the agent cache pipeline, and all CRM contact management operations.
- **Soft Deletion**: CRM contact deletion is implemented as a soft-delete, moving contacts to a "Deleted" tab in the Google Sheet.
- **Configuration**: Configuration parameters are loaded with a priority order: environment variables > database settings > local files.

### Feature Specifications
- **CRM Contact Tools (8)**: Manage contacts (list, get, add, update, delete, search, add note, get with emails).
- **Generic Sheet Tools (7)**: Perform spreadsheet operations (read/write range, append rows, read all, list/create/delete tabs).
- **Gmail Tools (7)**: Handle email communication (send, search, get, reply, draft, log to contact, get contact with emails).
- **Workspace Tools (4)**: Create Google Sheets spreadsheets and Google Docs documents, append/read document content.
- **Cache Tools (5)**: Put, get, list, delete cache entries and view cache statistics.
- **Audit Tools (3)**: Retrieve audit logs, trace requests, confirm email delivery.
- **System Tool (1)**: `system_health_check` to verify connectivity to all Google services.

### MCP Endpoint Security
- **OAuth2 Protection**: When `MCP_CLIENT_ID` and `MCP_CLIENT_SECRET` Replit Secrets are set, the `/mcp` endpoint requires Bearer token authentication.
- **Supported Grant Types**: Authorization Code + PKCE (for Claude/ChatGPT), Client Credentials (for server-to-server).
- **Dev vs Production**: `_is_dev_request()` in `main.py` checks `REPLIT_DEPLOYMENT` and `REPLIT_DEV_DOMAIN` env vars (not Host header). Credential generation and Client ID visibility are restricted to development environments only.
- **Token Lifecycle**: Access tokens expire in 1 hour; authorization codes expire in 5 minutes and are single-use.
- **Token Rate Limiting**: `/token` endpoint rate-limited to 10 requests/minute per IP.
- **OAuth2 Endpoints**: `/.well-known/oauth-authorization-server`, `/authorize`, `/token`, `/register`.
- **Redirect URI Validation**: `/authorize` rejects non-HTTPS redirect URIs (except http://localhost for dev) and blocks dangerous schemes (javascript:, data:, etc.).
- **`/register` Protection**: Requires Bearer token authentication when auth is enabled; returns placeholder when disabled.

### Admin API Security
- **Admin Token**: A random token is generated at server startup and embedded in the Settings page. All POST `/api/*` endpoints require this token via `X-Admin-Token` header.
- **Origin Checking**: POST requests must include a valid `Origin` or `Referer` header matching the server's known domains (REPLIT_DOMAINS, REPLIT_DEV_DOMAIN, or localhost).
- **XSS Prevention**: All user-controlled values in HTML responses are escaped with `html.escape()`.
- **OAuth State**: Per-state unique keys prevent race conditions in concurrent OAuth flows.
- **Constant-Time Comparisons**: All security-sensitive string comparisons use `hmac.compare_digest()`.
- **Token Storage**: Gmail OAuth tokens no longer store the `client_secret`; it's retrieved from config at refresh time.

### GitHub Repository
- **Repo**: `aliomraniH/CRM_MCP`
- **Branch**: `claude/workspace-crm-mcp-server-1Pxss`

## External Dependencies
- **Google Sheets API**: For all spreadsheet-related operations and CRM contact management.
- **Gmail API**: For sending, searching, getting, replying to, and drafting emails.
- **Google Drive API**: Used implicitly for managing Google Sheets and Docs.
- **Google Docs API**: For creating and managing Google Documents.
- **PostgreSQL**: The primary database for storing application settings, credentials, and tokens.