"""The Google Drive backup: sign-in with Google, a test, and a ZIP of the map, the settings and the history, by hand or on
the *Cloud Auto* schedule. After a failed scheduled upload it tries again each hour, and the first failure raises an alert.
"""

from __future__ import annotations

import datetime
import json
import sys
import os
import secrets
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError, ask_json, read_json, write_json
from lannoc_oauth_window import send_sign_in_page


def _not_configured() -> KeyedError:
    return KeyedError("ui.gdriveNotConfiguredErr", "Google Drive not configured — add OAuth2 credentials in Settings → Google Drive.")


def _ask_google(req: urllib.request.Request, timeout: float) -> dict[str, Any]:
    return ask_json("Google", req, timeout)


def _refusal(exc: Exception) -> dict[str, Any]:
    return exc.refusal() if isinstance(exc, KeyedError) else {"ok": False, "error": str(exc)}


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
        tok = str(_ask_google(req, 15.0).get("access_token") or "").strip()
        if not tok:
            raise KeyedError("gdriveErrNoToken", "Google did not send a token. Sign in with Google again.")
        return tok

    if access_token:
        return access_token

    raise _not_configured()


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
    data = _ask_google(req, 20.0)
    if not data.get("access_token") and not data.get("refresh_token"):
        raise KeyedError("gdriveErrNoToken", "Google did not send a token. Sign in with Google again.")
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
        data = _ask_google(req, 15.0)
        user = data.get("user") if isinstance(data.get("user"), dict) else {}
        return {
            "ok": True,
            "user": str(user.get("displayName") or ""),
            "email": str(user.get("emailAddress") or ""),
        }
    except Exception as exc:
        return _refusal(exc)


_KEEP = 30


def _prune_old_gdrive_backups(token: str, folder_id: str = "", keep: int = _KEEP) -> int:
    """Deletes all but the newest uploads of this server. Z9 only sees files that it put on the Drive itself. The upload has
    worked by now: a fault here goes to the log and does not make the backup a failed one."""
    if keep < 1:
        return 0
    q_parts = ["name contains 'Lannoc-cloud-'", "trashed = false"]
    if folder_id:
        safe_fid = folder_id.replace("'", "\\'")
        q_parts.append(f"'{safe_fid}' in parents")
    params = urllib.parse.urlencode({
        "q": " and ".join(q_parts),
        "orderBy": "createdTime desc",
        "fields": "files(id,name,createdTime)",
        "pageSize": "100",
    })
    try:
        req = urllib.request.Request(
            f"https://www.googleapis.com/drive/v3/files?{params}",
            headers={"Authorization": f"Bearer {token}"},
            method="GET",
        )
        listing = _ask_google(req, 20.0)
    except (KeyedError, OSError, ValueError) as exc:
        print(f"[google drive] the old backups could not be listed: {exc}", file=sys.stderr, flush=True)
        return 0
    files = [x for x in listing.get("files") or [] if str(x.get("name") or "").startswith("Lannoc-cloud-") and str(x["name"]).endswith(".zip")]
    removed = 0
    for item in files[keep:]:
        fid = str(item.get("id") or "").strip()
        if not fid:
            continue
        try:
            del_req = urllib.request.Request(
                f"https://www.googleapis.com/drive/v3/files/{urllib.parse.quote(fid, safe='')}",
                headers={"Authorization": f"Bearer {token}"},
                method="DELETE",
            )
            with urllib.request.urlopen(del_req, timeout=15.0) as resp:
                resp.read()
            removed += 1
        except OSError as exc:
            print(f"[google drive] an old backup could not be deleted: {exc}", file=sys.stderr, flush=True)
    return removed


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
            up = _ask_google(req, 60.0)
            pruned = _prune_old_gdrive_backups(token, folder_id)
            return {
                "ok": True,
                "pruned": pruned,
                "fileName": zip_name,
                "fileId": str(up.get("id") or ""),
                "message": f"Uploaded {zip_name} to Google Drive",
            }

        if shutil.which("gdrive"):
            proc = subprocess.run(["gdrive", "mutate", "upload", zip_path], capture_output=True, text=True, timeout=30.0)
            if proc.returncode != 0:
                return {"ok": False, "error": (proc.stderr or proc.stdout or "gdrive upload failed").strip()}
            return {"ok": True, "fileName": zip_name, "message": (proc.stdout or "Uploaded to Google Drive").strip()}

        raise _not_configured()
    except Exception as exc:
        return _refusal(exc)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ── Scheduled upload ("Cloud Auto" on the Topology Backups card) ─────────────
_AUTO_RETRY_SEC = 3600  # after a failed upload


def _auto_state_path(data_dir: Path) -> Path:
    return data_dir / "gdrive_auto_backup.json"


def auto_backup_status(data_dir: Path) -> dict[str, Any] | None:
    """The last scheduled upload for the backup card ({at, ok, file, error and its key}), or None before the first one."""
    st = read_json(_auto_state_path(data_dir), {})
    if not isinstance(st, dict) or not st.get("at"):
        return None
    return {"at": str(st["at"]), "ok": bool(st.get("ok")), "file": str(st.get("file") or ""), "error": str(st.get("error") or ""),
            "errorKey": str(st.get("errorKey") or ""), "errorParams": st.get("errorParams") or {}}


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


def run_auto_backup(data_dir: Path, upload_dir: Path, settings: dict[str, Any], log: Callable[[str], None],
                    notify: Callable[..., Any] | None = None) -> dict[str, Any]:
    """Uploads the scheduled backup and remembers how it went."""
    cfg = settings.get("googleDrive")
    cfg = dict(cfg) if isinstance(cfg, dict) else {}
    if cfg.get("enabled") is False:  # said out loud: whoever counts on the schedule must see that nothing goes out
        res = KeyedError("gdriveErrOff", "Google Drive is switched off, so nothing was uploaded.").refusal()
    else:
        res = cloud_backup_gdrive(str(upload_dir), cfg)
    ok, now = bool(res.get("ok")), time.time()
    st = read_json(_auto_state_path(data_dir), {})
    st = st if isinstance(st, dict) else {}
    failed_before = bool(st.get("at")) and not st.get("ok")
    st.update({"tryTs": now, "at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "ok": ok,
               "file": str(res.get("fileName") or ""), "error": "" if ok else str(res.get("error") or "")[:300],
               "errorKey": res.get("error_key", ""), "errorParams": res.get("error_params", {})})
    if ok:
        st["okTs"] = now
    write_json(_auto_state_path(data_dir), st)
    log(f"Scheduled Google Drive backup uploaded {st['file']}" if ok else f"Scheduled Google Drive backup failed: {st['error']}")
    if not ok and not failed_before and notify:
        notify("backup_failed", "gdrive-auto-backup", "Google Drive", f"The scheduled backup to Google Drive failed: {st['error']}")
    return res


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
# Sign-in and the admin check of the POST routes run in serve_map before the router. Google sends the browser back to
# the callback without a sign-in header, so it only accepts a one-time state that oauth-url handed out.

def _gdrive_cfg(req: Any) -> dict[str, Any]:
    raw = req.settings().get("googleDrive")
    out = dict(raw) if isinstance(raw, dict) else {}
    try:
        from lannoc_cloud_backup import load_cloud_backup_config
        cb = load_cloud_backup_config(req.data_dir)
        mapping = (
            ("gdriveEnabled", "enabled"),
            ("gdriveClientId", "clientId"),
            ("gdriveClientSecret", "clientSecret"),
            ("gdriveRefreshToken", "refreshToken"),
            ("gdriveAccessToken", "accessToken"),
            ("gdriveFolderId", "folderId"),
        )
        for src, dst in mapping:
            val = cb.get(src)
            if isinstance(val, bool):
                if val:
                    out[dst] = True
            elif str(val or "").strip():
                out[dst] = str(val).strip()
    except Exception:
        pass
    return out


def _request_origin(req: Any) -> str:
    proto = str(req.headers.get("X-Forwarded-Proto") or "http").split(",")[0].strip()
    host_hdr = str(req.headers.get("Host") or "localhost:30027").strip()
    return f"{proto}://{host_hdr}"


def _route_oauth_url(req: Any) -> None:
    client_id = str(req.query("clientId") or _gdrive_cfg(req).get("clientId") or "").strip()
    origin = str(req.query("origin") or _request_origin(req)).rstrip("/")
    redirect_uri = f"{origin}/api/cloud-backup/oauth-callback"
    if not req.is_admin():
        req.send(403, {"ok": False, "error": "Admin PIN or API Key required", "error_key": "baselineAuthReq"})
        return
    if not client_id:
        req.send(200, {"ok": False, "error": "Enter and save your OAuth2 Client ID first.", "error_key": "ui.gdriveClientIdRequired", "redirectUri": redirect_uri})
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


def _send_page(req: Any, title: str, refusal: dict[str, Any] | None = None, status: int = 200) -> None:
    send_sign_in_page(req, "gdrive", title, refusal, status)


def _route_oauth_callback(req: Any) -> None:
    err = str(req.query("error")).strip()
    code = str(req.query("code")).strip()
    if err:
        _send_page(req, "Google Drive Sign-In Cancelled", KeyedError("gdriveErrCancelled", f"Google ended the sign-in: {err[:100]}", {"reason": err[:100]}).refusal())
        return
    if not code:
        req.send_bytes(400, "text/html; charset=utf-8", b"Missing authorization code")
        return
    rec = req.service("take_oauth_state")("gdrive", str(req.query("state")).strip())
    if not rec:
        _send_page(req, "Google Drive Sign-In Failed", KeyedError("gdriveErrState", "The sign-in took too long or was not started here. Start it again.").refusal(), 400)
        return
    try:
        cfg = _gdrive_cfg(req)
        client_id = str(cfg.get("clientId") or "").strip()
        client_secret = str(cfg.get("clientSecret") or "").strip()
        if not client_id or not client_secret:
            raise KeyedError("ui.gdriveClientIdRequired", "Save OAuth2 Client ID and Client Secret in Settings first.")
        redirect_uri = rec[1] or f"{_request_origin(req)}/api/cloud-backup/oauth-callback"
        tokens = exchange_gdrive_oauth_code(client_id, client_secret, code, redirect_uri)
        upd: dict[str, Any] = {"enabled": True}
        unified_patch: dict[str, Any] = {"gdriveEnabled": True, "gdriveClientId": client_id, "gdriveClientSecret": client_secret}
        if tokens.get("refreshToken"):
            upd["refreshToken"] = tokens["refreshToken"]
            unified_patch["gdriveRefreshToken"] = tokens["refreshToken"]
        if tokens.get("accessToken"):
            upd["accessToken"] = tokens["accessToken"]
            unified_patch["gdriveAccessToken"] = tokens["accessToken"]
        from lannoc_cloud_backup import save_cloud_backup_config
        save_cloud_backup_config(req.data_dir, unified_patch)
        req.service("save_runtime_settings")({"googleDrive": upd})
        _send_page(req, "✓ Google Drive Connected")
    except Exception as exc:
        _send_page(req, "Google Drive Sign-In Failed", _refusal(exc))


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
