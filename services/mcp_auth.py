import base64
import hashlib
import hmac
import logging
import os
import secrets
import time
from typing import Optional
from urllib.parse import urlencode, urlparse, parse_qs

logger = logging.getLogger(__name__)

TOKEN_EXPIRY_SECONDS = 3600
AUTH_CODE_EXPIRY_SECONDS = 300
MAX_ACTIVE_TOKENS = 1000
MAX_AUTH_CODES = 500

_active_tokens: dict[str, dict] = {}
_auth_codes: dict[str, dict] = {}


def _get_credentials() -> tuple[Optional[str], Optional[str]]:
    client_id = (os.environ.get("MCP_CLIENT_ID") or "").strip() or None
    client_secret = (os.environ.get("MCP_CLIENT_SECRET") or "").strip() or None
    return client_id, client_secret


def is_auth_enabled() -> bool:
    client_id, client_secret = _get_credentials()
    return bool(client_id and client_secret)


def generate_credentials() -> tuple[str, str]:
    client_id = f"mcp_{secrets.token_hex(16)}"
    client_secret = secrets.token_hex(32)
    return client_id, client_secret


def validate_client_id(client_id: str) -> bool:
    stored_id, _ = _get_credentials()
    if not stored_id:
        return False
    return hmac.compare_digest(client_id, stored_id)


def validate_client_credentials(client_id: str, client_secret: str) -> bool:
    stored_id, stored_secret = _get_credentials()
    if not stored_id or not stored_secret:
        return False
    id_match = hmac.compare_digest(client_id, stored_id)
    secret_match = hmac.compare_digest(client_secret, stored_secret)
    return id_match and secret_match


def create_auth_code(
    client_id: str,
    redirect_uri: str,
    code_challenge: Optional[str] = None,
    code_challenge_method: Optional[str] = None,
    state: Optional[str] = None,
    scope: Optional[str] = None,
) -> str:
    _cleanup_expired_codes()
    # Enforce max capacity
    if len(_auth_codes) >= MAX_AUTH_CODES:
        oldest = sorted(_auth_codes.items(), key=lambda x: x[1]["created_at"])
        for old_code, _ in oldest[:len(_auth_codes) - MAX_AUTH_CODES + 1]:
            del _auth_codes[old_code]
    code = secrets.token_hex(32)
    now = time.time()
    _auth_codes[code] = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "code_challenge": code_challenge,
        "code_challenge_method": code_challenge_method,
        "state": state,
        "scope": scope,
        "created_at": now,
        "expires_at": now + AUTH_CODE_EXPIRY_SECONDS,
    }
    return code


def validate_auth_code(
    code: str,
    client_id: str,
    redirect_uri: str,
    code_verifier: Optional[str] = None,
) -> bool:
    info = _auth_codes.get(code)
    if not info:
        return False
    if time.time() > info["expires_at"]:
        del _auth_codes[code]
        return False
    if not hmac.compare_digest(info["client_id"], client_id):
        return False
    if not hmac.compare_digest(info["redirect_uri"], redirect_uri):
        return False
    if info.get("code_challenge"):
        if not code_verifier:
            return False
        method = info.get("code_challenge_method", "S256")
        if method != "S256":
            return False
        digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
        computed = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        if not hmac.compare_digest(computed, info["code_challenge"]):
            return False
    return True


def consume_auth_code(code: str) -> Optional[dict]:
    info = _auth_codes.pop(code, None)
    return info


def issue_token(client_id: str) -> dict:
    _cleanup_expired()
    # Enforce max capacity — evict oldest tokens if at limit
    if len(_active_tokens) >= MAX_ACTIVE_TOKENS:
        oldest = sorted(_active_tokens.items(), key=lambda x: x[1]["issued_at"])
        for old_token, _ in oldest[:len(_active_tokens) - MAX_ACTIVE_TOKENS + 1]:
            del _active_tokens[old_token]
    token = secrets.token_hex(32)
    now = time.time()
    _active_tokens[token] = {
        "client_id": client_id,
        "issued_at": now,
        "expires_at": now + TOKEN_EXPIRY_SECONDS,
    }
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": TOKEN_EXPIRY_SECONDS,
    }


def validate_token(token: str) -> bool:
    _cleanup_expired()
    info = _active_tokens.get(token)
    if not info:
        return False
    if time.time() > info["expires_at"]:
        del _active_tokens[token]
        return False
    return True


def revoke_all_tokens():
    _active_tokens.clear()
    _auth_codes.clear()


def _cleanup_expired():
    now = time.time()
    expired = [t for t, info in _active_tokens.items() if now > info["expires_at"]]
    for t in expired:
        del _active_tokens[t]


def _cleanup_expired_codes():
    now = time.time()
    expired = [c for c, info in _auth_codes.items() if now > info["expires_at"]]
    for c in expired:
        del _auth_codes[c]
