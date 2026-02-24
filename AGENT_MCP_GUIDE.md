# Agent Guide: Connecting to the Google Workspace CRM MCP Server

This guide explains how to connect AI agents (Claude, ChatGPT, or custom MCP clients) to this MCP server and use its 30 tools for CRM operations, email, document management, and agent caching.

---

## Quick Start

### MCP Endpoint
```
POST https://<your-app-domain>/mcp
```

The exact URL is displayed on the Settings dashboard at the root path (`/`).

### Authentication

If OAuth2 is enabled (recommended), you must authenticate before accessing `/mcp`:

1. **Discover endpoints**: `GET /.well-known/oauth-authorization-server`
2. **Get a token**: `POST /token` with `grant_type=client_credentials`, `client_id`, and `client_secret`
3. **Access MCP**: Include `Authorization: Bearer <token>` on all `/mcp` requests

Claude and ChatGPT handle this automatically when you provide the Client ID and Secret in their MCP connector settings.

### Transport Protocol
This server uses **Streamable HTTP** transport (the current MCP standard). All communication happens via `POST /mcp` using JSON-RPC 2.0 over HTTP.

---

## Connecting from Claude

### Claude Web / Desktop App
1. Go to Settings → MCP Servers → Add Server
2. Enter the MCP endpoint URL: `https://<your-app-domain>/mcp`
3. Expand **Advanced Settings**
4. Enter your `MCP_CLIENT_ID` as OAuth Client ID
5. Enter your `MCP_CLIENT_SECRET` as OAuth Client Secret
6. Claude will auto-discover all 30 tools

### Claude Desktop (Config File)

Add to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "google-workspace-crm": {
      "url": "https://<your-app-domain>/mcp"
    }
  }
}
```

On macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
On Windows: `%APPDATA%\Claude\claude_desktop_config.json`

After saving, restart Claude Desktop. The 30 CRM tools will appear in Claude's tool list.

### Claude Code (CLI)

```bash
claude mcp add google-workspace-crm --transport http https://<your-app-domain>/mcp
```

---

## Connecting from ChatGPT

1. Go to ChatGPT settings → **Actions** or **MCP Servers**
2. Add a new MCP server
3. Enter the endpoint URL: `https://<your-app-domain>/mcp`
4. ChatGPT will discover all 30 tools automatically

---

## Connecting from a Custom MCP Client

### Python Example (using the `mcp` library)

```python
from mcp.client.streamable_http import streamablehttp_client
from mcp import ClientSession

async def connect():
    # For authenticated endpoints, include auth headers
    headers = {"Authorization": "Bearer <your-token>"}

    async with streamablehttp_client(
        "https://<your-app-domain>/mcp",
        headers=headers
    ) as (read, write, _):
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

### Getting a Token (for custom clients)

```bash
# Get an access token
curl -X POST https://<your-app-domain>/token \
  -d "grant_type=client_credentials&client_id=YOUR_CLIENT_ID&client_secret=YOUR_CLIENT_SECRET"

# Response:
# {"access_token": "abc123...", "token_type": "bearer", "expires_in": 3600}
```

### Raw HTTP Example (curl)

```bash
# Get token first
TOKEN=$(curl -s -X POST https://<your-app-domain>/token \
  -d "grant_type=client_credentials&client_id=YOUR_ID&client_secret=YOUR_SECRET" \
  | jq -r '.access_token')

# Initialize session
curl -X POST https://<your-app-domain>/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -H "Authorization: Bearer $TOKEN" \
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

# List tools (use Mcp-Session-Id from init response)
curl -X POST https://<your-app-domain>/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Mcp-Session-Id: <session-id-from-init>" \
  -d '{"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}'

# Call a tool
curl -X POST https://<your-app-domain>/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Mcp-Session-Id: <session-id-from-init>" \
  -d '{
    "jsonrpc": "2.0",
    "id": 3,
    "method": "tools/call",
    "params": {"name": "crm_list_contacts", "arguments": {"limit": 5}}
  }'
```

---

## Available Tools (30 Total)

### CRM Contact Management (8 tools)

| Tool | What It Does | Key Parameters |
|------|-------------|----------------|
| `crm_list_contacts` | List contacts with optional filtering | `filter_field`, `filter_value`, `limit` |
| `crm_get_contact` | Get one contact by email or row | `email`, `row_number` |
| `crm_add_contact` | Add a new contact | `first_name`, `last_name`, `email`, `company`, `role`, `status` |
| `crm_update_contact` | Update contact fields | `email` or `row_number` + fields to change |
| `crm_delete_contact` | Soft-delete (moves to Deleted tab) | `email` or `row_number`, `confirm=true` |
| `crm_search_contacts` | Full-text search across all fields | `query`, `limit` |
| `crm_add_note` | Add timestamped note | `email`, `note` |
| `crm_get_contact_with_emails` | Contact + email history | `email`, `email_limit` |

### Google Sheets Operations (7 tools)

| Tool | What It Does | Key Parameters |
|------|-------------|----------------|
| `sheets_read_range` | Read a cell range | `range_notation` (e.g., "A1:C10"), `sheet_name` |
| `sheets_write_range` | Write to a cell range | `range_notation`, `values` (2D array), `sheet_name` |
| `sheets_append_rows` | Append rows to end | `rows` (2D array), `sheet_name` |
| `sheets_read_all` | Read entire tab | `sheet_name` |
| `sheets_list_tabs` | List all tabs | (none) |
| `sheets_create_tab` | Create new tab | `name`, `rows`, `cols`, `headers` |
| `sheets_delete_tab` | Delete a tab | `name`, `confirm=true` |

### Gmail (7 tools)

| Tool | What It Does | Key Parameters |
|------|-------------|----------------|
| `gmail_send_email` | Send email | `to`, `subject`, `body`, `cc`, `bcc` |
| `gmail_search_emails` | Search inbox | `query` (Gmail search syntax), `max_results` |
| `gmail_get_email` | Read full email | `email_id` |
| `gmail_send_reply` | Reply to thread | `email_id`, `body` |
| `gmail_draft_email` | Create draft | `to`, `subject`, `body` |
| `crm_log_email_to_contact` | Log email to contact | `email`, `email_id` |
| `crm_get_contact_with_emails` | Contact + emails | `email`, `email_limit` |

### Google Docs & Drive (4 tools)

| Tool | What It Does | Key Parameters |
|------|-------------|----------------|
| `sheets_create_spreadsheet` | Create new spreadsheet | `title`, `sheet_names` |
| `docs_create_document` | Create new Google Doc | `title`, `content` |
| `docs_append_text` | Append to existing Doc | `document_id`, `text` |
| `docs_read_document` | Read Doc content | `document_id` |

### Agent Cache (5 tools)

| Tool | What It Does | Key Parameters |
|------|-------------|----------------|
| `cache_put` | Store value in cache | `key`, `value`, `ttl_seconds`, `namespace` |
| `cache_get` | Retrieve from cache | `key`, `namespace` |
| `cache_list` | List cache keys | `namespace`, `limit` |
| `cache_delete` | Delete cache entry | `key`, `namespace` |
| `cache_stats` | View cache statistics | (none) |

### Audit & System (4 tools)

| Tool | What It Does | Key Parameters |
|------|-------------|----------------|
| `system_health_check` | Test all Google services | (none) |
| `audit_get_logs` | Get audit log entries | `limit`, `tool_filter`, `status_filter` |
| `audit_trace_request` | Trace request by ID | `request_id` |
| `audit_confirm_delivery` | Confirm delivery | `request_id` |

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
2. crm_get_contact(email="john@example.com")
3. gmail_send_email(to="john@example.com", subject="Follow up", body="...")
4. crm_log_email_to_contact(email="john@example.com", email_id="<from send result>")
5. crm_add_note(email="john@example.com", note="Sent follow-up email")
```

### Workflow 2: Batch Processing with Cache
```
1. crm_list_contacts(limit=50)
2. cache_put(key="batch_contacts", value=<contacts>, namespace="batch")
3. # Process each contact...
4. cache_put(key="results", value=<processed>, namespace="batch")
5. cache_stats()  # Check hit rate
```

### Workflow 3: Daily Contact Report
```
1. crm_list_contacts(limit=100)
2. docs_create_document(title="Daily CRM Report - 2026-02-24", content="...")
3. gmail_send_email(to="manager@company.com", subject="Daily Report", body="...")
```

### Workflow 4: Spreadsheet Data Analysis
```
1. sheets_list_tabs()
2. sheets_read_all(sheet_name="Sales Data")
3. sheets_create_tab(name="Analysis", headers=["Metric", "Value"])
4. sheets_append_rows(rows=[["Total Contacts", "150"], ["Active", "89"]], sheet_name="Analysis")
```

### Workflow 5: Check System Health
```
1. system_health_check()
   → Returns status of: Sheets, Drive, Docs, Gmail OAuth, Gmail API, SMTP
```

---

## OAuth2 Authentication

### Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/.well-known/oauth-authorization-server` | GET | OAuth2 server metadata |
| `/authorize` | GET | Authorization endpoint (PKCE supported) |
| `/token` | POST | Token endpoint (auth code + client credentials) |
| `/register` | POST | Dynamic client registration |

### Token Request (Client Credentials)

```bash
curl -X POST https://<your-app-domain>/token \
  -d "grant_type=client_credentials" \
  -d "client_id=YOUR_CLIENT_ID" \
  -d "client_secret=YOUR_CLIENT_SECRET"
```

### Token Request (Authorization Code)

```bash
curl -X POST https://<your-app-domain>/token \
  -d "grant_type=authorization_code" \
  -d "code=AUTH_CODE" \
  -d "client_id=YOUR_CLIENT_ID" \
  -d "client_secret=YOUR_CLIENT_SECRET" \
  -d "redirect_uri=YOUR_REDIRECT_URI" \
  -d "code_verifier=PKCE_VERIFIER"
```

---

## Prerequisites & Setup

Before agents can use the MCP tools, the server must be configured:

### 1. Service Account (Required for Sheets/Drive/Docs)
- Upload a Google Cloud service account JSON via the Settings UI
- The service account needs: Google Sheets API, Google Drive API, Google Docs API enabled
- Share your CRM spreadsheet with the service account email as an editor

### 2. Select a CRM Spreadsheet (Required for CRM tools)
- Use the Settings UI to browse and select a Google Sheet
- The first tab is used as the CRM contacts database
- Expected columns: first_name, last_name, email, phone, company, role, status, notes, created_at, updated_at

### 3. Gmail Setup (Required for email tools)
Choose one method:
- **OAuth2 (Recommended)**: Upload OAuth client credentials in Settings UI → click "Authorize Gmail" → complete browser flow
- **Domain Delegation**: Set `DELEGATED_USER_EMAIL` env var (requires Google Workspace admin)
- **SMTP Fallback**: Set `USE_SMTP_FALLBACK=true`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` env vars

### 4. MCP Auth (Recommended)
- Generate credentials via the Settings UI (development only)
- Add `MCP_CLIENT_ID` and `MCP_CLIENT_SECRET` as Replit Secrets
- Enter the same credentials in your MCP client's settings

### 5. Verify Setup
- Visit the Settings UI at `/` to check all status badges
- Click "Test Connection" to verify service account access
- Click "Test MCP Tools" to run the 8-step Sheets integration test
- Click "Test CRM Contacts" to run the 10-step CRM contact management test
- Click "Test Send & Reply" to run the 7-step Gmail test
- Click "Test Cache Pipeline" to run the 7-step cache pipeline test
- Click "Test Auth" to verify OAuth2 endpoint protection
- Use the `system_health_check` MCP tool from your agent

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Agent can't connect to `/mcp` | Verify the server is running and URL includes `/mcp` path |
| 401 Unauthorized on `/mcp` | Get a Bearer token from `/token` first, or check credentials |
| "No spreadsheet selected" | Select a sheet in the Settings UI |
| "PermissionError" on sheet access | Share the spreadsheet with the service account email as editor |
| Gmail tools fail | Check Gmail authorization status in Settings UI, re-authorize if needed |
| Rate limit errors | Built-in rate limiter handles 55 req/min; reduce batch sizes |
| Stale data | Sheet data is cached for 30 seconds; wait and retry |
| Tool not found | Run `system_health_check` first to verify connectivity |
| Cache miss | Check TTL — entries expire after 30 minutes by default |

---

## Rate Limits & Caching

- **Google Sheets API**: Rate-limited to 55 requests/minute (server-side limiter)
- **Sheet Data Cache**: 30-second TTL — reads within 30s return cached data
- **Agent Cache**: 30-minute default TTL, 10,000 entry max with LRU eviction
- **OAuth2 Tokens**: 1-hour expiry, authorization codes expire in 5 minutes
- **MCP Sessions**: Stateful, persist until client disconnects or timeout
- **Audit Logs**: In-memory ring buffer (last 500 entries), not persisted across restarts
