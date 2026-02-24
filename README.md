# Google Workspace CRM MCP Server

A Python MCP (Model Context Protocol) server that acts as a lightweight CRM by integrating **Google Sheets** (contact management & generic spreadsheet ops), **Gmail** (email communication), and **Google Docs** (document creation). Designed for hosting on Replit with Streamable HTTP transport, compatible with both **Claude** and **ChatGPT** as MCP clients.

---

## Features

- **25 MCP tools** for full CRM + workspace workflow
- **Google Sheets**: CRM contacts + generic read/write/append on any range, tab management, and new spreadsheet creation
- **Gmail integration** for sending, searching, reading emails, replying, and drafting
- **Google Docs**: Create new documents, append text, read document content
- **Dual auth paths**: Google Workspace domain-wide delegation (Path A) or SMTP fallback for personal Gmail (Path B)
- **Streamable HTTP transport** for remote hosting on Replit
- **Full audit logging**: Every tool call is tracked through 5 stages (received, API call, Google validated, result delivered, delivery confirmed)
- **Connectivity testing**: Startup health checks + on-demand `system_health_check` tool validates all services before accepting commands
- **Rate limiting & caching** to stay within Google API quotas
- **Pydantic validation** on all tool inputs

---

## MCP Tools (25 total)

### CRM Contact Management (7 tools)

| Tool | Description | R/W |
|------|-------------|-----|
| `crm_list_contacts` | List all contacts with optional field filtering | Read |
| `crm_get_contact` | Get a single contact by email or row number | Read |
| `crm_add_contact` | Add a new contact to the CRM | Write |
| `crm_update_contact` | Update an existing contact's fields | Write |
| `crm_delete_contact` | Soft-delete a contact (moves to "Deleted" sheet) | Destructive |
| `crm_search_contacts` | Full-text search across all contact fields | Read |
| `crm_add_note` | Append a timestamped note to a contact | Write |

### Google Sheets Operations (7 tools)

| Tool | Description | R/W |
|------|-------------|-----|
| `sheets_read_range` | Read data from a specific A1 range | Read |
| `sheets_write_range` | Write a 2D array to a specific A1 range | Write |
| `sheets_append_rows` | Append rows to the end of a sheet tab | Write |
| `sheets_read_all` | Read all data from an entire sheet tab | Read |
| `sheets_list_tabs` | List all worksheet tabs with dimensions | Read |
| `sheets_create_tab` | Create a new worksheet tab with optional headers | Write |
| `sheets_delete_tab` | Delete a worksheet tab (permanent, requires confirm) | Destructive |

### Google Workspace File Creation (4 tools)

| Tool | Description | R/W |
|------|-------------|-----|
| `sheets_create_spreadsheet` | Create a brand new Google Sheets file | Write |
| `docs_create_document` | Create a new Google Doc with optional initial text | Write |
| `docs_append_text` | Append text to an existing Google Doc | Write |
| `docs_read_document` | Read the full text of a Google Doc | Read |

### Email Communication (5 tools)

| Tool | Description | R/W |
|------|-------------|-----|
| `gmail_send_email` | Send an email (plain text or HTML) | Write |
| `gmail_search_emails` | Search emails using Gmail query syntax | Read |
| `gmail_get_email` | Get full email content by message ID | Read |
| `gmail_send_reply` | Reply to an existing email thread | Write |
| `gmail_draft_email` | Create a draft email without sending | Write |

### CRM Workflow (2 tools)

| Tool | Description | R/W |
|------|-------------|-----|
| `crm_log_email_to_contact` | Log an email interaction on a contact's record | Write |
| `crm_get_contact_with_emails` | Get contact profile + recent email history | Read |

### System & Audit (4 tools)

| Tool | Description | R/W |
|------|-------------|-----|
| `system_health_check` | Test connectivity to all Google services | Read |
| `audit_get_logs` | Query the audit log (filter by tool, stage, errors) | Read |
| `audit_trace_request` | Get the full lifecycle trace of a request by ID | Read |
| `audit_confirm_delivery` | Confirm the chat agent received a tool result | Write |

---

## Audit Logging System

Every tool call is tracked through a 5-stage lifecycle:

```
1. REQUEST_RECEIVED   → Incoming tool invocation from the chat agent
2. API_CALL           → Each Google API / SMTP call made by the server
3. GOOGLE_VALIDATED   → Confirmation the action landed on the Google side
4. RESULT_DELIVERED   → Response payload returned to the chat agent
5. DELIVERY_CONFIRMED → (Optional) Chat agent confirmed receipt
```

Every tool response includes an `_audit` field with the `request_id`:

```json
{
  "contact": { ... },
  "message": "Contact added at row 5.",
  "_audit": { "request_id": "a1b2c3d4e5f6..." }
}
```

Use `audit_trace_request` with the request_id to see the full lifecycle. Use `audit_get_logs` to browse recent activity, filter by tool name, stage, or errors.

---

## Connectivity Testing

The server validates all service connections at startup and reports status:

```
[OK]   service_account: email=your-sa@your-project.iam.gserviceaccount.com project=your-project
[OK]   google_sheets: spreadsheet='CRM Data' tabs=['Sheet1', 'Deleted']
[OK]   google_drive: authenticated as your-sa@your-project.iam.gserviceaccount.com
[OK]   google_docs: Docs API service initialized successfully
[OK]   gmail_api: Skipped — SMTP fallback mode is active
[OK]   smtp: SMTP login successful for your-email@gmail.com
Connectivity: OK (6/6 passed, 1234.56ms)
```

Status levels:
- **ok**: All services connected
- **degraded**: Non-critical services have issues (e.g., Gmail API unavailable but SMTP works)
- **critical**: Core services failed (service account or Google Sheets) — tools will not work

Use the `system_health_check` tool at any time to re-run all checks from the chat interface.

---

## Google Sheet Schema

Create a Google Sheet and format the first row as headers:

| Column | Header | Example |
|--------|--------|---------|
| A | first_name | Ali |
| B | last_name | Smith |
| C | email | ali@example.com |
| D | phone | +1-555-0123 |
| E | company | OPTT Health |
| F | role | CEO |
| G | status | lead |
| H | notes | [2025-02-19] Initial outreach... |
| I | created_at | 2025-02-19T10:00:00Z |
| J | updated_at | 2025-02-19T10:00:00Z |

Valid `status` values: `lead`, `prospect`, `customer`, `churned`

**Important:** Share the Google Sheet with your service account email (shown in the Settings UI after uploading the service account JSON). Give it **Editor** access.

---

## Setup Instructions

### 1. Google Cloud Configuration

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Select the project associated with your service account
3. Enable the following APIs:
   - Google Sheets API
   - Google Drive API
   - Gmail API
   - Google Docs API
4. Download the service account JSON key (or copy the existing one)

### 2. Gmail Auth — Choose Your Path

**Path A — Google Workspace (recommended):**
If your Gmail is on a Workspace domain (e.g., `user@yourdomain.com`):

1. Go to Google Workspace Admin Console → Security → API Controls → Domain-wide Delegation
2. Add the service account client ID with these scopes:
   - `https://www.googleapis.com/auth/gmail.send`
   - `https://www.googleapis.com/auth/gmail.readonly`
   - `https://www.googleapis.com/auth/gmail.compose`
3. Set `USE_SMTP_FALLBACK=false` and `DELEGATED_USER_EMAIL=user@yourdomain.com`

**Path B — Personal Gmail (SMTP fallback):**
If you use a personal `@gmail.com` account:

1. Enable 2-Step Verification on your Google Account
2. Generate an App Password at https://myaccount.google.com/apppasswords
3. Set `USE_SMTP_FALLBACK=true`, `GMAIL_ADDRESS=your@gmail.com`, `GMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx`

### 3. Replit Secrets

Add these as Replit Secrets (Tools → Secrets):

| Secret | Required | Description |
|--------|----------|-------------|
| `GOOGLE_SERVICE_ACCOUNT_JSON` | Yes | Full JSON key content (paste entire JSON) |
| `SPREADSHEET_ID` | Yes | Google Sheet ID from the URL |
| `DELEGATED_USER_EMAIL` | Path A | Email to impersonate for Gmail API |
| `USE_SMTP_FALLBACK` | Yes | `"true"` or `"false"` |
| `GMAIL_ADDRESS` | Path B | Gmail address for SMTP sending |
| `GMAIL_APP_PASSWORD` | Path B | Gmail App Password for SMTP |
| `MCP_SERVER_PORT` | No | Default: `8080` |

### 4. Google Sheet Setup

1. Create a new Google Sheet
2. Add the header row exactly as shown in the schema above
3. Copy the Sheet ID from the URL: `https://docs.google.com/spreadsheets/d/{THIS_PART}/edit`
4. Share the sheet with the service account email (Editor access)
5. Set the `SPREADSHEET_ID` secret in Replit

### 5. Deploy on Replit

1. Fork or import this repository into Replit
2. Configure all secrets as described above
3. Click **Run** — the server starts on port 8080
4. On startup, connectivity checks run automatically and log results
5. Your MCP endpoint URL will be: `https://your-repl-name.your-username.repl.co/mcp`

---

## Connecting to MCP Clients

### Claude Desktop

Add to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "google-workspace-crm": {
      "url": "https://your-repl-name.your-username.repl.co/mcp"
    }
  }
}
```

### Claude Code (CLI)

```bash
claude mcp add google-workspace-crm --transport http https://your-repl-name.your-username.repl.co/mcp
```

### ChatGPT (Custom GPT Actions / MCP Plugin)

ChatGPT supports MCP servers via its plugin/actions system. To connect:

1. In your Custom GPT configuration, go to **Actions**
2. Import the MCP endpoint: `https://your-repl-name.your-username.repl.co/mcp`
3. ChatGPT will auto-discover the available tools via the Streamable HTTP protocol
4. Alternatively, you can use an MCP-to-OpenAPI bridge like [mcp-openapi-proxy](https://github.com/stainless-api/mcp-openapi-proxy) to expose the tools as an OpenAPI schema that ChatGPT natively consumes

### Any MCP-Compatible Client

The server uses **Streamable HTTP** transport. Any MCP client that supports this transport can connect using:

```
Endpoint: https://your-repl-name.your-username.repl.co/mcp
Transport: Streamable HTTP
```

---

## Local Development

```bash
# Install dependencies
pip install -r requirements.txt

# Set environment variables (or use a .env file)
export GOOGLE_SERVICE_ACCOUNT_JSON='{"type":"service_account",...}'
export SPREADSHEET_ID='your-sheet-id'
export USE_SMTP_FALLBACK='true'
export GMAIL_ADDRESS='your@gmail.com'
export GMAIL_APP_PASSWORD='xxxx xxxx xxxx xxxx'

# Run the server
python main.py
```

The server will start on `http://0.0.0.0:8080` with the MCP endpoint at `/mcp`.

---

## Project Structure

```
├── main.py                     # MCP server entry point (25 tools, startup health check)
├── config.py                   # Environment config loader
├── requirements.txt            # Python dependencies
├── .replit                     # Replit run configuration
├── replit.nix                  # Nix packages for Replit
├── tools/
│   ├── __init__.py
│   ├── sheets.py               # CRM tools (7) + generic sheet tools (7) — all audit-logged
│   ├── gmail.py                # Gmail tools (5) + workflow tools (2) — all audit-logged
│   └── workspace.py            # Spreadsheet/Doc creation (4) + audit tools (3)
├── services/
│   ├── __init__.py
│   ├── google_auth.py          # Service account credential loading (Sheets, Drive, Gmail, Docs)
│   ├── sheets_client.py        # gspread client with caching, rate limiting, generic ops
│   ├── gmail_client.py         # Gmail API / SMTP client wrapper
│   ├── docs_client.py          # Google Docs + new spreadsheet creation via Drive API
│   ├── audit_logger.py         # 5-stage audit log with in-memory ring buffer
│   └── health_check.py         # Connectivity testing for all Google services
└── models/
    ├── __init__.py
    └── contact.py              # Pydantic models
```

---

## Rate Limits & Caching

- Google Sheets API: 60 requests/minute (gspread default) — the server enforces this with a token-bucket rate limiter at 55/min
- Sheet data is cached for 30 seconds to minimize API calls on repeated list/search operations
- Audit log keeps last 500 entries in an in-memory ring buffer
- All timestamps are ISO 8601 UTC

---

## License

MIT
