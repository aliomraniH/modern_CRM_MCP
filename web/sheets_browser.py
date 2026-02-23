import logging
from typing import Optional

from googleapiclient.discovery import build

from web.settings_store import get_service_account_info_from_file

logger = logging.getLogger(__name__)


def _get_service_account_credentials():
    from google.oauth2 import service_account
    info = get_service_account_info_from_file()
    if not info:
        import os, json
        raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
        if raw:
            info = json.loads(raw)
    if not info:
        raise RuntimeError("No service account configured")
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive.readonly",
    ]
    return service_account.Credentials.from_service_account_info(info, scopes=scopes)


def list_spreadsheets() -> list[dict]:
    creds = _get_service_account_credentials()
    drive = build("drive", "v3", credentials=creds)
    results = drive.files().list(
        q="mimeType='application/vnd.google-apps.spreadsheet'",
        spaces="drive",
        fields="files(id, name, modifiedTime, owners)",
        orderBy="modifiedTime desc",
        pageSize=50,
    ).execute()
    files = results.get("files", [])
    return [
        {
            "id": f["id"],
            "name": f["name"],
            "modified": f.get("modifiedTime", ""),
            "owner": f.get("owners", [{}])[0].get("emailAddress", "") if f.get("owners") else "",
        }
        for f in files
    ]


def get_spreadsheet_tabs(spreadsheet_id: str) -> list[dict]:
    creds = _get_service_account_credentials()
    sheets_svc = build("sheets", "v4", credentials=creds)
    result = sheets_svc.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    tabs = []
    for sheet in result.get("sheets", []):
        props = sheet.get("properties", {})
        tabs.append({
            "name": props.get("title", ""),
            "index": props.get("index", 0),
            "rows": props.get("gridProperties", {}).get("rowCount", 0),
            "cols": props.get("gridProperties", {}).get("columnCount", 0),
        })
    return tabs
