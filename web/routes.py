"""Settings UI routes and API endpoints.

All credential/token storage goes through settings_store (PostgreSQL).
"""

import json
import os
import logging
from typing import Optional
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse

from web import settings_store, oauth, sheets_browser

logger = logging.getLogger(__name__)

TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "templates")


def _render_template(name: str, **kwargs) -> str:
    path = os.path.join(TEMPLATE_DIR, name)
    with open(path, "r") as f:
        html = f.read()
    for key, value in kwargs.items():
        html = html.replace(f"{{{{{key}}}}}", str(value))
    return html


def _get_service_account_info() -> Optional[dict]:
    """Check both env var and file for service account info."""
    from config import get_service_account_info
    try:
        return get_service_account_info()
    except EnvironmentError:
        return None


async def settings_page(request: Request):
    sa_info = _get_service_account_info()
    sa_status = "connected" if sa_info else "not_configured"
    sa_email = sa_info.get("client_email", "") if sa_info else ""

    gmail_tokens = settings_store.get_gmail_oauth_tokens()
    gmail_status = "connected" if gmail_tokens else "not_connected"

    selected_sheet = settings_store.get_selected_spreadsheet()
    sheet_status = "selected" if selected_sheet else "not_selected"
    sheet_name = selected_sheet.get("title", "") if selected_sheet else ""
    sheet_id = selected_sheet.get("id", "") if selected_sheet else ""

    oauth_configured = oauth.has_oauth_client_config()

    domain = os.environ.get("REPLIT_DOMAINS", os.environ.get("REPLIT_DEV_DOMAIN", "localhost:5000"))
    mcp_url = f"https://{domain}/mcp"
    redirect_uri = oauth.get_redirect_uri()

    html = _render_template(
        "settings.html",
        sa_status=sa_status,
        sa_email=sa_email,
        gmail_status=gmail_status,
        oauth_configured=str(oauth_configured).lower(),
        sheet_status=sheet_status,
        sheet_name=sheet_name,
        sheet_id=sheet_id,
        mcp_url=mcp_url,
        redirect_uri=redirect_uri,
    )
    return HTMLResponse(html, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


async def api_status(request: Request):
    sa_info = _get_service_account_info()
    gmail_tokens = settings_store.get_gmail_oauth_tokens()
    selected_sheet = settings_store.get_selected_spreadsheet()

    return JSONResponse({
        "service_account": {
            "status": "connected" if sa_info else "not_configured",
            "email": sa_info.get("client_email", "") if sa_info else "",
        },
        "gmail": {
            "status": "connected" if gmail_tokens else "not_connected",
        },
        "spreadsheet": {
            "status": "selected" if selected_sheet else "not_selected",
            "id": selected_sheet.get("id", "") if selected_sheet else "",
            "title": selected_sheet.get("title", "") if selected_sheet else "",
        },
        "oauth_configured": oauth.has_oauth_client_config(),
    })


async def api_save_oauth_client(request: Request):
    try:
        body = await request.json()
        json_file = body.get("json_file")
        if json_file:
            oauth.save_oauth_client_json(json_file)
            return JSONResponse({"status": "saved"})
        client_id = body.get("client_id", "").strip()
        client_secret = body.get("client_secret", "").strip()
        if not client_id or not client_secret:
            return JSONResponse({"error": "Both client_id and client_secret are required"}, status_code=400)
        oauth.save_client_credentials(client_id, client_secret)
        return JSONResponse({"status": "saved"})
    except Exception as e:
        logger.exception("Error saving OAuth client config")
        return JSONResponse({"error": str(e)}, status_code=500)


async def auth_gmail_start(request: Request):
    auth_url, state = oauth.get_authorization_url()
    if not auth_url:
        return JSONResponse({"error": "OAuth client not configured. Save client credentials first."}, status_code=400)
    return RedirectResponse(auth_url)


async def auth_callback(request: Request):
    code = request.query_params.get("code")
    error = request.query_params.get("error")
    state = request.query_params.get("state", "")
    if error:
        return HTMLResponse(f"<html><body><h2>Authorization Failed</h2><p>{error}</p><a href='/'>Back to Settings</a></body></html>")
    if not code:
        return HTMLResponse("<html><body><h2>Missing authorization code</h2><a href='/'>Back to Settings</a></body></html>")
    if not oauth.verify_oauth_state(state):
        return HTMLResponse("<html><body><h2>Invalid state parameter</h2><p>This request may have been tampered with. Please try again.</p><a href='/'>Back to Settings</a></body></html>")
    try:
        oauth.exchange_code_for_tokens(code)
        return RedirectResponse("/?gmail=connected")
    except Exception as e:
        logger.exception("OAuth callback error")
        return HTMLResponse(f"<html><body><h2>Error</h2><p>{e}</p><a href='/'>Back to Settings</a></body></html>")


async def api_gmail_disconnect(request: Request):
    settings_store.clear_gmail_oauth_tokens()
    from services.gmail_client import reset_gmail_oauth_service
    reset_gmail_oauth_service()
    return JSONResponse({"status": "disconnected"})


async def api_list_sheets(request: Request):
    try:
        sheets = sheets_browser.list_spreadsheets()
        return JSONResponse({"sheets": sheets})
    except Exception as e:
        logger.exception("Error listing sheets")
        return JSONResponse({"error": str(e)}, status_code=500)


async def api_select_sheet(request: Request):
    try:
        body = await request.json()
        sheet_id = body.get("id", "").strip()
        sheet_name = body.get("name", "").strip()
        if not sheet_id:
            return JSONResponse({"error": "Sheet ID is required"}, status_code=400)
        settings_store.save_selected_spreadsheet(sheet_id, sheet_name)
        return JSONResponse({"status": "selected", "id": sheet_id, "name": sheet_name})
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


async def api_sheet_tabs(request: Request):
    sheet_id = request.query_params.get("id", "")
    if not sheet_id:
        return JSONResponse({"error": "Sheet ID required"}, status_code=400)
    try:
        tabs = sheets_browser.get_spreadsheet_tabs(sheet_id)
        return JSONResponse({"tabs": tabs})
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)
