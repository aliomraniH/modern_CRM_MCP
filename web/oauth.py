"""Gmail OAuth2 flow handler.

Manages the OAuth2 authorization flow for Gmail access.
Client config and tokens are stored in PostgreSQL via settings_store.
Uses Flow.from_client_config (no file dependency).
"""

import os
import secrets
import logging
from typing import Optional

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow

from web.settings_store import (
    get_oauth_client_config,
    save_oauth_client_config,
    get_gmail_oauth_tokens,
    save_gmail_oauth_tokens,
    get_setting,
    set_setting,
)

logger = logging.getLogger(__name__)

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://mail.google.com/",
]


def get_redirect_uri() -> str:
    domain = os.environ.get("REPLIT_DOMAINS", os.environ.get("REPLIT_DEV_DOMAIN", "localhost:5000"))
    return f"https://{domain}/auth/callback"


def has_oauth_client_config() -> bool:
    config = get_oauth_client_config()
    return config is not None and "web" in config


def save_client_credentials(client_id: str, client_secret: str):
    config = {
        "web": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [get_redirect_uri()],
        }
    }
    save_oauth_client_config(config)
    logger.info("OAuth client credentials saved to database")


def save_oauth_client_json(json_data: dict):
    key_type = None
    if "web" in json_data:
        key_type = "web"
    elif "installed" in json_data:
        key_type = "installed"

    if key_type:
        client_config = json_data[key_type]
        client_id = client_config.get("client_id", "")
        client_secret = client_config.get("client_secret", "")
        if not client_id or not client_secret:
            raise ValueError("The JSON file is missing client_id or client_secret fields.")
        config = {
            "web": {
                "client_id": client_id,
                "client_secret": client_secret,
                "auth_uri": client_config.get("auth_uri", "https://accounts.google.com/o/oauth2/auth"),
                "token_uri": client_config.get("token_uri", "https://oauth2.googleapis.com/token"),
                "redirect_uris": [get_redirect_uri()],
            }
        }
    elif "client_id" in json_data and "client_secret" in json_data:
        config = {
            "web": {
                "client_id": json_data["client_id"],
                "client_secret": json_data["client_secret"],
                "auth_uri": json_data.get("auth_uri", "https://accounts.google.com/o/oauth2/auth"),
                "token_uri": json_data.get("token_uri", "https://oauth2.googleapis.com/token"),
                "redirect_uris": [get_redirect_uri()],
            }
        }
    else:
        raise ValueError(
            "Unrecognized JSON format. Expected a Google OAuth client JSON file "
            "with 'web' or 'installed' key, or an object with 'client_id' and 'client_secret'."
        )

    save_oauth_client_config(config)
    logger.info("OAuth client config saved from uploaded JSON to database")


def create_auth_flow() -> Optional[Flow]:
    config = get_oauth_client_config()
    if not config or "web" not in config:
        return None
    config["web"]["redirect_uris"] = [get_redirect_uri()]
    flow = Flow.from_client_config(
        config,
        scopes=GMAIL_SCOPES,
        redirect_uri=get_redirect_uri(),
    )
    return flow


def get_authorization_url() -> tuple[Optional[str], Optional[str]]:
    flow = create_auth_flow()
    if not flow:
        return None, None
    state = secrets.token_urlsafe(32)
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
        state=state,
    )
    set_setting("oauth_state", state)
    return auth_url, state


def verify_oauth_state(state: str) -> bool:
    saved_state = get_setting("oauth_state")
    if not saved_state or state != saved_state:
        return False
    set_setting("oauth_state", None)
    return True


def exchange_code_for_tokens(code: str) -> dict:
    flow = create_auth_flow()
    if not flow:
        raise RuntimeError("OAuth client not configured")
    flow.fetch_token(code=code)
    creds = flow.credentials
    tokens = {
        "token": creds.token,
        "refresh_token": creds.refresh_token,
        "token_uri": creds.token_uri,
        "client_id": creds.client_id,
        "client_secret": creds.client_secret,
        "scopes": list(creds.scopes) if creds.scopes else GMAIL_SCOPES,
    }
    save_gmail_oauth_tokens(tokens)
    return tokens


def get_gmail_credentials() -> Optional[Credentials]:
    tokens = get_gmail_oauth_tokens()
    if not tokens:
        return None
    creds = Credentials(
        token=tokens.get("token"),
        refresh_token=tokens.get("refresh_token"),
        token_uri=tokens.get("token_uri", "https://oauth2.googleapis.com/token"),
        client_id=tokens.get("client_id"),
        client_secret=tokens.get("client_secret"),
        scopes=tokens.get("scopes", GMAIL_SCOPES),
    )
    if creds.expired and creds.refresh_token:
        from google.auth.transport.requests import Request
        creds.refresh(Request())
        tokens["token"] = creds.token
        save_gmail_oauth_tokens(tokens)
    return creds
