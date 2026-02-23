# Google Workspace CRM MCP Server

## Overview
A Python MCP (Model Context Protocol) server acting as a lightweight CRM. Integrates Google Sheets (contact management & spreadsheet ops), Gmail (email communication), and Google Docs (document creation). Uses Streamable HTTP transport, compatible with Claude and ChatGPT as MCP clients.

Includes a web-based Settings dashboard at the root path (/) for configuration, OAuth2 Gmail authorization, and Google Sheets selection.

## Current State
- 25 MCP tools registered
- Server runs on port 5000 via Streamable HTTP
- MCP endpoint: `/mcp`
- Settings UI: `/` (root path)
- Gmail supports OAuth2 browser authorization (Path C), domain-wide delegation (Path A), and SMTP fallback (Path B)
- Service account JSON stored in data/service_account.json
- All credentials/tokens/settings stored in PostgreSQL (app_settings table)

## Project Architecture

### Tech Stack
- **Language**: Python 3.11
- **Framework**: FastMCP (mcp library) + Starlette + Uvicorn
- **Transport**: Streamable HTTP
- **Database**: PostgreSQL (credential/token/settings storage)
- **APIs**: Google Sheets, Gmail, Google Drive, Google Docs
- **Auth**: Google Service Account + OAuth2 for Gmail (with optional SMTP fallback)

### Directory Structure
```
main.py                 - Combined server entry point (Starlette + MCP)
config.py               - Environment/file-based config loader
requirements.txt        - Python dependencies
tools/
  sheets.py             - CRM tools (7) + generic sheet tools (7)
  gmail.py              - Gmail tools (5) + workflow tools (2)
  workspace.py          - Spreadsheet/Doc creation (4) + audit tools (3)
services/
  google_auth.py        - Service account credential loading
  sheets_client.py      - gspread client with caching, rate limiting
  gmail_client.py       - Gmail API / SMTP / OAuth2 client wrapper
  docs_client.py        - Google Docs + new spreadsheet creation
  audit_logger.py       - 5-stage audit log with in-memory ring buffer
  health_check.py       - Connectivity testing for all Google services
models/
  contact.py            - Pydantic models
web/
  routes.py             - Settings UI routes and API endpoints
  oauth.py              - Gmail OAuth2 flow handler (DB-backed, uses Flow.from_client_config)
  sheets_browser.py     - Google Sheets Drive browser
  settings_store.py     - PostgreSQL-backed settings persistence (app_settings table)
  templates/
    settings.html       - Settings dashboard HTML/CSS/JS
data/                   - (gitignored) Service account JSON only
```

### Database Schema
- **Table: app_settings** - Key-value store for credentials and settings
  - `key` (TEXT, primary key) - Setting identifier
  - `value` (JSONB) - Setting value
  - `updated_at` (TIMESTAMPTZ) - Last update timestamp
  - Keys used: `oauth_client_config`, `gmail_oauth_tokens`, `selected_spreadsheet`, `oauth_state`

### Configuration
Configuration is read from environment variables OR the Settings UI (database):

- **Service Account**: `GOOGLE_SERVICE_ACCOUNT_JSON` env var OR `data/service_account.json` file
- **Spreadsheet**: `SPREADSHEET_ID` env var OR selected via Settings UI (stored in PostgreSQL)
- **Gmail OAuth**: Configured via Settings UI (credentials stored in PostgreSQL)
- **SMTP Fallback**: `USE_SMTP_FALLBACK`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` env vars
- **Domain Delegation**: `DELEGATED_USER_EMAIL` env var

### API Endpoints
- `GET /` - Settings dashboard
- `GET /api/status` - Server status JSON
- `POST /api/oauth-client` - Save OAuth2 client credentials (supports JSON file upload)
- `GET /auth/gmail` - Start Gmail OAuth2 flow
- `GET /auth/callback` - OAuth2 callback handler
- `POST /api/gmail-disconnect` - Remove Gmail OAuth tokens
- `GET /api/sheets` - List available spreadsheets
- `POST /api/select-sheet` - Select a spreadsheet for CRM
- `GET /api/sheet-tabs` - Get tabs for a spreadsheet
- `POST /mcp` - MCP Streamable HTTP endpoint

### Key Design Decisions
- Port defaults to 5000 for Replit accessibility
- Settings UI at root path, MCP endpoint at /mcp
- Uses Starlette to combine web UI with MCP server
- All credentials stored in PostgreSQL (not JSON files) for security and reliability
- OAuth2 flow uses CSRF state parameter validation
- OAuth flow uses Flow.from_client_config (no file dependency)
- Soft-delete contacts (moves to "Deleted" sheet tab)
- Rate limiter at 55 requests/min for Google Sheets API
- 30-second TTL cache for sheet data

## Recent Changes
- 2026-02-23: Migrated credential/token storage from JSON files to PostgreSQL database
- 2026-02-23: Rewrote oauth.py to use Flow.from_client_config (DB-backed, no file deps)
- 2026-02-23: Added OAuth JSON file upload option to Settings UI
- 2026-02-20: Added Settings UI with OAuth2 Gmail authorization and Google Sheets browser
- 2026-02-20: Rewrote main.py to use Starlette + Uvicorn (combined web UI + MCP server)
- 2026-02-20: Updated Gmail client to support OAuth2 tokens (Path C)
- 2026-02-20: Updated config.py to support file-based settings alongside env vars
- 2026-02-20: Initial project setup, installed dependencies, configured port 5000
