"""Automated settings & snapshot backup to TrueNAS and Google Drive.
Extracted from modules/map/lannoc_telemetry.py.
"""
from __future__ import annotations

import base64
import csv
import datetime
import hashlib
import html
import html as html_lib
import io
import ipaddress
import json
import os
import platform
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)

# 6. Automated Settings & Snapshot Backup to TrueNAS & Google Drive
# ══════════════════════════════════════════════════════════════════════════════

def _cloud_backup_file(data_dir: Path) -> Path:
    return data_dir / "v52_cloud_backup.json"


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
}


def get_cloud_backup_config(data_dir: Path) -> Dict[str, Any]:
    raw = _read_json(_cloud_backup_file(data_dir), {})
    cfg = dict(_DEFAULT_CLOUD_BACKUP)
    if isinstance(raw, dict):
        cfg.update(raw)
    return {"ok": True, "config": cfg}


def save_cloud_backup_config(data_dir: Path, body: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_cloud_backup_config(data_dir)["config"]
    for k in (
        "scheduleEnabled", "scheduleTime", "retentionCount",
        "truenasEnabled", "truenasMode", "truenasUrl", "truenasHost", "truenasPort",
        "truenasUser", "truenasPass", "truenasApiKey", "truenasPath",
        "gdriveEnabled", "gdriveFolderId", "gdriveAccessToken",
        "gdriveClientId", "gdriveClientSecret", "gdriveRefreshToken",
    ):
        if k in body:
            cur[k] = body[k]
    cur["scheduleEnabled"] = bool(cur.get("scheduleEnabled", False))
    cur["truenasEnabled"] = bool(cur.get("truenasEnabled", False))
    cur["gdriveEnabled"] = bool(cur.get("gdriveEnabled", False))
    try:
        cur["retentionCount"] = max(1, min(90, int(cur.get("retentionCount") or 14)))
    except Exception:
        cur["retentionCount"] = 14
    _write_json(_cloud_backup_file(data_dir), cur)
    return get_cloud_backup_config(data_dir)


def build_backup_bundle_zip(data_dir: Path) -> Tuple[str, bytes]:
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    fname = f"lannoc-backup-{ts}.zip"
    buf = io.BytesIO()
    included: List[str] = []
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(data_dir.glob("*.json")):
            try:
                zf.write(p, arcname=p.name)
                included.append(p.name)
            except Exception:
                pass
        brand_dir = data_dir / "v48_branding"
        if brand_dir.exists():
            for bp in brand_dir.iterdir():
                if bp.is_file():
                    try:
                        zf.write(bp, arcname=f"v48_branding/{bp.name}")
                        included.append(f"v48_branding/{bp.name}")
                    except Exception:
                        pass
        manifest = {"createdAt": _now_iso(), "files": included, "version": "5.2"}
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
    return fname, buf.getvalue()


def _record_backup_run(data_dir: Path, target: str, ok: bool, msg: str, fname: str, size_bytes: int) -> None:
    cur = get_cloud_backup_config(data_dir)["config"]
    now = _now_iso()
    status_line = ("OK: " if ok else "ERR: ") + msg[:180]
    if target == "truenas":
        cur["lastTruenasStatus"] = status_line
        cur["lastTruenasAt"] = now
    elif target == "gdrive":
        cur["lastGdriveStatus"] = status_line
        cur["lastGdriveAt"] = now
    hist = list(cur.get("history") or [])
    hist.insert(0, {"ts": now, "target": target, "ok": ok, "file": fname, "bytes": size_bytes, "message": msg[:180]})
    cur["history"] = hist[:25]
    _write_json(_cloud_backup_file(data_dir), cur)


def run_truenas_backup(data_dir: Path) -> Dict[str, Any]:
    cfg = get_cloud_backup_config(data_dir)["config"]
    mode = str(cfg.get("truenasMode") or "webdav").strip().lower()
    fname, payload = build_backup_bundle_zip(data_dir)
    rpath = str(cfg.get("truenasPath") or "/lannoc-backups").strip().rstrip("/")

    try:
        if mode == "webdav":
            base = str(cfg.get("truenasUrl") or "").strip().rstrip("/")
            if not base:
                return {"ok": False, "error": "TrueNAS WebDAV URL is required (e.g. https://truenas.lan:8081/backups)."}
            put_url = f"{base}/{fname}"
            headers = {"Content-Type": "application/zip", "User-Agent": "LAN-NOC-Backup/5.2"}
            user = str(cfg.get("truenasUser") or "").strip()
            pw = str(cfg.get("truenasPass") or "")
            if user:
                tok = base64.b64encode(f"{user}:{pw}".encode("utf-8")).decode("ascii")
                headers["Authorization"] = f"Basic {tok}"
            req = urllib.request.Request(put_url, data=payload, headers=headers, method="PUT")
            with urllib.request.urlopen(req, timeout=20) as resp:
                msg = f"TrueNAS WebDAV uploaded {fname} ({len(payload)} B, HTTP {resp.status})"
        elif mode == "sftp":
            host = str(cfg.get("truenasHost") or "").strip()
            port = int(cfg.get("truenasPort") or 22)
            user = str(cfg.get("truenasUser") or "root").strip()
            pw = str(cfg.get("truenasPass") or "")
            if not host:
                return {"ok": False, "error": "TrueNAS SFTP host is required."}
            try:
                import paramiko  # type: ignore
                tr = paramiko.Transport((host, port))
                tr.connect(username=user, password=pw)
                sftp = paramiko.SFTPClient.from_transport(tr)
                try:
                    with sftp.file(f"{rpath}/{fname}", "wb") as rf:
                        rf.write(payload)
                finally:
                    sftp.close()
                    tr.close()
                msg = f"TrueNAS SFTP uploaded {fname} ({len(payload)} B) to {host}:{rpath}"
            except ImportError:
                scp_bin = shutil.which("scp")
                if not scp_bin:
                    return {"ok": False, "error": "SFTP requires paramiko or OpenSSH scp (or switch TrueNAS mode to WebDAV)."}
                with tempfile.NamedTemporaryFile(prefix="lannoc_tn_", suffix=".zip", delete=False) as tf:
                    tf.write(payload)
                    tmp_path = tf.name
                try:
                    dest = f"{user}@{host}:{rpath}/{fname}"
                    proc = subprocess.run([scp_bin, "-P", str(port), "-o", "BatchMode=yes", tmp_path, dest], capture_output=True, text=True, timeout=20)
                    if proc.returncode != 0:
                        raise RuntimeError((proc.stderr or proc.stdout or "scp failed").strip()[:160])
                    msg = f"TrueNAS SCP uploaded {fname} to {host}:{rpath}"
                finally:
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass
        else:
            # TrueNAS API / S3 HTTP endpoint
            base = str(cfg.get("truenasUrl") or "").strip().rstrip("/")
            if not base:
                return {"ok": False, "error": "TrueNAS URL is required."}
            headers = {"Content-Type": "application/zip"}
            if cfg.get("truenasApiKey"):
                headers["Authorization"] = f"Bearer {cfg['truenasApiKey']}"
            req = urllib.request.Request(f"{base}/{fname}", data=payload, headers=headers, method="PUT")
            with urllib.request.urlopen(req, timeout=20) as resp:
                msg = f"TrueNAS uploaded {fname} (HTTP {resp.status})"
        _record_backup_run(data_dir, "truenas", True, msg, fname, len(payload))
        return {"ok": True, "message": msg, "file": fname, "bytes": len(payload)}
    except Exception as exc:
        err = str(exc)[:200]
        _record_backup_run(data_dir, "truenas", False, err, fname, len(payload))
        return {"ok": False, "error": err}


def _refresh_gdrive_token(cfg: Dict[str, Any]) -> str:
    access = str(cfg.get("gdriveAccessToken") or "").strip()
    cid = str(cfg.get("gdriveClientId") or "").strip()
    csec = str(cfg.get("gdriveClientSecret") or "").strip()
    rtok = str(cfg.get("gdriveRefreshToken") or "").strip()
    if cid and csec and rtok:
        form = urllib.parse.urlencode({
            "client_id": cid, "client_secret": csec, "refresh_token": rtok, "grant_type": "refresh_token"
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://oauth2.googleapis.com/token",
            data=form,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            jd = json.loads(resp.read().decode("utf-8", "ignore"))
            if jd.get("access_token"):
                return str(jd["access_token"])
    return access


def run_gdrive_backup(data_dir: Path) -> Dict[str, Any]:
    cfg = get_cloud_backup_config(data_dir)["config"]
    fname, payload = build_backup_bundle_zip(data_dir)
    try:
        token = _refresh_gdrive_token(cfg)
        if not token:
            return {"ok": False, "error": "Google Drive OAuth2 Access Token or Refresh Token + Client ID/Secret is required."}
        meta: Dict[str, Any] = {"name": fname, "mimeType": "application/zip"}
        fid = str(cfg.get("gdriveFolderId") or "").strip()
        if fid:
            meta["parents"] = [fid]
        boundary = f"lannoc_gd_{int(time.time() * 1000)}"
        body = (
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
            f"{json.dumps(meta)}\r\n"
            f"--{boundary}\r\nContent-Type: application/zip\r\n\r\n"
        ).encode("utf-8") + payload + f"\r\n--{boundary}--\r\n".encode("utf-8")
        req = urllib.request.Request(
            "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart",
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": f"multipart/related; boundary={boundary}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            jd = json.loads(resp.read().decode("utf-8", "ignore"))
            file_id = jd.get("id") or "uploaded"
            msg = f"Google Drive uploaded {fname} ({len(payload)} B, id={file_id})"
        _record_backup_run(data_dir, "gdrive", True, msg, fname, len(payload))
        return {"ok": True, "message": msg, "file": fname, "bytes": len(payload)}
    except Exception as exc:
        err = str(exc)[:200]
        _record_backup_run(data_dir, "gdrive", False, err, fname, len(payload))
        return {"ok": False, "error": err}


_cloud_sched_started = False


def start_cloud_backup_scheduler(data_dir: Path) -> None:
    global _cloud_sched_started
    if _cloud_sched_started:
        return
    _cloud_sched_started = True

    def _loop() -> None:
        last_day = ""
        while True:
            time.sleep(30)
            try:
                now = datetime.datetime.now()
                day_key = now.strftime("%Y-%m-%d")
                if day_key == last_day:
                    continue
                cfg = get_cloud_backup_config(data_dir)["config"]
                if not cfg.get("scheduleEnabled"):
                    continue
                hhmm = str(cfg.get("scheduleTime") or "03:00").strip()
                if now.strftime("%H:%M") != hhmm:
                    continue
                last_day = day_key
                if cfg.get("truenasEnabled"):
                    run_truenas_backup(data_dir)
                if cfg.get("gdriveEnabled"):
                    run_gdrive_backup(data_dir)
            except Exception:
                pass

    threading.Thread(target=_loop, name="lannoc-cloud-backup-sched", daemon=True).start()


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v52_cloud_backup_get(req: Any) -> None:
    req.send(200, get_cloud_backup_config(req.data_dir))


def route_v52_cloud_backup_save(req: Any) -> None:
    req.send(200, save_cloud_backup_config(req.data_dir, req.body()))


def route_v52_cloud_backup_zip(req: Any) -> None:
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

