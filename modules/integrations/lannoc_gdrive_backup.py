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
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from typing import Any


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
    zip_path = os.path.join(tempfile.gettempdir(), zip_name)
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
        try:
            if os.path.exists(zip_path):
                os.remove(zip_path)
        except Exception:
            pass
