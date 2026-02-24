"""Database-backed settings store for MCP server credentials and configuration.

Uses PostgreSQL (via DATABASE_URL) with a key-value table (app_settings).
Service account JSON is still read from the filesystem (data/service_account.json).
"""

import json
import os
import logging
from typing import Optional

import psycopg2
from psycopg2.extras import Json

logger = logging.getLogger(__name__)

SERVICE_ACCOUNT_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "service_account.json")

_db_initialized = False


def _get_conn():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL not set. A PostgreSQL database is required.")
    return psycopg2.connect(url)


def _ensure_table():
    global _db_initialized
    if _db_initialized:
        return
    try:
        conn = _get_conn()
        with conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS app_settings (
                        key TEXT PRIMARY KEY,
                        value JSONB,
                        updated_at TIMESTAMPTZ DEFAULT NOW()
                    )
                """)
        conn.close()
        _db_initialized = True
        logger.info("Database settings table initialized")
    except Exception as e:
        logger.error(f"Failed to initialize settings table: {e}")
        raise


def get_setting(key: str, default=None):
    _ensure_table()
    conn = None
    try:
        conn = _get_conn()
        with conn:
            with conn.cursor() as cur:
                cur.execute("SELECT value FROM app_settings WHERE key = %s", (key,))
                row = cur.fetchone()
        if row is None:
            return default
        return row[0]
    except Exception as e:
        logger.error(f"Error reading setting '{key}': {e}")
        return default
    finally:
        if conn:
            conn.close()


def set_setting(key: str, value):
    _ensure_table()
    conn = None
    try:
        conn = _get_conn()
        with conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO app_settings (key, value, updated_at)
                    VALUES (%s, %s, NOW())
                    ON CONFLICT (key)
                    DO UPDATE SET value = EXCLUDED.value, updated_at = NOW()
                """, (key, Json(value)))
        logger.info(f"Setting '{key}' saved to database")
    except Exception as e:
        logger.error(f"Error saving setting '{key}': {e}")
        raise
    finally:
        if conn:
            conn.close()


def delete_setting(key: str):
    _ensure_table()
    conn = None
    try:
        conn = _get_conn()
        with conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM app_settings WHERE key = %s", (key,))
        logger.info(f"Setting '{key}' deleted from database")
    except Exception as e:
        logger.error(f"Error deleting setting '{key}': {e}")
        raise
    finally:
        if conn:
            conn.close()


def get_service_account_info_from_file() -> Optional[dict]:
    if os.path.exists(SERVICE_ACCOUNT_FILE):
        try:
            with open(SERVICE_ACCOUNT_FILE, "r") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return None
    return None


def get_service_account_from_db() -> Optional[dict]:
    return get_setting("service_account_json")


def save_service_account_to_db(sa_json: dict):
    set_setting("service_account_json", sa_json)


def delete_service_account_from_db():
    delete_setting("service_account_json")


def get_oauth_client_config() -> Optional[dict]:
    return get_setting("oauth_client_config")


def save_oauth_client_config(config: dict):
    set_setting("oauth_client_config", config)


def get_gmail_oauth_tokens() -> Optional[dict]:
    return get_setting("gmail_oauth_tokens")


def save_gmail_oauth_tokens(tokens: dict):
    set_setting("gmail_oauth_tokens", tokens)


def clear_gmail_oauth_tokens():
    set_setting("gmail_oauth_tokens", None)


def get_selected_spreadsheet() -> Optional[dict]:
    return get_setting("selected_spreadsheet")


def save_selected_spreadsheet(spreadsheet_id: str, title: str):
    set_setting("selected_spreadsheet", {"id": spreadsheet_id, "title": title})
