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

from config import GMAIL_SCOPES
from web.settings_store import (
    get_oauth_client_config,
    save_oauth_client_config,
    get_gmail_oauth_tokens,
    save_gmail_oauth_tokens,
    get_setting,
    set_setting,
    delete_setting,
)

logger = logging.getLogger(__name__)


def get_redirect_uri() -> str:
    domains_raw = os.environ.get("REPLIT_DOMAINS", os.environ.get("REPLIT_DEV_DOMAIN", ""))
    domain = domains_raw.split(",")[0].strip() if domains_raw else ""
    if domain:
        return f"https://{domain}/auth/callback"
    return "http://localhost:5000/auth/callback"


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
    set_setting(f"oauth_state:{state}", "valid")
    return auth_url, state


def verify_oauth_state(state: str) -> bool:
    saved_state = get_setting(f"oauth_state:{state}")
    if not saved_state:
        return False
    delete_setting(f"oauth_state:{state}")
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
        "scopes": list(creds.scopes) if creds.scopes else GMAIL_SCOPES,
    }
    save_gmail_oauth_tokens(tokens)
    from services.gmail_client import reset_gmail_oauth_service
    reset_gmail_oauth_service()
    return tokens


def clear_oauth_client_config():
    from web.settings_store import delete_setting
    delete_setting("oauth_client_config")
    logger.info("OAuth client config cleared from database")


def get_oauth_client_summary() -> Optional[dict]:
    config = get_oauth_client_config()
    if not config or "web" not in config:
        return None
    client_id = config["web"].get("client_id", "")
    masked_id = client_id[:20] + "..." if len(client_id) > 20 else client_id
    return {
        "client_id_masked": masked_id,
        "redirect_uri": get_redirect_uri(),
    }


def get_gmail_credentials() -> Optional[Credentials]:
    tokens = get_gmail_oauth_tokens()
    if not tokens:
        return None
    config = get_oauth_client_config()
    client_secret = config["web"]["client_secret"] if config and "web" in config else ""
    creds = Credentials(
        token=tokens.get("token"),
        refresh_token=tokens.get("refresh_token"),
        token_uri=tokens.get("token_uri", "https://oauth2.googleapis.com/token"),
        client_id=tokens.get("client_id"),
        client_secret=client_secret,
        scopes=tokens.get("scopes", GMAIL_SCOPES),
    )
    if creds.expired and creds.refresh_token:
        from google.auth.transport.requests import Request
        creds.refresh(Request())
        tokens["token"] = creds.token
        save_gmail_oauth_tokens(tokens)
    return creds
