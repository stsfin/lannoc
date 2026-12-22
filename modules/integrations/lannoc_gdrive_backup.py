#!/usr/bin/env python3
"""
Google Drive OAuth2 backup helper for Z9 Control Center.
Extracted from modules/automation/lannoc_ops.py (zero-dependency Python 3.12 stdlib).
"""

from __future__ import annotations

import datetime
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from html import escape
from pathlib import Path
from typing import Any, Callable

from lannoc_common import read_json, write_json


def _gdrive_get_access_token(cfg: dict[str, Any]) -> str:
    """Resolve an OAuth2 access token from refresh_token or direct accessToken."""
    client_id = str(cfg.get("clientId") or "").strip()
    client_secret = str(cfg.get("clientSecret") or "").strip()
    refresh_token = str(cfg.get("refreshToken") or "").strip()
    access_token = str(cfg.get("accessToken") or "").strip()

    if refresh_token and client_id and client_secret:
        form = urllib.parse.urlencode({
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://oauth2.googleapis.com/token",
            data=form,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15.0) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Google OAuth2 token error HTTP {exc.code}: {body[:200]}") from exc
        tok = str(data.get("access_token") or "").strip()
        if not tok:
            raise RuntimeError("Google OAuth2 response missing access_token")
        return tok

    if access_token:
        return access_token

    raise RuntimeError("Google Drive OAuth2 credentials are not configured")


def exchange_gdrive_oauth_code(client_id: str, client_secret: str, code: str, redirect_uri: str) -> dict[str, Any]:
    """Exchange a Google OAuth2 authorization code for refresh_token and access_token."""
    form = urllib.parse.urlencode({
        "client_id": client_id.strip(),
        "client_secret": client_secret.strip(),
        "code": code.strip(),
        "redirect_uri": redirect_uri.strip(),
        "grant_type": "authorization_code",
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://oauth2.googleapis.com/token",
        data=form,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Google OAuth2 exchange HTTP {exc.code}: {body[:240]}") from exc
    if not data.get("access_token") and not data.get("refresh_token"):
        raise RuntimeError("Google OAuth2 response did not include tokens")
    return {
        "accessToken": str(data.get("access_token") or "").strip(),
        "refreshToken": str(data.get("refresh_token") or "").strip(),
    }


def test_gdrive_connection(gdrive_cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Verify Google Drive OAuth2 credentials by calling drive/v3/about."""
    cfg = gdrive_cfg if isinstance(gdrive_cfg, dict) else {}
    try:
        token = _gdrive_get_access_token(cfg)
        req = urllib.request.Request(
            "https://www.googleapis.com/drive/v3/about?fields=user(displayName,emailAddress)",
            headers={"Authorization": f"Bearer {token}"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        user = data.get("user") if isinstance(data.get("user"), dict) else {}
        return {
            "ok": True,
            "user": str(user.get("displayName") or ""),
            "email": str(user.get("emailAddress") or ""),
        }
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return {"ok": False, "error": f"Google Drive HTTP {exc.code}: {body[:200]}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def cloud_backup_gdrive(data_dir: str, gdrive_cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Bundle topology, settings, and history into a temp zip and upload to Google Drive."""
    cfg = gdrive_cfg if isinstance(gdrive_cfg, dict) else {}
    has_api_creds = bool(
        (cfg.get("refreshToken") and cfg.get("clientId") and cfg.get("clientSecret"))
        or cfg.get("accessToken")
    )
    ts_tag = datetime.datetime.now().strftime("%Y-%m-%d-%H%M")
    zip_name = f"Lannoc-cloud-{ts_tag}.zip"
    # Its own folder, readable only by this user: the zip holds the settings, and another upload may run in the same minute.
    tmp_dir = tempfile.mkdtemp(prefix="z9_gdrive_")
    zip_path = os.path.join(tmp_dir, zip_name)
    try:
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for fn in ("topology.json", "settings.json", "history.json"):
                fp = os.path.join(data_dir, fn)
                if os.path.isfile(fp):
                    zf.write(fp, arcname=fn)

        if has_api_creds:
            token = _gdrive_get_access_token(cfg)
            meta: dict[str, Any] = {"name": zip_name, "mimeType": "application/zip"}
            folder_id = str(cfg.get("folderId") or "").strip()
            if folder_id:
                meta["parents"] = [folder_id]
            boundary = f"lanmap_{secrets.token_hex(12)}"
            with open(zip_path, "rb") as f:
                zip_bytes = f.read()
            body_parts = [
                f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n".encode("utf-8"),
                f"--{boundary}\r\nContent-Type: application/zip\r\n\r\n".encode("utf-8"),
                zip_bytes,
                f"\r\n--{boundary}--\r\n".encode("utf-8"),
            ]
            body = b"".join(body_parts)
            req = urllib.request.Request(
                "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart",
                data=body,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": f"multipart/related; boundary={boundary}",
                    "Content-Length": str(len(body)),
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=45.0) as resp:
                    up = json.loads(resp.read().decode("utf-8", errors="replace"))
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="replace")
                return {"ok": False, "error": f"Google Drive upload HTTP {exc.code}: {err_body[:200]}"}
            return {
                "ok": True,
                "fileName": zip_name,
                "fileId": str(up.get("id") or ""),
                "message": f"Uploaded {zip_name} to Google Drive",
            }

        if shutil.which("gdrive"):
            proc = subprocess.run(["gdrive", "mutate", "upload", zip_path], capture_output=True, text=True, timeout=30.0)
            if proc.returncode != 0:
                return {"ok": False, "error": (proc.stderr or proc.stdout or "gdrive upload failed").strip()}
            return {"ok": True, "fileName": zip_name, "message": (proc.stdout or "Uploaded to Google Drive").strip()}

        return {"ok": False, "error": "Google Drive not configured — add OAuth2 credentials in Settings → Google Drive."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ── Scheduled upload ("Cloud Auto" on the Topology Backups card) ─────────────
_AUTO_RETRY_SEC = 3600  # after a failed upload


def _auto_state_path(data_dir: Path) -> Path:
    return data_dir / "gdrive_auto_backup.json"


def auto_backup_status(data_dir: Path) -> dict[str, Any] | None:
    """The last scheduled upload for the backup card ({at, ok, file, error}), or None before the first one."""
    st = read_json(_auto_state_path(data_dir), {})
    if not isinstance(st, dict) or not st.get("at"):
        return None
    return {"at": str(st["at"]), "ok": bool(st.get("ok")), "file": str(st.get("file") or ""), "error": str(st.get("error") or "")}


def auto_backup_due(data_dir: Path, settings: dict[str, Any], now: float | None = None) -> bool:
    """True when Cloud Auto is on and its last good upload is older than the interval (after a failure: hourly)."""
    try:
        hours = int(settings.get("cloudAutoBackupHours") or 0)
    except (TypeError, ValueError):
        return False
    if hours not in (24, 168):
        return False
    now = time.time() if now is None else now
    st = read_json(_auto_state_path(data_dir), {})
    st = st if isinstance(st, dict) else {}
    # "0 <=": a time in the future (the clock was wrong) must not hold backups back
    if 0 <= now - float(st.get("okTs") or 0) < hours * 3600:
        return False
    return not (0 <= now - float(st.get("tryTs") or 0) < _AUTO_RETRY_SEC)


def run_auto_backup(data_dir: Path, upload_dir: Path, settings: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
    """Uploads the scheduled backup and remembers how it went."""
    cfg = settings.get("googleDrive")
    res = cloud_backup_gdrive(str(upload_dir), dict(cfg) if isinstance(cfg, dict) else {})
    ok, now = bool(res.get("ok")), time.time()
    st = read_json(_auto_state_path(data_dir), {})
    st = st if isinstance(st, dict) else {}
    st.update({"tryTs": now, "at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "ok": ok,
               "file": str(res.get("fileName") or ""), "error": "" if ok else str(res.get("error") or "")[:300]})
    if ok:
        st["okTs"] = now
    write_json(_auto_state_path(data_dir), st)
    log(f"Scheduled Google Drive backup uploaded {st['file']}" if ok else f"Scheduled Google Drive backup failed: {st['error']}")
    return res


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
# Sign-in and the admin check of the POST routes run in serve_map before the router. Google sends the browser back to
# the callback without a sign-in header, so it only accepts a one-time state that oauth-url handed out.

def _gdrive_cfg(req: Any) -> dict[str, Any]:
    raw = req.settings().get("googleDrive")
    return dict(raw) if isinstance(raw, dict) else {}


def _request_origin(req: Any) -> str:
    proto = str(req.headers.get("X-Forwarded-Proto") or "http").split(",")[0].strip()
    host_hdr = str(req.headers.get("Host") or "localhost:30027").strip()
    return f"{proto}://{host_hdr}"


def _route_oauth_url(req: Any) -> None:
    client_id = str(req.query("clientId") or _gdrive_cfg(req).get("clientId") or "").strip()
    origin = str(req.query("origin") or _request_origin(req)).rstrip("/")
    redirect_uri = f"{origin}/api/cloud-backup/oauth-callback"
    if not client_id:
        req.send(200, {"ok": False, "error": "Enter and save your OAuth2 Client ID first.", "redirectUri": redirect_uri})
        return
    if not req.http._report_admin_ok():
        req.send(403, {"ok": False, "error": "Only an administrator can connect Google Drive."})
        return
    # One-time state, as for the report mailbox: the callback only accepts a sign-in this server
    # started, so nobody can link their own Drive and receive this server's backups.
    state = req.service("new_oauth_state")("gdrive", redirect_uri)
    auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "state": state,
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "https://www.googleapis.com/auth/drive.file",
        "access_type": "offline",
        "prompt": "consent",
    })
    req.send(200, {"ok": True, "url": auth_url, "redirectUri": redirect_uri})


def _send_page(req: Any, title: str, text: str, tail: str) -> None:
    page = (
        "<!doctype html><html><body style='font-family:sans-serif;background:#0f172a;color:#f8fafc;padding:24px'>"
        f"<h3>{title}</h3><p>{text}</p>{tail}</body></html>"
    )
    req.send_bytes(200, "text/html; charset=utf-8", page.encode("utf-8"))


def _route_oauth_callback(req: Any) -> None:
    close_btn = "<button onclick='window.close()'>Close</button>"
    err = str(req.query("error")).strip()
    code = str(req.query("code")).strip()
    if err:
        _send_page(req, "Google Drive Sign-In Cancelled", escape(err[:300]), close_btn)
        return
    if not code:
        req.send_bytes(400, "text/html; charset=utf-8", b"Missing authorization code")
        return
    rec = req.service("take_oauth_state")("gdrive", str(req.query("state")).strip())
    if not rec:
        req.send_bytes(400, "text/html; charset=utf-8", b"This sign-in was not started from Z9 Control Center Settings (or it expired). Start it again there.")
        return
    try:
        cfg = _gdrive_cfg(req)
        client_id = str(cfg.get("clientId") or "").strip()
        client_secret = str(cfg.get("clientSecret") or "").strip()
        if not client_id or not client_secret:
            raise ValueError("Save OAuth2 Client ID and Client Secret in Settings first.")
        redirect_uri = rec[1] or f"{_request_origin(req)}/api/cloud-backup/oauth-callback"
        tokens = exchange_gdrive_oauth_code(client_id, client_secret, code, redirect_uri)
        upd: dict[str, Any] = {"enabled": True}
        if tokens.get("refreshToken"):
            upd["refreshToken"] = tokens["refreshToken"]
        if tokens.get("accessToken"):
            upd["accessToken"] = tokens["accessToken"]
        req.service("save_runtime_settings")({"googleDrive": upd})
        _send_page(req, "✓ Google Drive Connected", "Tokens saved to LanMap settings. You can close this window.",
                   "<script>try{if(window.opener){window.opener.postMessage({type:'lanmap-gdrive-oauth-ok'},'*');}}catch(e){}setTimeout(()=>window.close(),800);</script>")
    except Exception as exc:
        _send_page(req, "Google Drive Sign-In Failed", escape(str(exc)[:500]), close_btn)


def _route_upload(req: Any) -> None:
    req.send(200, cloud_backup_gdrive(str(req.topology_path().parent), _gdrive_cfg(req)))


def _route_test(req: Any) -> None:
    body = req.body(allow_empty=True)
    cfg = _gdrive_cfg(req)
    if isinstance(body.get("googleDrive"), dict):  # what is typed in the form wins over what is saved
        ov = body["googleDrive"]
        for k in ("clientId", "clientSecret", "refreshToken", "accessToken", "folderId"):
            if str(ov.get(k) or "").strip():
                cfg[k] = str(ov[k]).strip()
    req.send(200, test_gdrive_connection(cfg))


ROUTES = [
    ("POST", "/api/cloud-backup", _route_upload, None),
    ("POST", "/api/cloud-backup/test", _route_test, None),
    ("GET", "/api/cloud-backup/oauth-url", _route_oauth_url, None),
    ("GET", "/api/cloud-backup/oauth-callback", _route_oauth_callback, None),
]
