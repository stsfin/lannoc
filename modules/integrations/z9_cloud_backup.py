"""Automatic backup of all Z9 settings to TrueNAS (WebDAV, SFTP, HTTP) and Google Drive (/api/v52/cloud-backup/*).

One ZIP holds every settings file of the data folder, passwords and signing keys included. So the settings, the ZIP and
the runs are for administrators, and saved passwords are never sent back to the page: it only learns which ones are set.
The daily run catches up when the server was off at the set time, tells through the alert channel when it fails, and
deletes the oldest of its own earlier uploads beyond the number to keep. It never deletes a file it did not upload.
"""
from __future__ import annotations

import base64
import datetime
import io
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import sqlite3
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import ssh_password
import z9_data_store
from business_mode import LOCAL_FILE, local_accounts_file
from z9_common import KeyedError, now_iso, read_json, write_json

_LOCK = threading.RLock()
_EVERY_SEC = 30
_AGENT = {"User-Agent": "Z9-Control-Center-Backup"}
SECRETS = ("truenasPass", "truenasApiKey", "gdriveAccessToken", "gdriveClientSecret", "gdriveRefreshToken")
_NOT_IN_ZIP = {"auth_sessions.json"}  # signed-in sessions: worthless in a restore, dangerous in other hands

_DEFAULT_CLOUD_BACKUP = {
    "scheduleEnabled": False,
    "scheduleTime": "03:00",
    "retentionCount": 14,
    "truenasEnabled": False,
    "truenasMode": "webdav",  # webdav | sftp | api
    "truenasUrl": "",
    "truenasHost": "",
    "truenasPort": 22,
    "truenasUser": "",
    "truenasPass": "",
    "truenasApiKey": "",
    "truenasPath": "/lannoc-backups",
    "gdriveEnabled": False,
    "gdriveFolderId": "",
    "gdriveAccessToken": "",
    "gdriveClientId": "",
    "gdriveClientSecret": "",
    "gdriveRefreshToken": "",
    "lastTruenasStatus": "",
    "lastTruenasAt": "",
    "lastGdriveStatus": "",
    "lastGdriveAt": "",
    "history": [],
    "uploaded": [],  # files this feature uploaded and still keeps: {target, place, name, id}
    "lastScheduledDay": "",
}


class BackupError(Exception):
    """A backup that cannot run, with the text key the page translates."""

    def __init__(self, key: str, text: str):
        super().__init__(text)
        self.key = key


def _cloud_backup_file(data_dir: Path) -> Path:
    return data_dir / "v52_cloud_backup.json"


def _load(data_dir: Path) -> Dict[str, Any]:
    raw = read_json(_cloud_backup_file(data_dir), {})
    return {**_DEFAULT_CLOUD_BACKUP, **(raw if isinstance(raw, dict) else {})}


def export_gdrive_dict(data_dir: Path) -> Dict[str, Any]:
    """Return Google Drive fields from the single unified v52_cloud_backup.json store."""
    cfg = _load(data_dir)
    return {
        "enabled": bool(cfg.get("gdriveEnabled")),
        "folderId": str(cfg.get("gdriveFolderId") or ""),
        "accessToken": str(cfg.get("gdriveAccessToken") or ""),
        "clientId": str(cfg.get("gdriveClientId") or ""),
        "clientSecret": str(cfg.get("gdriveClientSecret") or ""),
        "refreshToken": str(cfg.get("gdriveRefreshToken") or ""),
    }


def migrate_legacy_gdrive_settings(data_dir: Path, saved_settings: Dict[str, Any] | None) -> bool:
    """One-time migration of legacy settings['googleDrive'] into the unified v52_cloud_backup.json store."""
    legacy = (saved_settings or {}).get("googleDrive")
    if not isinstance(legacy, dict):
        return False
    mapping = {
        "clientId": "gdriveClientId",
        "clientSecret": "gdriveClientSecret",
        "refreshToken": "gdriveRefreshToken",
        "accessToken": "gdriveAccessToken",
        "folderId": "gdriveFolderId",
    }
    with _LOCK:
        cur = _load(data_dir)
        if cur.get("gdriveMoved"):
            return False
        changed = False
        for old_k, new_k in mapping.items():
            val = str(legacy.get(old_k) or "").strip()
            if val and not str(cur.get(new_k) or "").strip():
                cur[new_k] = val
                changed = True
        if legacy.get("enabled") and not cur.get("gdriveEnabled") and any(cur.get(k) for k in ("gdriveRefreshToken", "gdriveAccessToken")):
            cur["gdriveEnabled"] = True
            changed = True
        cur["gdriveMoved"] = True
        write_json(_cloud_backup_file(data_dir), cur)
    return changed


def get_cloud_backup_config(data_dir: Path) -> Dict[str, Any]:
    """The settings without passwords and tokens; "saved" names the ones that are set."""
    cfg = _load(data_dir)
    saved = [k for k in SECRETS if cfg.get(k)]
    for k in (*SECRETS, "uploaded", "gdriveMoved"):
        cfg.pop(k, None)
    return {"ok": True, "config": {**cfg, "saved": saved}}


def schedule_time(value: Any) -> str:
    """ "3:00" -> "03:00"; raises BackupError for anything that is no time of day."""
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", str(value or ""))
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        raise BackupError("cbErrTime", "Enter the time as HH:MM, for example 03:00.")
    return f"{int(m[1]):02d}:{m[2]}"


def save_cloud_backup_config(data_dir: Path, body: Dict[str, Any], now: Optional[datetime.datetime] = None) -> Dict[str, Any]:
    now = now or datetime.datetime.now()
    with _LOCK:
        cur = _load(data_dir)
        before = (cur["scheduleEnabled"], cur["scheduleTime"])
        for k in ("truenasMode", "truenasUrl", "truenasHost", "truenasPort", "truenasUser", "truenasPath",
                  "gdriveFolderId", "gdriveClientId"):
            if k in body:
                cur[k] = body[k]
        for k in SECRETS:  # the page never gets the saved value, so an empty field means "keep it"
            if body.get(k):
                cur[k] = str(body[k])
        if body.get("gdriveClear"):
            cur.update(gdriveAccessToken="", gdriveClientSecret="", gdriveRefreshToken="", gdriveMoved=True)
            body = {**body, "gdriveEnabled": False}
        for k in ("scheduleEnabled", "truenasEnabled", "gdriveEnabled"):
            cur[k] = bool(body.get(k, cur[k]))
        if "scheduleTime" in body:
            cur["scheduleTime"] = schedule_time(body["scheduleTime"])
        try:
            cur["retentionCount"] = max(1, min(90, int(body.get("retentionCount", cur["retentionCount"]))))
        except (TypeError, ValueError):
            cur["retentionCount"] = 14
        if (cur["scheduleEnabled"], cur["scheduleTime"]) != before and now.strftime("%H:%M") >= cur["scheduleTime"]:
            cur["lastScheduledDay"] = now.strftime("%Y-%m-%d")  # today's time has passed: the first run is tomorrow
        write_json(_cloud_backup_file(data_dir), cur)
    return get_cloud_backup_config(data_dir)


def build_backup_bundle_zip(data_dir: Path) -> Tuple[str, bytes]:
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    fname = f"z9-backup-{ts}.zip"
    buf = io.BytesIO()
    included: List[str] = []
    skipped: List[str] = []
    files = [p for p in sorted(data_dir.glob("*.json")) if p.name not in _NOT_IN_ZIP and p.name not in z9_data_store.DOCUMENTS]
    brand_dir = data_dir / "v48_branding"
    if brand_dir.is_dir():
        files += [p for p in sorted(brand_dir.iterdir()) if p.is_file()]
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            name = p.relative_to(data_dir).as_posix()
            try:
                zf.writestr(name, p.read_bytes())
                included.append(name)
            except OSError:
                skipped.append(name)
        for name in z9_data_store.DOCUMENTS:  # as files, which Z9 takes in when they are put back
            try:
                doc = z9_data_store.read(data_dir, name)
            except KeyedError:
                skipped.append(name)
                continue
            if any(doc.values()):
                zf.writestr(name, json.dumps(doc, ensure_ascii=False))
                included.append(name)
        try:
            accounts = local_accounts_file(data_dir)
            if accounts:
                zf.writestr(LOCAL_FILE, accounts)
                included.append(LOCAL_FILE)
        except (OSError, sqlite3.Error):
            skipped.append(LOCAL_FILE)
        zf.writestr("manifest.json", json.dumps({"createdAt": now_iso(), "files": included, "skipped": skipped}, indent=2))
    return fname, buf.getvalue()


def _record_backup_run(data_dir: Path, target: str, ok: bool, msg: str, fname: str, size_bytes: int, key: str = "", params: Optional[Dict[str, Any]] = None,
                       uploaded: Optional[List[Dict[str, str]]] = None) -> None:
    name = "Truenas" if target == "truenas" else "Gdrive"
    with _LOCK:
        cur = _load(data_dir)
        now = now_iso()
        cur[f"last{name}Status"] = ("OK: " if ok else "ERR: ") + msg[:180]
        cur[f"last{name}At"] = now
        cur["history"] = [{"ts": now, "target": target, "ok": ok, "file": fname, "bytes": size_bytes, "message": msg[:180],
                           "error_key": key, "error_params": params or {}}, *(cur.get("history") or [])][:25]
        if uploaded is not None:
            cur["uploaded"] = uploaded
        write_json(_cloud_backup_file(data_dir), cur)


def _http(url: str, method: str, headers: Dict[str, str], data: Optional[bytes] = None) -> Tuple[int, bytes]:
    req = urllib.request.Request(url, data=data, headers={**_AGENT, **headers}, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.status, resp.read()


class _HttpPlace:
    """WebDAV with user name and password, or any HTTP address that takes PUT and DELETE with a bearer token."""

    def __init__(self, cfg: Dict[str, Any], mode: str):
        self.base = str(cfg.get("truenasUrl") or "").strip().rstrip("/")
        if not self.base.startswith(("http://", "https://")):
            raise BackupError("cbErrUrl", "Enter the server address first, starting with http:// or https://.")
        self.headers: Dict[str, str] = {}
        user, pw = str(cfg.get("truenasUser") or "").strip(), str(cfg.get("truenasPass") or "")
        if mode == "webdav":
            if user:
                self.headers["Authorization"] = "Basic " + base64.b64encode(f"{user}:{pw}".encode("utf-8")).decode("ascii")
        elif cfg.get("truenasApiKey") or pw:  # the page has one field for both
            self.headers["Authorization"] = f"Bearer {cfg.get('truenasApiKey') or pw}"
        self.place = f"{mode}|{self.base}"

    def put(self, name: str, payload: bytes) -> str:
        _http(f"{self.base}/{name}", "PUT", {**self.headers, "Content-Type": "application/zip"}, payload)
        return ""

    def delete(self, item: Dict[str, str]) -> None:
        _http(f"{self.base}/{item['name']}", "DELETE", self.headers)


class _SftpPlace:
    """SFTP with a password, or with the server's own SSH key."""

    def __init__(self, cfg: Dict[str, Any]):
        self.host, self.user = str(cfg.get("truenasHost") or "").strip(), str(cfg.get("truenasUser") or "root").strip()
        self.port, self.pw = int(cfg.get("truenasPort") or 22), str(cfg.get("truenasPass") or "")
        self.path = "/" + str(cfg.get("truenasPath") or "/lannoc-backups").strip().strip("/")
        if not re.fullmatch(r"[A-Za-z0-9.:_\[\]-]+", self.host) or self.host.startswith("-") \
                or self.user.startswith("-") or re.search(r'["\\\r\n]', self.path + self.user):
            raise BackupError("cbErrHost", "Enter the SFTP server first.")
        self.place = f"sftp|{self.user}@{self.host}:{self.port}{self.path}"
        self.folders = ["/" + "/".join(self.path.strip("/").split("/")[:i + 1]) for i in range(self.path.strip("/").count("/") + 1)]

    def put(self, name: str, payload: bytes) -> str:
        ssh_password.upload(self.host, self.port, self.user, self.pw, self.path, [(name, payload)], 120.0, make=self.folders)
        return ""

    def delete(self, item: Dict[str, str]) -> None:
        ssh_password.sftp(self.host, self.port, self.user, self.pw, [f"rm {ssh_password.quoted(self.path + '/' + item['name'])}"], 120.0)


def _refresh_gdrive_token(cfg: Dict[str, Any]) -> str:
    cid, csec, rtok = (str(cfg.get(k) or "").strip() for k in ("gdriveClientId", "gdriveClientSecret", "gdriveRefreshToken"))
    if cid and csec and rtok:
        form = urllib.parse.urlencode({"client_id": cid, "client_secret": csec, "refresh_token": rtok,
                                       "grant_type": "refresh_token"}).encode("utf-8")
        _, raw = _http("https://oauth2.googleapis.com/token", "POST", {"Content-Type": "application/x-www-form-urlencoded"}, form)
        token = json.loads(raw.decode("utf-8", "ignore")).get("access_token")
        if token:
            return str(token)
    return str(cfg.get("gdriveAccessToken") or "").strip()


class _DrivePlace:
    def __init__(self, cfg: Dict[str, Any]):
        self.token = _refresh_gdrive_token(cfg)
        if not self.token:
            raise BackupError("cbErrGoogle", "Enter a Google access token, or a client ID, client secret and refresh token.")
        self.folder = str(cfg.get("gdriveFolderId") or "").strip()
        self.place = f"gdrive|{self.folder}"

    def put(self, name: str, payload: bytes) -> str:
        meta: Dict[str, Any] = {"name": name, "mimeType": "application/zip"}
        if self.folder:
            meta["parents"] = [self.folder]
        boundary = f"z9_backup_{int(time.time() * 1000)}"
        body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n"
                f"--{boundary}\r\nContent-Type: application/zip\r\n\r\n").encode("utf-8") + payload + f"\r\n--{boundary}--\r\n".encode("utf-8")
        _, raw = _http("https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart", "POST",
                       {"Authorization": f"Bearer {self.token}", "Content-Type": f"multipart/related; boundary={boundary}"}, body)
        return str(json.loads(raw.decode("utf-8", "ignore")).get("id") or "")

    def delete(self, item: Dict[str, str]) -> None:
        if item.get("id"):
            _http(f"https://www.googleapis.com/drive/v3/files/{urllib.parse.quote(item['id'], safe='')}", "DELETE",
                  {"Authorization": f"Bearer {self.token}"})


def drop_old(place: Any, uploaded: List[Dict[str, str]], keep: int) -> List[Dict[str, str]]:
    """Deletes the oldest uploads to this place beyond the newest `keep`; one that cannot be deleted is tried again next time."""
    here = [u for u in uploaded if u.get("place") == place.place]  # newest first
    gone = []
    for item in here[keep:]:
        try:
            place.delete(item)
        except urllib.error.HTTPError as exc:
            if exc.code not in (404, 410):
                continue
        except FileNotFoundError:
            pass
        except Exception:
            continue
        gone.append(item)
    return [u for u in uploaded if u not in gone]


def _run(data_dir: Path, target: str) -> Dict[str, Any]:
    cfg = _load(data_dir)
    fname, payload = build_backup_bundle_zip(data_dir)
    try:
        mode = str(cfg.get("truenasMode") or "webdav").strip().lower()
        place = _DrivePlace(cfg) if target == "gdrive" else _SftpPlace(cfg) if mode == "sftp" else _HttpPlace(cfg, mode)
        file_id = place.put(fname, payload)
        uploaded = [{"target": target, "place": place.place, "name": fname, "id": file_id}, *(cfg.get("uploaded") or [])]
        uploaded = drop_old(place, uploaded, int(cfg.get("retentionCount") or 14))
        msg = f"Uploaded {fname}."
        _record_backup_run(data_dir, target, True, msg, fname, len(payload), uploaded=uploaded)
        return {"ok": True, "message": msg, "message_key": "cbUploaded", "file": fname, "bytes": len(payload)}
    except Exception as exc:
        err, key, params = str(exc)[:200], getattr(exc, "key", ""), getattr(exc, "params", {})
        _record_backup_run(data_dir, target, False, err, fname, len(payload), key, params)
        return {"ok": False, "error": err, **({"error_key": key, "error_params": params} if key else {})}


def run_truenas_backup(data_dir: Path) -> Dict[str, Any]:
    return _run(data_dir, "truenas")


def run_gdrive_backup(data_dir: Path) -> Dict[str, Any]:
    return _run(data_dir, "gdrive")


def run_scheduled(data_dir: Path, now: datetime.datetime, notify: Optional[Callable[..., Any]] = None) -> List[str]:
    """Runs the daily backup once per day, at the set time or as soon after it as the server is up."""
    with _LOCK:
        cfg = _load(data_dir)
        today = now.strftime("%Y-%m-%d")
        try:
            due = schedule_time(cfg["scheduleTime"])
        except BackupError:  # saved before the time was checked
            due = "03:00"
        if not cfg["scheduleEnabled"] or cfg["lastScheduledDay"] == today or now.strftime("%H:%M") < due:
            return []
        cfg["lastScheduledDay"] = today
        write_json(_cloud_backup_file(data_dir), cfg)
    ran = []
    for target, label in (("truenas", "TrueNAS"), ("gdrive", "Google Drive")):
        if cfg[f"{target}Enabled"]:
            res = _run(data_dir, target)
            ran.append(target)
            if not res["ok"] and notify:
                notify("backup_failed", f"cloud-backup-{target}", label, f"Automatic backup to {label} failed: {res['error']}", now_iso())
    return ran


_cloud_sched_started = False


def start_cloud_backup_scheduler(data_dir: Path, stop_event: Optional[threading.Event] = None,
                                 notify: Optional[Callable[..., Any]] = None, log: Callable[[str], None] = print) -> None:
    global _cloud_sched_started
    if _cloud_sched_started:
        return
    _cloud_sched_started = True
    stop = stop_event or threading.Event()

    def _loop() -> None:
        while not stop.wait(_EVERY_SEC):
            try:
                run_scheduled(data_dir, datetime.datetime.now(), notify)
            except Exception as exc:
                log(f"Automatic backup failed: {exc}")

    threading.Thread(target=_loop, name="z9-cloud-backup-sched", daemon=True).start()


# ── HTTP routes (modules/core/z9_router.py) ──────────────────────────────
def _admin(req: Any) -> bool:
    """Reads are open to every signed-in user by default; these hold every password of the server."""
    if req.http._report_admin_ok():
        return True
    req.send(403, {"ok": False, "error": "Sign in as an administrator, or use an API key", "error_key": "baselineAuthReq"})
    return False


def route_v52_cloud_backup_get(req: Any) -> None:
    if _admin(req):
        migrate_legacy_gdrive_settings(req.data_dir, req.settings())
        req.send(200, get_cloud_backup_config(req.data_dir))


def route_v52_cloud_backup_save(req: Any) -> None:
    try:
        body = req.body()
        res = save_cloud_backup_config(req.data_dir, body)
        if body.get("gdriveClear"):  # also what the old Google Drive card saved
            req.update_settings(lambda cur: cur.pop("googleDrive", None))
        req.send(200, res)
    except BackupError as exc:
        req.send(400, {"ok": False, "error": str(exc), "error_key": exc.key})


def route_v52_cloud_backup_zip(req: Any) -> None:
    if _admin(req):
        fname, payload = build_backup_bundle_zip(req.data_dir)
        req.send_bytes(200, "application/zip", payload, {"Content-Disposition": f'attachment; filename="{fname}"'})


def route_v52_cloud_backup_truenas(req: Any) -> None:
    req.send_result(run_truenas_backup(req.data_dir))


def route_v52_cloud_backup_gdrive(req: Any) -> None:
    req.send_result(run_gdrive_backup(req.data_dir))


ROUTES = [
    ("GET", "/api/v52/cloud-backup/config", route_v52_cloud_backup_get, None),
    ("POST", "/api/v52/cloud-backup/config", route_v52_cloud_backup_save, None),
    ("GET", "/api/v52/cloud-backup/download.zip", route_v52_cloud_backup_zip, None),
    ("POST", "/api/v52/cloud-backup/run-truenas", route_v52_cloud_backup_truenas, None),
    ("POST", "/api/v52/cloud-backup/run-gdrive", route_v52_cloud_backup_gdrive, None),
]
