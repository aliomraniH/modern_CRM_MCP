# Google Workspace CRM MCP Server

A Python MCP (Model Context Protocol) server that acts as a lightweight CRM by integrating **Google Sheets** (contact management) and **Gmail** (email communication). Designed for hosting on Replit with Streamable HTTP transport, compatible with both **Claude** and **ChatGPT** as MCP clients.

---

## Features

- **14 MCP tools** for full CRM workflow
- **Google Sheets** as the contact database (no external DB needed)
- **Gmail integration** for sending, searching, and reading emails
- **Dual auth paths**: Google Workspace domain-wide delegation (Path A) or SMTP fallback for personal Gmail (Path B)
- **Streamable HTTP transport** for remote hosting on Replit
- **Rate limiting & caching** to stay within Google API quotas
- **Pydantic validation** on all tool inputs

---

## MCP Tools

### Contact Management (Google Sheets)

| Tool | Description |
|------|-------------|
| `crm_list_contacts` | List all contacts with optional field filtering |
| `crm_get_contact` | Get a single contact by email or row number |
| `crm_add_contact` | Add a new contact to the CRM |
| `crm_update_contact` | Update an existing contact's fields |
| `crm_delete_contact` | Soft-delete a contact (moves to "Deleted" sheet) |
| `crm_search_contacts` | Full-text search across all contact fields |
| `crm_add_note` | Append a timestamped note to a contact |

### Email Communication (Gmail)

| Tool | Description |
|------|-------------|
| `gmail_send_email` | Send an email (plain text or HTML) |
| `gmail_search_emails` | Search emails using Gmail query syntax |
| `gmail_get_email` | Get full email content by message ID |
| `gmail_send_reply` | Reply to an existing email thread |
| `gmail_draft_email` | Create a draft email without sending |

### CRM Workflow

| Tool | Description |
|------|-------------|
| `crm_log_email_to_contact` | Log an email interaction on a contact's record |
| `crm_get_contact_with_emails` | Get contact profile + recent email history |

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

**Important:** Share the Google Sheet with the service account email:
```
your-sa@your-project.iam.gserviceaccount.com
```
Give it **Editor** access.

---

## Setup Instructions

### 1. Google Cloud Configuration

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Select the project associated with your service account
3. Enable the following APIs:
   - Google Sheets API
   - Google Drive API
   - Gmail API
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
4. Your MCP endpoint URL will be: `https://your-repl-name.your-username.repl.co/mcp`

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
├── main.py                  # MCP server entry point (Streamable HTTP)
├── config.py                # Environment config loader
├── requirements.txt         # Python dependencies
├── .replit                  # Replit run configuration
├── replit.nix               # Nix packages for Replit
├── tools/
│   ├── __init__.py
│   ├── sheets.py            # Google Sheets CRM tools (7 tools)
│   └── gmail.py             # Gmail + workflow tools (7 tools)
├── services/
│   ├── __init__.py
│   ├── google_auth.py       # Service account credential loading
│   ├── sheets_client.py     # gspread client wrapper with caching
│   └── gmail_client.py      # Gmail API / SMTP client wrapper
└── models/
    ├── __init__.py
    └── contact.py           # Pydantic models
```

---

## Rate Limits & Caching

- Google Sheets API: 60 requests/minute (gspread default) — the server enforces this with a token-bucket rate limiter
- Sheet data is cached for 30 seconds to minimize API calls on repeated list/search operations
- All timestamps are ISO 8601 UTC

---

## License

MIT
