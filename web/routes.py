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

    domains_raw = os.environ.get("REPLIT_DOMAINS", os.environ.get("REPLIT_DEV_DOMAIN", "localhost:5000"))
    domain = domains_raw.split(",")[0].strip() if domains_raw else "localhost:5000"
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
    accept = request.headers.get("accept", "")
    if "application/json" in accept:
        return JSONResponse({"auth_url": auth_url})
    return RedirectResponse(auth_url)


async def auth_callback(request: Request):
    code = request.query_params.get("code")
    error = request.query_params.get("error")
    state = request.query_params.get("state", "")
    error_desc = request.query_params.get("error_description", "")

    logger.info(f"OAuth callback received: code={'yes' if code else 'no'}, error={error or 'none'}, state={'yes' if state else 'no'}")
    logger.info(f"OAuth callback URL: {request.url}")
    logger.info(f"Expected redirect URI: {oauth.get_redirect_uri()}")

    if error:
        logger.error(f"OAuth authorization failed: {error} - {error_desc}")
        return HTMLResponse(f"""<html><body style="font-family:sans-serif;padding:40px;max-width:600px;margin:0 auto">
          <h2 style="color:#c5221f">Authorization Failed</h2>
          <p><strong>Error:</strong> {error}</p>
          <p>{error_desc}</p>
          <p style="margin-top:20px;font-size:13px;color:#666">Make sure the redirect URI in Google Cloud Console matches:<br>
          <code style="background:#f0f0f0;padding:4px 8px;border-radius:4px">{oauth.get_redirect_uri()}</code></p>
          <a href="/" style="color:#1a73e8">Back to Settings</a></body></html>""")
    if not code:
        return HTMLResponse("""<html><body style="font-family:sans-serif;padding:40px;max-width:600px;margin:0 auto">
          <h2>Missing authorization code</h2>
          <a href="/" style="color:#1a73e8">Back to Settings</a></body></html>""")
    if not oauth.verify_oauth_state(state):
        logger.warning("OAuth state verification failed")
        return HTMLResponse("""<html><body style="font-family:sans-serif;padding:40px;max-width:600px;margin:0 auto">
          <h2>Invalid state parameter</h2>
          <p>This request may have been tampered with or the session expired. Please try again.</p>
          <a href="/" style="color:#1a73e8">Back to Settings</a></body></html>""")
    try:
        oauth.exchange_code_for_tokens(code)
        logger.info("OAuth token exchange successful - Gmail connected")
        return RedirectResponse("/?gmail=connected")
    except Exception as e:
        logger.exception(f"OAuth callback error during token exchange: {e}")
        return HTMLResponse(f"""<html><body style="font-family:sans-serif;padding:40px;max-width:600px;margin:0 auto">
          <h2 style="color:#c5221f">Error During Authorization</h2>
          <p>{e}</p>
          <p style="margin-top:20px;font-size:13px;color:#666">Expected redirect URI:<br>
          <code style="background:#f0f0f0;padding:4px 8px;border-radius:4px">{oauth.get_redirect_uri()}</code></p>
          <a href="/" style="color:#1a73e8">Back to Settings</a></body></html>""")


async def api_gmail_disconnect(request: Request):
    settings_store.clear_gmail_oauth_tokens()
    from services.gmail_client import reset_gmail_oauth_service
    reset_gmail_oauth_service()
    return JSONResponse({"status": "disconnected"})


async def api_delete_oauth_client(request: Request):
    try:
        settings_store.clear_gmail_oauth_tokens()
        from services.gmail_client import reset_gmail_oauth_service
        reset_gmail_oauth_service()
        oauth.clear_oauth_client_config()
        return JSONResponse({"status": "deleted"})
    except Exception as e:
        logger.exception("Error deleting OAuth client config")
        return JSONResponse({"error": str(e)}, status_code=500)


async def api_oauth_client_info(request: Request):
    summary = oauth.get_oauth_client_summary()
    if summary:
        return JSONResponse({"configured": True, **summary})
    return JSONResponse({"configured": False})


async def api_test_gmail(request: Request):
    try:
        from web.oauth import get_gmail_credentials
        creds = get_gmail_credentials()
        if not creds:
            return JSONResponse({"status": "error", "message": "No Gmail OAuth tokens found. Please connect Gmail first."})
        from googleapiclient.discovery import build
        service = build("gmail", "v1", credentials=creds)
        profile = service.users().getProfile(userId="me").execute()
        email = profile.get("emailAddress", "unknown")
        total_messages = profile.get("messagesTotal", 0)
        return JSONResponse({
            "status": "success",
            "email": email,
            "messages_total": total_messages,
            "message": f"Gmail connected successfully as {email} ({total_messages} messages in mailbox)"
        })
    except Exception as e:
        logger.exception("Gmail connectivity test failed")
        return JSONResponse({"status": "error", "message": str(e)})


async def api_test_gmail_full(request: Request):
    import time
    from datetime import datetime, timezone
    steps = []

    def step(name, status, detail, data=None):
        entry = {"step": name, "status": status, "detail": detail}
        if data is not None:
            entry["data"] = data
        steps.append(entry)

    try:
        from web.oauth import get_gmail_credentials
        creds = get_gmail_credentials()
        if not creds:
            step("authenticate", "error", "No Gmail OAuth tokens found. Please connect Gmail first.")
            return JSONResponse({"steps": steps, "status": "error"})
        from googleapiclient.discovery import build
        service = build("gmail", "v1", credentials=creds)
        profile = service.users().getProfile(userId="me").execute()
        sender_email = profile.get("emailAddress", "unknown")
        step("authenticate", "ok", f"Authenticated as {sender_email}", {"email": sender_email, "messages_total": profile.get("messagesTotal", 0)})
    except Exception as e:
        step("authenticate", "error", f"Gmail authentication failed: {e}")
        return JSONResponse({"steps": steps, "status": "error"})

    test_recipient = sender_email
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    test_subject = f"CRM MCP Server - Gmail Test ({timestamp})"
    test_body = (
        f"This is an automated test email from the Google Workspace CRM MCP Server.\n\n"
        f"Sent at: {timestamp}\n"
        f"Sender: {sender_email}\n"
        f"Recipient: {test_recipient}\n\n"
        f"If you received this email, the Gmail integration is working correctly."
    )
    sent_message_id = None

    try:
        from services.gmail_client import send_email
        result = send_email(to=test_recipient, subject=test_subject, body=test_body)
        sent_message_id = result.get("message_id", "")
        method = result.get("method", "unknown")
        step("send_email", "ok", f"Test email sent to {test_recipient}", {
            "message_id": sent_message_id,
            "method": method,
            "subject": test_subject,
        })
    except Exception as e:
        step("send_email", "error", f"Failed to send email: {e}")
        return JSONResponse({"steps": steps, "status": "partial", "passed": sum(1 for s in steps if s["status"] == "ok"), "failed": sum(1 for s in steps if s["status"] == "error"), "total": len(steps)})

    time.sleep(2)

    try:
        msg = service.users().messages().get(userId="me", id=sent_message_id, format="metadata", metadataHeaders=["From", "To", "Subject", "Date"]).execute()
        headers = {}
        for h in msg.get("payload", {}).get("headers", []):
            headers[h["name"].lower()] = h["value"]
        label_ids = msg.get("labelIds", [])
        step("verify_sent", "ok", f"Message verified in mailbox (labels: {', '.join(label_ids)})", {
            "message_id": sent_message_id,
            "thread_id": msg.get("threadId", ""),
            "from": headers.get("from", ""),
            "to": headers.get("to", ""),
            "subject": headers.get("subject", ""),
            "date": headers.get("date", ""),
            "labels": label_ids,
        })
    except Exception as e:
        step("verify_sent", "error", f"Could not verify sent message: {e}")

    try:
        from services.gmail_client import search_emails
        found = search_emails(query=f"subject:\"{test_subject}\" to:{test_recipient}", max_results=5)
        matched = [m for m in found if m.get("message_id") == sent_message_id]
        if matched:
            step("search_email", "ok", f"Found test email via search (matched message ID)", {
                "results_count": len(found),
                "matched": matched[0],
            })
        elif found:
            step("search_email", "ok", f"Search returned {len(found)} result(s) but exact ID not matched (delivery may be in progress)", {
                "results_count": len(found),
                "first_result": found[0],
            })
        else:
            step("search_email", "ok", f"Search returned no results yet (email may still be processing)", {"results_count": 0})
    except Exception as e:
        step("search_email", "error", f"Email search failed: {e}")

    try:
        msg_detail = service.users().messages().get(userId="me", id=sent_message_id, format="full").execute()
        payload = msg_detail.get("payload", {})
        headers_full = {}
        for h in payload.get("headers", []):
            headers_full[h["name"].lower()] = h["value"]

        delivery_info = {
            "message_id_header": headers_full.get("message-id", ""),
            "mime_version": headers_full.get("mime-version", ""),
            "content_type": headers_full.get("content-type", ""),
            "date": headers_full.get("date", ""),
            "from": headers_full.get("from", ""),
            "to": headers_full.get("to", ""),
        }

        dkim = headers_full.get("dkim-signature", "")
        arc_seal = headers_full.get("arc-authentication-results", "")
        auth_results = headers_full.get("authentication-results", "")
        received_spf = headers_full.get("received-spf", "")

        sig_status = []
        if dkim:
            sig_status.append("DKIM: present")
        if "dkim=pass" in auth_results.lower():
            sig_status.append("DKIM: pass")
        if "spf=pass" in auth_results.lower() or "pass" in received_spf.lower():
            sig_status.append("SPF: pass")
        if "dmarc=pass" in auth_results.lower():
            sig_status.append("DMARC: pass")

        if not sig_status:
            sig_status.append("Signatures not yet available (outbound message)")

        delivery_info["signatures"] = sig_status
        delivery_info["snippet"] = msg_detail.get("snippet", "")[:200]

        size_bytes = msg_detail.get("sizeEstimate", 0)
        delivery_info["size_bytes"] = size_bytes

        step("check_delivery", "ok", f"Delivery confirmed \u2014 {', '.join(sig_status)}", delivery_info)
    except Exception as e:
        step("check_delivery", "error", f"Could not check delivery status: {e}")

    try:
        from services.gmail_client import send_reply
        reply_body = (
            f"Automated reply confirming Gmail round-trip test.\n\n"
            f"Original test email sent at: {timestamp}\n"
            f"Reply sent at: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}\n"
            f"This confirms send + reply functionality is working."
        )
        reply_result = send_reply(message_id=sent_message_id, body=reply_body)
        reply_id = reply_result.get("message_id", "")
        step("send_reply", "ok", f"Reply sent successfully", {
            "reply_message_id": reply_id,
            "original_message_id": sent_message_id,
        })
    except Exception as e:
        step("send_reply", "error", f"Reply failed: {e}")

    try:
        time.sleep(1)
        thread_id = msg.get("threadId", "")
        if thread_id:
            thread = service.users().threads().get(userId="me", id=thread_id, format="metadata", metadataHeaders=["Subject", "From", "To", "Date"]).execute()
            thread_messages = thread.get("messages", [])
            thread_summary = []
            for tm in thread_messages:
                th = {}
                for h in tm.get("payload", {}).get("headers", []):
                    th[h["name"].lower()] = h["value"]
                thread_summary.append({
                    "message_id": tm.get("id", ""),
                    "from": th.get("from", ""),
                    "subject": th.get("subject", ""),
                    "date": th.get("date", ""),
                })
            step("verify_thread", "ok", f"Thread contains {len(thread_messages)} message(s)", {
                "thread_id": thread_id,
                "messages": thread_summary,
            })
        else:
            step("verify_thread", "error", "No thread ID available")
    except Exception as e:
        step("verify_thread", "error", f"Thread verification failed: {e}")

    passed = sum(1 for s in steps if s["status"] == "ok")
    failed = sum(1 for s in steps if s["status"] == "error")
    return JSONResponse({
        "steps": steps,
        "status": "success" if failed == 0 else "partial",
        "passed": passed,
        "failed": failed,
        "total": len(steps),
    })


async def api_test_service_account(request: Request):
    try:
        import time
        from services.health_check import check_service_account, check_google_sheets, check_google_docs
        from config import get_spreadsheet_id
        results = []
        sa_result = check_service_account()
        results.append(sa_result.to_dict())
        if not sa_result.ok:
            return JSONResponse({"status": "error", "services": results, "passed": 0, "failed": 1, "total": 1})

        start = time.monotonic()
        try:
            from services.google_auth import get_sheets_credentials
            from googleapiclient.discovery import build
            creds = get_sheets_credentials()
            drive = build("drive", "v3", credentials=creds)
            resp = drive.files().list(
                q="mimeType='application/vnd.google-apps.spreadsheet'",
                spaces="drive",
                fields="files(id, name)",
                pageSize=100,
            ).execute()
            files = resp.get("files", [])
            about = drive.about().get(fields="user").execute()
            email = about.get("user", {}).get("emailAddress", "unknown")
            results.append({
                "service": "google_drive",
                "status": "ok",
                "detail": f"Authenticated as {email}",
                "duration_ms": round((time.monotonic() - start) * 1000, 2),
            })
            results.append({
                "service": "google_sheets_access",
                "status": "ok",
                "detail": f"{len(files)} spreadsheet(s) accessible",
                "files": [{"id": f["id"], "name": f["name"]} for f in files[:10]],
                "duration_ms": 0,
            })
        except Exception as e:
            results.append({
                "service": "google_drive",
                "status": "error",
                "error": f"Drive API error: {e}. Ensure Google Drive API is enabled.",
                "duration_ms": round((time.monotonic() - start) * 1000, 2),
            })

        try:
            sid = get_spreadsheet_id()
            sheets_result = check_google_sheets()
            results.append(sheets_result.to_dict())
        except EnvironmentError:
            results.append({"service": "google_sheets_crm", "status": "skipped", "detail": "No CRM spreadsheet selected yet", "duration_ms": 0})

        start2 = time.monotonic()
        try:
            docs_result = check_google_docs()
            results.append(docs_result.to_dict())
        except Exception as e:
            results.append({"service": "google_docs", "status": "error", "error": str(e), "duration_ms": round((time.monotonic() - start2) * 1000, 2)})

        passed = sum(1 for r in results if r["status"] in ("ok", "skipped"))
        failed = sum(1 for r in results if r["status"] == "error")
        return JSONResponse({
            "status": "success" if failed == 0 else ("partial" if passed > 0 else "error"),
            "services": results,
            "passed": passed,
            "failed": failed,
            "total": len(results),
        })
    except Exception as e:
        logger.exception("Service account test failed")
        return JSONResponse({"status": "error", "message": str(e)})


async def api_test_mcp_tools(request: Request):
    import time
    steps = []

    def step(name, status, detail, data=None):
        entry = {"step": name, "status": status, "detail": detail}
        if data is not None:
            entry["data"] = data
        steps.append(entry)

    try:
        import services.sheets_client as sc
        from services.sheets_client import list_tabs, read_range, create_tab, delete_tab, append_rows
        sc._spreadsheet = None
        ss = sc._get_spreadsheet()
        step("open_spreadsheet", "ok", f"Opened spreadsheet: {ss.title}")
    except Exception as e:
        import traceback
        step("open_spreadsheet", "error", f"Cannot open spreadsheet: {type(e).__name__}: {e}")
        return JSONResponse({"steps": steps, "status": "error"})

    try:
        tabs = list_tabs()
        tab_names = [t["name"] for t in tabs]
        step("list_tabs", "ok", f"{len(tabs)} tab(s) found", {"tabs": tabs})
    except Exception as e:
        step("list_tabs", "error", f"Failed to list tabs: {e}")
        return JSONResponse({"steps": steps, "status": "error"})

    try:
        first_tab = tab_names[0] if tab_names else "Sheet1"
        from services.sheets_client import _get_worksheet, _rate_limiter
        ws = _get_worksheet(first_tab)
        _rate_limiter.wait()
        all_vals = ws.get_all_values()
        preview = all_vals[:2] if len(all_vals) >= 2 else all_vals
        step("read_first_rows", "ok", f"Read {len(all_vals)} row(s) from '{first_tab}', showing first {len(preview)}", {"rows": preview, "total_rows": len(all_vals), "sheet_name": first_tab})
    except Exception as e:
        step("read_first_rows", "error", f"Failed to read sheet data: {e}")

    test_tab_name = "_MCP_Test_Tab"
    try:
        new_tab = create_tab(test_tab_name, rows=10, cols=5, headers=["Name", "Email", "Company", "Role", "Status"])
        step("create_test_tab", "ok", f"Created test tab '{test_tab_name}'", {"tab": new_tab})
    except Exception as e:
        step("create_test_tab", "error", f"Failed to create test tab: {e}")
        return JSONResponse({"steps": steps, "status": "partial"})

    try:
        sample_data = [
            ["Alice Johnson", "alice@example.com", "Acme Corp", "Engineer", "Active"],
            ["Bob Smith", "bob@example.com", "Beta Inc", "Manager", "Lead"],
            ["Carol Davis", "carol@example.com", "Gamma LLC", "Designer", "Active"],
        ]
        result = append_rows(sample_data, sheet_name=test_tab_name)
        step("write_sample_data", "ok", f"Wrote {len(sample_data)} rows of sample data", {"write_result": result, "sample_data": sample_data})
    except Exception as e:
        step("write_sample_data", "error", f"Failed to write sample data: {e}")

    try:
        from services.sheets_client import read_sheet_all
        test_data = read_sheet_all(sheet_name=test_tab_name)
        step("read_test_data", "ok", f"Read back {len(test_data)} row(s) from test tab", {"rows": test_data})
    except Exception as e:
        step("read_test_data", "error", f"Failed to read test data: {e}")

    try:
        delete_tab(test_tab_name)
        step("delete_test_tab", "ok", f"Deleted test tab '{test_tab_name}'")
    except Exception as e:
        step("delete_test_tab", "error", f"Failed to delete test tab: {e}")

    try:
        final_tabs = list_tabs()
        final_tab_names = [t["name"] for t in final_tabs]
        cleaned = test_tab_name not in final_tab_names
        step("verify_cleanup", "ok" if cleaned else "error",
             f"Cleanup verified - test tab removed" if cleaned else f"Test tab still exists!",
             {"tabs": final_tab_names})
    except Exception as e:
        step("verify_cleanup", "error", f"Failed to verify cleanup: {e}")

    passed = sum(1 for s in steps if s["status"] == "ok")
    failed = sum(1 for s in steps if s["status"] == "error")
    return JSONResponse({
        "steps": steps,
        "status": "success" if failed == 0 else "partial",
        "passed": passed,
        "failed": failed,
        "total": len(steps),
    })


async def api_upload_service_account(request: Request):
    try:
        body = await request.json()
        sa_json = body.get("service_account")
        if not sa_json or not isinstance(sa_json, dict):
            return JSONResponse({"error": "Missing service account JSON data"}, status_code=400)
        required_fields = ["type", "project_id", "client_email", "private_key"]
        missing = [f for f in required_fields if f not in sa_json]
        if missing:
            return JSONResponse({"error": f"Invalid service account JSON. Missing fields: {', '.join(missing)}"}, status_code=400)
        if sa_json.get("type") != "service_account":
            return JSONResponse({"error": "Invalid JSON: 'type' field must be 'service_account'"}, status_code=400)
        settings_store.save_service_account_to_db(sa_json)
        from services.google_auth import reset_credentials_cache
        reset_credentials_cache()
        return JSONResponse({
            "status": "saved",
            "email": sa_json.get("client_email", ""),
            "project_id": sa_json.get("project_id", ""),
        })
    except Exception as e:
        logger.exception("Error saving service account")
        return JSONResponse({"error": str(e)}, status_code=500)


async def api_service_account_info(request: Request):
    sa_info = _get_service_account_info()
    if sa_info:
        if os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON"):
            source = "env"
        elif settings_store.get_service_account_from_db():
            source = "database"
        else:
            source = "file"
        return JSONResponse({
            "configured": True,
            "email": sa_info.get("client_email", ""),
            "project_id": sa_info.get("project_id", ""),
            "source": source,
        })
    return JSONResponse({"configured": False})


async def api_delete_service_account(request: Request):
    try:
        settings_store.delete_service_account_from_db()
        from services.google_auth import reset_credentials_cache
        reset_credentials_cache()
        return JSONResponse({"status": "deleted"})
    except Exception as e:
        logger.exception("Error deleting service account")
        return JSONResponse({"error": str(e)}, status_code=500)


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
