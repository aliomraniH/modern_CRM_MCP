# Google Workspace CRM MCP Server

## Overview
A Python MCP (Model Context Protocol) server acting as a lightweight CRM. Integrates Google Sheets (contact management & spreadsheet ops), Gmail (email communication), and Google Docs (document creation). Uses Streamable HTTP transport, compatible with Claude and ChatGPT as MCP clients.

Includes a web-based Settings dashboard at the root path (/) for configuration, OAuth2 Gmail authorization, and Google Sheets selection.

## Current State
- 25 MCP tools registered across 3 tool modules
- Server runs on port 5000 via Streamable HTTP (Uvicorn + Starlette)
- MCP endpoint: `POST /mcp` (Streamable HTTP transport)
- Settings UI: `GET /` (root path)
- Gmail supports OAuth2 browser authorization (Path C), domain-wide delegation (Path A), and SMTP fallback (Path B)
- Service account JSON uploadable via Settings UI (stored in PostgreSQL) or via env var / file
- All credentials/tokens/settings stored in PostgreSQL (app_settings table)
- Service account connected: `your-sa@your-project.iam.gserviceaccount.com`
- Google Sheets API enabled, service account has editor access to CRM spreadsheet

## How MCP Works

### Protocol Overview
MCP (Model Context Protocol) is an open standard that allows AI agents (Claude, ChatGPT, custom agents) to interact with external tools and data sources through a standardized interface. This server exposes 25 tools that agents can discover and call.

### Transport: Streamable HTTP
This server uses **Streamable HTTP** transport (the modern MCP transport, replacing the older SSE transport):
- Single endpoint: `POST /mcp`
- Clients send JSON-RPC requests to `/mcp`
- Server responds with JSON-RPC results
- Supports session management via `Mcp-Session-Id` header
- Stateful sessions with lifecycle: `initialize` → tool calls → `close`

### MCP Session Lifecycle
1. **Initialize**: Client sends `initialize` request → server returns capabilities and tool list
2. **Tool Discovery**: Client receives the list of 25 available tools with descriptions and parameter schemas
3. **Tool Calls**: Client sends `tools/call` requests with tool name and arguments → server executes and returns results
4. **Session End**: Client closes session or session times out

### Server Architecture
```
Client (Claude/ChatGPT/Agent)
    ↓ POST /mcp (JSON-RPC over HTTP)
Starlette App (port 5000)
    ├── /mcp → StreamableHTTPASGIApp → FastMCP → Tool handlers
    ├── /   → Settings UI (HTML/CSS/JS)
    └── /api/* → REST API endpoints for configuration
```

The server uses FastMCP (from the `mcp` library) which:
- Registers tools with type-safe parameter schemas (via Python type hints)
- Handles JSON-RPC protocol framing
- Manages session state via `StreamableHTTPSessionManager`
- Auto-generates tool descriptions from docstrings

### MCP Endpoint URL
The full MCP endpoint URL follows the pattern:
```
https://<replit-hostname>/mcp
```
This URL is displayed in the Settings UI and can be copied directly for use in Claude, ChatGPT, or any MCP client.

## All 25 MCP Tools

### CRM Contact Tools (8 tools) — `tools/sheets.py`
| Tool | Description | Parameters |
|------|-------------|------------|
| `crm_list_contacts` | List all contacts from CRM | `limit`, `offset` |
| `crm_get_contact` | Get a single contact by row number | `row_number` |
| `crm_add_contact` | Add a new contact | `first_name`, `last_name`, `email`, `company`, `linkedin`, `status` |
| `crm_update_contact` | Update an existing contact | `row_number`, fields to update |
| `crm_delete_contact` | Soft-delete a contact (moves to "Deleted" tab) | `row_number` |
| `crm_search_contacts` | Search contacts by any field | `query`, `field` |
| `crm_add_note` | Add a timestamped note to a contact | `row_number`, `note` |
| `crm_get_contact_with_emails` | Get contact details + email history | `row_number` |

### Generic Sheet Tools (7 tools) — `tools/sheets.py`
| Tool | Description | Parameters |
|------|-------------|------------|
| `sheets_read_range` | Read a specific cell range | `range_notation`, `sheet_name` |
| `sheets_write_range` | Write data to a specific range | `range_notation`, `values`, `sheet_name` |
| `sheets_append_rows` | Append rows to a sheet | `rows`, `sheet_name` |
| `sheets_read_all` | Read all data from a sheet tab | `sheet_name` |
| `sheets_list_tabs` | List all tabs in the spreadsheet | (none) |
| `sheets_create_tab` | Create a new tab | `name`, `rows`, `cols`, `headers` |
| `sheets_delete_tab` | Delete a tab | `name` |

### Gmail Tools (7 tools) — `tools/gmail.py`
| Tool | Description | Parameters |
|------|-------------|------------|
| `gmail_send_email` | Send an email | `to`, `subject`, `body`, `cc`, `bcc` |
| `gmail_search_emails` | Search emails by query | `query`, `max_results` |
| `gmail_get_email` | Get full email content by ID | `email_id` |
| `gmail_send_reply` | Reply to an email thread | `email_id`, `body` |
| `gmail_draft_email` | Create a draft email | `to`, `subject`, `body` |
| `crm_log_email_to_contact` | Log an email interaction to contact notes | `row_number`, `email_id` |
| `crm_get_contact_with_emails` | Get contact + recent email history | `row_number` |

### Workspace Tools (4 tools) — `tools/workspace.py`
| Tool | Description | Parameters |
|------|-------------|------------|
| `sheets_create_spreadsheet` | Create a new Google Sheets spreadsheet | `title`, `sheet_names` |
| `docs_create_document` | Create a new Google Doc | `title`, `content` |
| `docs_append_text` | Append text to an existing Doc | `document_id`, `text` |
| `docs_read_document` | Read content from a Google Doc | `document_id` |

### Audit Tools (3 tools) — `tools/workspace.py`
| Tool | Description | Parameters |
|------|-------------|------------|
| `audit_get_logs` | Get recent audit log entries | `limit`, `tool_filter`, `status_filter` |
| `audit_trace_request` | Trace a specific request by ID | `request_id` |
| `audit_confirm_delivery` | Confirm an email was delivered | `request_id` |

### System Tool (1 tool) — `main.py`
| Tool | Description | Parameters |
|------|-------------|------------|
| `system_health_check` | Test connectivity to all Google services | (none) |

## Test Endpoints

### Service Account Test — `GET /api/service-account/test`
Tests connectivity to Google APIs using the configured service account:
- **Sheets**: Opens the selected CRM spreadsheet and lists tabs (skipped if no sheet selected)
- **Drive**: Lists accessible files as proof of connectivity
- **Docs**: Verifies Docs API service initialization
- Returns status for each service: `ok`, `skipped`, or `error` with details

### MCP Tools Test — `GET /api/mcp-tools/test`
Comprehensive end-to-end integration test that exercises the full Sheets workflow:
1. **Open Spreadsheet** — Opens the selected CRM spreadsheet by ID
2. **List All Tabs** — Enumerates all tabs in the spreadsheet
3. **Read First 2 Rows** — Reads header row + first data row from the first tab
4. **Create Test Tab** — Creates a temporary `_MCP_Test_Tab` with headers
5. **Write Sample Data** — Appends 3 rows of test data (Alice, Bob, Carol)
6. **Read Back Test Data** — Reads all data from the test tab to verify writes
7. **Delete Test Tab** — Removes the temporary tab
8. **Verify Cleanup** — Confirms the test tab no longer exists

Returns step-by-step results with pass/fail status and data previews. Available as a green "Test MCP Tools" button in the Settings UI when a spreadsheet is selected.

### Gmail Test — `GET /api/gmail-test`
Tests Gmail connectivity using whatever auth method is configured (OAuth2, delegation, or SMTP).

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
  sheets.py             - CRM tools (8) + generic sheet tools (7)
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
- **Table: app_settings** — Key-value store for credentials and settings
  - `key` (TEXT, primary key) — Setting identifier
  - `value` (JSONB) — Setting value
  - `updated_at` (TIMESTAMPTZ) — Last update timestamp
  - Keys used: `service_account_json`, `oauth_client_config`, `gmail_oauth_tokens`, `selected_spreadsheet`, `oauth_state`

### Configuration
Configuration is read from environment variables OR the Settings UI (database).
Priority order: env var > database > file.

- **Service Account**: `GOOGLE_SERVICE_ACCOUNT_JSON` env var OR uploaded via Settings UI (stored in PostgreSQL) OR `data/service_account.json` file
- **Spreadsheet**: `SPREADSHEET_ID` env var OR selected via Settings UI (stored in PostgreSQL)
- **Gmail OAuth**: Configured via Settings UI (credentials stored in PostgreSQL)
- **SMTP Fallback**: `USE_SMTP_FALLBACK`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` env vars
- **Domain Delegation**: `DELEGATED_USER_EMAIL` env var

### API Endpoints
| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Settings dashboard |
| `GET` | `/api/status` | Server status JSON |
| `POST` | `/api/service-account` | Upload service account JSON |
| `GET` | `/api/service-account/info` | Get service account info (email, source) |
| `GET` | `/api/service-account/test` | Test service account connectivity |
| `POST` | `/api/service-account/delete` | Remove service account from database |
| `GET` | `/api/mcp-tools/test` | Run MCP tools integration test |
| `POST` | `/api/oauth-client` | Save OAuth2 client credentials |
| `POST` | `/api/oauth-client/delete` | Remove OAuth client config |
| `GET` | `/api/oauth-client/info` | Get OAuth client summary |
| `GET` | `/auth/gmail` | Start Gmail OAuth2 flow |
| `GET` | `/auth/callback` | OAuth2 callback handler |
| `POST` | `/api/gmail-disconnect` | Remove Gmail OAuth tokens |
| `GET` | `/api/gmail-test` | Test Gmail connectivity |
| `GET` | `/api/sheets` | List available spreadsheets |
| `POST` | `/api/select-sheet` | Select a spreadsheet for CRM |
| `GET` | `/api/sheet-tabs` | Get tabs for a spreadsheet |
| `POST` | `/mcp` | MCP Streamable HTTP endpoint |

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
- MCP session manager initialized via asynccontextmanager lifespan for proper startup/shutdown

## Recent Changes
- 2026-02-24: Added MCP tools integration test endpoint (GET /api/mcp-tools/test) with 8-step workflow
- 2026-02-24: Added "Test MCP Tools" button to Settings UI (green, in Google Sheets card)
- 2026-02-24: Added service account connectivity test endpoint (GET /api/service-account/test)
- 2026-02-24: Fixed MCP endpoint routing with StreamableHTTPASGIApp + lifespan management
- 2026-02-24: Fixed sheets browser to use unified service account lookup (env > database > file)
- 2026-02-24: Added "Open in Google Sheets" button for selected spreadsheet
- 2026-02-23: Migrated credential/token storage from JSON files to PostgreSQL database
- 2026-02-23: Rewrote oauth.py to use Flow.from_client_config (DB-backed, no file deps)
- 2026-02-23: Added OAuth JSON file upload option to Settings UI
- 2026-02-20: Added Settings UI with OAuth2 Gmail authorization and Google Sheets browser
- 2026-02-20: Rewrote main.py to use Starlette + Uvicorn (combined web UI + MCP server)
- 2026-02-20: Updated Gmail client to support OAuth2 tokens (Path C)
- 2026-02-20: Updated config.py to support file-based settings alongside env vars
- 2026-02-20: Initial project setup, installed dependencies, configured port 5000
