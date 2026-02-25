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
from typing import Optional

import uvicorn
from starlette.applications import Starlette
from starlette.routing import Route, Mount
from starlette.middleware import Middleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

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
        "Provides 30 tools for managing contacts, reading/writing spreadsheets, "
        "sending/searching/reading emails, creating documents, audit logging, "
        "and an in-memory cache for fast batch processing. "
        "Every tool response includes a request_id for end-to-end traceability."
    ),
    host="0.0.0.0",
    port=MCP_SERVER_PORT,
)

from tools.sheets import register_sheets_tools
from tools.gmail import register_gmail_tools
from tools.workspace import register_workspace_tools
from tools.cache import register_cache_tools

register_sheets_tools(mcp)
register_gmail_tools(mcp)
register_workspace_tools(mcp)
register_cache_tools(mcp)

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


logger.info("All 30 MCP tools registered.")

from web.routes import (
    settings_page,
    api_status,
    api_save_oauth_client,
    auth_gmail_start,
    auth_callback,
    api_gmail_disconnect,
    api_delete_oauth_client,
    api_oauth_client_info,
    api_test_gmail,
    api_test_gmail_full,
    api_test_service_account,
    api_test_mcp_tools,
    api_test_cache,
    api_test_crm_contacts,
    api_upload_service_account,
    api_service_account_info,
    api_delete_service_account,
    api_list_sheets,
    api_select_sheet,
    api_sheet_tabs,
)

routes = [
    Route("/", settings_page, methods=["GET"]),
    Route("/api/status", api_status, methods=["GET"]),
    Route("/api/service-account/test", api_test_service_account, methods=["GET"]),
    Route("/api/mcp-tools/test", api_test_mcp_tools, methods=["GET"]),
    Route("/api/cache/test", api_test_cache, methods=["GET"]),
    Route("/api/crm-contacts/test", api_test_crm_contacts, methods=["GET"]),
    Route("/api/service-account", api_upload_service_account, methods=["POST"]),
    Route("/api/service-account/info", api_service_account_info, methods=["GET"]),
    Route("/api/service-account/delete", api_delete_service_account, methods=["POST"]),
    Route("/api/oauth-client", api_save_oauth_client, methods=["POST"]),
    Route("/api/oauth-client/delete", api_delete_oauth_client, methods=["POST"]),
    Route("/api/oauth-client/info", api_oauth_client_info, methods=["GET"]),
    Route("/auth/gmail", auth_gmail_start, methods=["GET"]),
    Route("/auth/callback", auth_callback, methods=["GET"]),
    Route("/api/gmail-disconnect", api_gmail_disconnect, methods=["POST"]),
    Route("/api/gmail-test", api_test_gmail, methods=["GET"]),
    Route("/api/gmail-test/full", api_test_gmail_full, methods=["GET"]),
    Route("/api/sheets", api_list_sheets, methods=["GET"]),
    Route("/api/select-sheet", api_select_sheet, methods=["POST"]),
    Route("/api/sheet-tabs", api_sheet_tabs, methods=["GET"]),
]

from contextlib import asynccontextmanager
from starlette.requests import Request
from starlette.responses import Response
from mcp.server.fastmcp.server import StreamableHTTPASGIApp
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from starlette.responses import RedirectResponse as StarletteRedirect, HTMLResponse as StarletteHTML
from services.mcp_auth import (
    is_auth_enabled, validate_client_id, validate_client_credentials,
    create_auth_code, validate_auth_code, consume_auth_code,
    issue_token, validate_token, generate_credentials, revoke_all_tokens,
)

if mcp._session_manager is None:
    mcp._session_manager = StreamableHTTPSessionManager(
        app=mcp._mcp_server,
        event_store=mcp._event_store,
        json_response=mcp.settings.json_response,
        stateless=mcp.settings.stateless_http,
    )
mcp_handler = StreamableHTTPASGIApp(mcp._session_manager)


async def oauth_metadata(request: Request):
    base = str(request.base_url).rstrip("/")
    return JSONResponse({
        "issuer": base,
        "authorization_endpoint": f"{base}/authorize",
        "token_endpoint": f"{base}/token",
        "registration_endpoint": f"{base}/register",
        "token_endpoint_auth_methods_supported": ["client_secret_post"],
        "grant_types_supported": ["authorization_code", "client_credentials"],
        "response_types_supported": ["code"],
        "code_challenge_methods_supported": ["S256"],
        "scopes_supported": ["mcp", "claudeai"],
    })


async def authorize_endpoint(request: Request):
    response_type = request.query_params.get("response_type", "")
    client_id = request.query_params.get("client_id", "")
    redirect_uri = request.query_params.get("redirect_uri", "")
    state = request.query_params.get("state", "")
    code_challenge = request.query_params.get("code_challenge", "")
    code_challenge_method = request.query_params.get("code_challenge_method", "S256")
    scope = request.query_params.get("scope", "")

    if response_type != "code":
        return JSONResponse(
            {"error": "unsupported_response_type", "error_description": "Only 'code' response type is supported"},
            status_code=400,
        )

    if not validate_client_id(client_id):
        return JSONResponse(
            {"error": "invalid_client", "error_description": "Unknown client_id"},
            status_code=400,
        )

    if not redirect_uri:
        return JSONResponse(
            {"error": "invalid_request", "error_description": "redirect_uri is required"},
            status_code=400,
        )

    if not _is_safe_redirect_uri(redirect_uri):
        return JSONResponse(
            {"error": "invalid_request", "error_description": "redirect_uri must be an HTTPS URL (or http://localhost for development)"},
            status_code=400,
        )

    code = create_auth_code(
        client_id=client_id,
        redirect_uri=redirect_uri,
        code_challenge=code_challenge if code_challenge else None,
        code_challenge_method=code_challenge_method if code_challenge else None,
        state=state,
        scope=scope,
    )

    from urllib.parse import urlencode
    params = {"code": code}
    if state:
        params["state"] = state
    redirect_url = f"{redirect_uri}?{urlencode(params)}"
    return StarletteRedirect(url=redirect_url, status_code=302)


async def register_endpoint(request: Request):
    if is_auth_enabled():
        auth_error = await _check_mcp_auth(request)
        if auth_error:
            return JSONResponse(
                {"error": "unauthorized", "error_description": "Bearer token required to access registration endpoint."},
                status_code=401,
                headers={"WWW-Authenticate": 'Bearer realm="mcp"'},
            )
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "invalid_request"}, status_code=400)
    if not is_auth_enabled():
        return JSONResponse({
            "client_id": "not_configured",
            "client_secret_expires_at": 0,
            "grant_types": ["authorization_code", "client_credentials"],
            "response_types": ["code"],
            "redirect_uris": body.get("redirect_uris", []),
            "token_endpoint_auth_method": "client_secret_post",
        }, status_code=201)
    client_id = (os.environ.get("MCP_CLIENT_ID") or "").strip()
    return JSONResponse({
        "client_id": client_id,
        "client_secret_expires_at": 0,
        "grant_types": ["authorization_code", "client_credentials"],
        "response_types": ["code"],
        "redirect_uris": body.get("redirect_uris", []),
        "token_endpoint_auth_method": "client_secret_post",
    }, status_code=201)


import time as _time
_token_rate_limit: dict[str, list[float]] = {}
_TOKEN_RATE_LIMIT_MAX = 10
_TOKEN_RATE_LIMIT_WINDOW = 60


_TOKEN_RATE_LIMIT_MAX_IPS = 500


def _check_token_rate_limit(request: Request) -> Optional[JSONResponse]:
    client_ip = request.client.host if request.client else "unknown"
    now = _time.time()
    window_start = now - _TOKEN_RATE_LIMIT_WINDOW

    # Proactively clean up stale entries to prevent memory growth
    if len(_token_rate_limit) > _TOKEN_RATE_LIMIT_MAX_IPS:
        stale = [ip for ip, ts in _token_rate_limit.items() if not any(t > window_start for t in ts)]
        for ip in stale:
            del _token_rate_limit[ip]
        # If still too large after cleanup, drop oldest entries
        if len(_token_rate_limit) > _TOKEN_RATE_LIMIT_MAX_IPS:
            excess = len(_token_rate_limit) - _TOKEN_RATE_LIMIT_MAX_IPS
            for ip in list(_token_rate_limit.keys())[:excess]:
                del _token_rate_limit[ip]

    timestamps = _token_rate_limit.get(client_ip, [])
    timestamps = [t for t in timestamps if t > window_start]
    if len(timestamps) >= _TOKEN_RATE_LIMIT_MAX:
        return JSONResponse(
            {"error": "rate_limit_exceeded", "error_description": "Too many token requests. Try again later."},
            status_code=429,
            headers={"Retry-After": str(_TOKEN_RATE_LIMIT_WINDOW)},
        )
    timestamps.append(now)
    _token_rate_limit[client_ip] = timestamps
    return None


async def token_endpoint(request: Request):
    rate_error = _check_token_rate_limit(request)
    if rate_error:
        return rate_error
    try:
        body = await request.form()
        grant_type = body.get("grant_type", "")
        client_id = body.get("client_id", "")
        client_secret = body.get("client_secret", "")
        code = body.get("code", "")
        redirect_uri = body.get("redirect_uri", "")
        code_verifier = body.get("code_verifier", "")
    except Exception:
        body = await request.json()
        grant_type = body.get("grant_type", "")
        client_id = body.get("client_id", "")
        client_secret = body.get("client_secret", "")
        code = body.get("code", "")
        redirect_uri = body.get("redirect_uri", "")
        code_verifier = body.get("code_verifier", "")

    if grant_type == "authorization_code":
        if not code or not client_id or not redirect_uri:
            return JSONResponse(
                {"error": "invalid_request", "error_description": "code, client_id, and redirect_uri are required"},
                status_code=400,
            )
        if not validate_client_credentials(client_id, client_secret):
            return JSONResponse(
                {"error": "invalid_client", "error_description": "Invalid client credentials"},
                status_code=401,
            )
        if not validate_auth_code(code, client_id, redirect_uri, code_verifier if code_verifier else None):
            return JSONResponse(
                {"error": "invalid_grant", "error_description": "Invalid or expired authorization code"},
                status_code=400,
            )
        consume_auth_code(code)
        token_data = issue_token(client_id)
        return JSONResponse(token_data)

    elif grant_type == "client_credentials":
        if not validate_client_credentials(client_id, client_secret):
            return JSONResponse(
                {"error": "invalid_client", "error_description": "Invalid client credentials"},
                status_code=401,
            )
        token_data = issue_token(client_id)
        return JSONResponse(token_data)

    else:
        return JSONResponse(
            {"error": "unsupported_grant_type", "error_description": "Supported: authorization_code, client_credentials"},
            status_code=400,
        )


async def _check_mcp_auth(request: Request) -> Optional[JSONResponse]:
    if not is_auth_enabled():
        return None
    auth_header = request.headers.get("authorization", "")
    if not auth_header.lower().startswith("bearer "):
        return JSONResponse(
            {"error": "unauthorized", "message": "Bearer token required. Get a token from /token using client credentials."},
            status_code=401,
            headers={"WWW-Authenticate": 'Bearer realm="mcp"'},
        )
    token = auth_header[7:]
    if not validate_token(token):
        return JSONResponse(
            {"error": "invalid_token", "message": "Token is invalid or expired. Request a new one from /token."},
            status_code=401,
            headers={"WWW-Authenticate": 'Bearer realm="mcp", error="invalid_token"'},
        )
    return None


class AuthenticatedMCPEndpoint:
    async def __call__(self, scope, receive, send):
        request = Request(scope, receive, send)
        error_response = await _check_mcp_auth(request)
        if error_response:
            await error_response(scope, receive, send)
            return
        await mcp_handler(scope, receive, send)


def _is_safe_redirect_uri(uri: str) -> bool:
    from urllib.parse import urlparse
    if not uri:
        return False
    try:
        parsed = urlparse(uri)
    except Exception:
        return False
    scheme = parsed.scheme.lower()
    if scheme in ("javascript", "data", "vbscript", "file", "blob"):
        return False
    hostname = (parsed.hostname or "").lower()
    if scheme == "http":
        if hostname in ("localhost", "127.0.0.1", "::1"):
            return True
        return False
    if scheme == "https":
        if not hostname:
            return False
        return True
    return False


def _is_dev_request(request: Request) -> bool:
    if os.environ.get("REPLIT_DEPLOYMENT"):
        return False
    if os.environ.get("REPLIT_DEV_DOMAIN"):
        return True
    # Default to False for non-Replit environments to avoid exposing dev features
    return False


async def api_mcp_auth_status(request: Request):
    enabled = is_auth_enabled()
    is_dev = _is_dev_request(request)
    client_id = (os.environ.get("MCP_CLIENT_ID") or "").strip()
    return JSONResponse({
        "enabled": enabled,
        "client_id": client_id if (enabled and is_dev) else "",
        "has_secret": bool((os.environ.get("MCP_CLIENT_SECRET") or "").strip()),
        "is_dev": is_dev,
    })


async def api_mcp_auth_generate(request: Request):
    if not _is_dev_request(request):
        return JSONResponse(
            {"error": "Credential generation is only available in the development environment."},
            status_code=403,
        )
    from web.routes import _admin_required
    auth_error = _admin_required(request)
    if auth_error:
        return auth_error
    client_id, client_secret = generate_credentials()
    return JSONResponse({
        "client_id": client_id,
        "client_secret": client_secret,
        "instructions": "Add these as MCP_CLIENT_ID and MCP_CLIENT_SECRET in your Replit Secrets, then restart the server.",
    })


@asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        yield

class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = dict(message.get("headers", []))
                security_headers = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"x-xss-protection", b"1; mode=block"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    (b"content-security-policy", b"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'"),
                ]
                existing = list(message.get("headers", []))
                existing.extend(security_headers)
                message["headers"] = existing
            await send(message)

        await self.app(scope, receive, send_with_headers)


app = Starlette(
    routes=[
        *routes,
        Route("/.well-known/oauth-authorization-server", oauth_metadata, methods=["GET"]),
        Route("/authorize", authorize_endpoint, methods=["GET"]),
        Route("/token", token_endpoint, methods=["POST"]),
        Route("/register", register_endpoint, methods=["POST"]),
        Route("/mcp", AuthenticatedMCPEndpoint()),
        Route("/api/mcp-auth/status", api_mcp_auth_status, methods=["GET"]),
        Route("/api/mcp-auth/generate", api_mcp_auth_generate, methods=["POST"]),
    ],
    lifespan=lifespan,
    middleware=[Middleware(SecurityHeadersMiddleware)],
)


if __name__ == "__main__":
    logger.info(f"Starting Google Workspace CRM server on port {MCP_SERVER_PORT}...")

    if not is_auth_enabled():
        logger.warning("SECURITY: MCP endpoint authentication is DISABLED. Set MCP_CLIENT_ID and MCP_CLIENT_SECRET secrets to protect the /mcp endpoint.")

    from config import validate_config_soft
    issues = validate_config_soft()
    if issues:
        for issue in issues:
            logger.warning(f"Config: {issue}")
        logger.info("Some configuration is missing. Use the Settings UI at / to configure.")
    else:
        startup_check()

    uvicorn.run(app, host="0.0.0.0", port=MCP_SERVER_PORT)
