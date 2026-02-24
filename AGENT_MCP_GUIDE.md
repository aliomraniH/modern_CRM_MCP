# Agent Guide: Connecting to the Google Workspace CRM MCP Server

This guide explains how to connect AI agents (Claude, ChatGPT, or custom MCP clients) to this MCP server and use its 25 tools for CRM operations, email, and document management.

---

## Quick Start

### MCP Endpoint
```
POST https://<your-replit-hostname>/mcp
```

The exact URL is displayed on the Settings dashboard at the root path (`/`). It follows the pattern:
```
https://<repl-slug>.<username>.repl.co/mcp
```
Or for deployed Repls:
```
https://<custom-domain>/mcp
```

### Transport Protocol
This server uses **Streamable HTTP** transport (the current MCP standard). All communication happens via `POST /mcp` using JSON-RPC 2.0 over HTTP.

---

## Connecting from Claude Desktop

Add this to your Claude Desktop MCP config file (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "google-workspace-crm": {
      "url": "https://<your-replit-hostname>/mcp"
    }
  }
}
```

On macOS, the config file is located at:
```
~/Library/Application Support/Claude/claude_desktop_config.json
```

On Windows:
```
%APPDATA%\Claude\claude_desktop_config.json
```

After saving, restart Claude Desktop. The 25 CRM tools will appear in Claude's tool list.

---

## Connecting from ChatGPT

1. Go to ChatGPT settings → **Actions** or **MCP Servers**
2. Add a new MCP server
3. Enter the endpoint URL: `https://<your-replit-hostname>/mcp`
4. ChatGPT will discover all 25 tools automatically

---

## Connecting from a Custom MCP Client

### Python Example (using the `mcp` library)

```python
from mcp.client.streamable_http import streamablehttp_client
from mcp import ClientSession

async def connect():
    async with streamablehttp_client("https://<your-replit-hostname>/mcp") as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # List all available tools
            tools = await session.list_tools()
            for tool in tools.tools:
                print(f"{tool.name}: {tool.description}")

            # Call a tool
            result = await session.call_tool("crm_list_contacts", {"limit": 10})
            print(result)
```

### Raw HTTP Example (curl)

```bash
# Initialize session
curl -X POST https://<your-replit-hostname>/mcp \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
      "protocolVersion": "2025-03-26",
      "capabilities": {},
      "clientInfo": {"name": "my-agent", "version": "1.0"}
    }
  }'

# The response includes a Mcp-Session-Id header — use it in subsequent requests

# List tools
curl -X POST https://<your-replit-hostname>/mcp \
  -H "Content-Type: application/json" \
  -H "Mcp-Session-Id: <session-id-from-init>" \
  -d '{
    "jsonrpc": "2.0",
    "id": 2,
    "method": "tools/list",
    "params": {}
  }'

# Call a tool
curl -X POST https://<your-replit-hostname>/mcp \
  -H "Content-Type: application/json" \
  -H "Mcp-Session-Id: <session-id-from-init>" \
  -d '{
    "jsonrpc": "2.0",
    "id": 3,
    "method": "tools/call",
    "params": {
      "name": "crm_list_contacts",
      "arguments": {"limit": 5}
    }
  }'
```

---

## Available Tools (25 Total)

### CRM Contact Management (8 tools)

| Tool | What It Does | Key Parameters |
|------|-------------|----------------|
| `crm_list_contacts` | List all contacts | `limit` (default 100), `offset` |
| `crm_get_contact` | Get one contact by row | `row_number` |
| `crm_add_contact` | Add a new contact | `first_name`, `last_name`, `email`, `company`, `linkedin`, `status` |
| `crm_update_contact` | Update contact fields | `row_number` + any fields to change |
| `crm_delete_contact` | Soft-delete (moves to Deleted tab) | `row_number` |
| `crm_search_contacts` | Search by any field | `query`, `field` (optional) |
| `crm_add_note` | Add timestamped note | `row_number`, `note` |
| `crm_get_contact_with_emails` | Contact + email history | `row_number` |

### Google Sheets Operations (7 tools)

| Tool | What It Does | Key Parameters |
|------|-------------|----------------|
| `sheets_read_range` | Read a cell range | `range_notation` (e.g., "A1:C10"), `sheet_name` |
| `sheets_write_range` | Write to a cell range | `range_notation`, `values` (2D array), `sheet_name` |
| `sheets_append_rows` | Append rows to end | `rows` (2D array), `sheet_name` |
| `sheets_read_all` | Read entire tab | `sheet_name` |
| `sheets_list_tabs` | List all tabs | (none) |
| `sheets_create_tab` | Create new tab | `name`, `rows`, `cols`, `headers` |
| `sheets_delete_tab` | Delete a tab | `name` |

### Gmail (7 tools)

| Tool | What It Does | Key Parameters |
|------|-------------|----------------|
| `gmail_send_email` | Send email | `to`, `subject`, `body`, `cc`, `bcc` |
| `gmail_search_emails` | Search inbox | `query` (Gmail search syntax), `max_results` |
| `gmail_get_email` | Read full email | `email_id` |
| `gmail_send_reply` | Reply to thread | `email_id`, `body` |
| `gmail_draft_email` | Create draft | `to`, `subject`, `body` |
| `crm_log_email_to_contact` | Log email to contact | `row_number`, `email_id` |
| `crm_get_contact_with_emails` | Contact + emails | `row_number` |

### Google Docs & Drive (4 tools)

| Tool | What It Does | Key Parameters |
|------|-------------|----------------|
| `sheets_create_spreadsheet` | Create new spreadsheet | `title`, `sheet_names` |
| `docs_create_document` | Create new Google Doc | `title`, `content` |
| `docs_append_text` | Append to existing Doc | `document_id`, `text` |
| `docs_read_document` | Read Doc content | `document_id` |

### Audit & System (4 tools)

| Tool | What It Does | Key Parameters |
|------|-------------|----------------|
| `audit_get_logs` | Get audit log entries | `limit`, `tool_filter`, `status_filter` |
| `audit_trace_request` | Trace request by ID | `request_id` |
| `audit_confirm_delivery` | Confirm email delivery | `request_id` |
| `system_health_check` | Test all Google services | (none) |

---

## Tool Response Format

Every tool response includes a `request_id` for traceability:

```json
{
  "request_id": "abc123-def456",
  "contacts": [...],
  "total": 19
}
```

Use `audit_trace_request` with the `request_id` to get detailed execution logs for any operation.

---

## Common Agent Workflows

### Workflow 1: Look Up and Email a Contact
```
1. crm_search_contacts(query="John Smith")
2. crm_get_contact(row_number=5)
3. gmail_send_email(to="john@example.com", subject="Follow up", body="...")
4. crm_log_email_to_contact(row_number=5, email_id="<from send result>")
5. crm_add_note(row_number=5, note="Sent follow-up email")
```

### Workflow 2: Daily Contact Report
```
1. crm_list_contacts(limit=100)
2. docs_create_document(title="Daily CRM Report - 2026-02-24", content="...")
3. gmail_send_email(to="manager@company.com", subject="Daily Report", body="...")
```

### Workflow 3: Spreadsheet Data Analysis
```
1. sheets_list_tabs()
2. sheets_read_all(sheet_name="Sales Data")
3. sheets_create_tab(name="Analysis", headers=["Metric", "Value"])
4. sheets_append_rows(rows=[["Total Contacts", "150"], ["Active", "89"]], sheet_name="Analysis")
```

### Workflow 4: Check System Health
```
1. system_health_check()
   → Returns status of: Sheets, Drive, Docs, Gmail OAuth, Gmail API, SMTP
```

---

## Prerequisites & Setup

Before agents can use the MCP tools, the server must be configured:

### 1. Service Account (Required for Sheets/Drive/Docs)
- Upload a Google Cloud service account JSON via the Settings UI, or set the `GOOGLE_SERVICE_ACCOUNT_JSON` environment variable
- The service account needs: Google Sheets API, Google Drive API, Google Docs API enabled in the GCP project
- Share your CRM spreadsheet with the service account email as an editor

### 2. Select a CRM Spreadsheet (Required for CRM tools)
- Use the Settings UI to browse and select a Google Sheet
- Or set the `SPREADSHEET_ID` environment variable
- The first tab is used as the CRM contacts database
- Expected columns: First Name, Last Name, Email, Company, LinkedIn, Status

### 3. Gmail Setup (Required for email tools)
Choose one method:
- **OAuth2 (Recommended)**: Upload OAuth client credentials in Settings UI → click "Authorize Gmail" → complete browser flow
- **Domain Delegation**: Set `DELEGATED_USER_EMAIL` env var (requires Google Workspace admin)
- **SMTP Fallback**: Set `USE_SMTP_FALLBACK=true`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` env vars

### 4. Verify Setup
- Visit the Settings UI at `/` to check all status badges
- Click "Test Connection" to verify service account access
- Click "Test MCP Tools" to run the full 8-step Sheets integration test
- Click "Test Send & Reply" to run the 7-step Gmail test (sends a test email to the connected account, verifies delivery, sends reply, checks thread)
- Use the `system_health_check` MCP tool from your agent

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Agent can't connect to `/mcp` | Verify the server is running, check the URL includes `/mcp` path |
| "No spreadsheet selected" | Select a sheet in the Settings UI or set `SPREADSHEET_ID` env var |
| "PermissionError" on sheet access | Share the spreadsheet with the service account email as editor |
| Gmail tools fail | Check Gmail authorization status in Settings UI, re-authorize if needed |
| Rate limit errors | Built-in rate limiter handles 55 req/min; reduce batch sizes if hitting limits |
| Stale data | Sheet data is cached for 30 seconds; wait and retry for fresh reads |
| Tool not found | Run `system_health_check` first to verify connectivity |

---

## Rate Limits & Caching

- **Google Sheets API**: Rate-limited to 55 requests/minute (server-side limiter)
- **Sheet Data Cache**: 30-second TTL — reads within 30s return cached data
- **MCP Sessions**: Stateful, persist until client disconnects or timeout
- **Audit Logs**: In-memory ring buffer (last 1000 entries), not persisted across restarts
