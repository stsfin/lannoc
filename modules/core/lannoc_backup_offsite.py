"""Z9 Control Center — Encrypted Offsite Backup Extension (Local/SMB, WebDAV/Nextcloud, S3/MinIO).

Extends Z9 Control Center's existing backup system with authenticated PBKDF2+CTR+HMAC-SHA256 encryption,
retention pruning, and pure-stdlib offsite uploads (zero third-party dependencies).
"""
from __future__ import annotations

import base64
import datetime
import gzip
import hashlib
import hmac
import json
import os
import secrets
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from lannoc_common import read_json, write_json

_OFFSITE_LOCK = threading.Lock()
_MAGIC = b"LNOCBK1\n"
_SECRET_FIELDS = ("passphrase", "webdav_password", "s3_secret_key")


class OffsiteConfigError(ValueError):
    """A setting the chosen target needs is missing; error_key names the translated message."""

    def __init__(self, message: str, error_key: str) -> None:
        super().__init__(message)
        self.error_key = error_key


_PASSPHRASE_REQUIRED = {
    "ok": False,
    "error": "Encrypt is on, but no passphrase is set. Set a passphrase or turn Encrypt off.",
    "error_key": "offsiteErrPassphraseRequired",
}


def _cfg_path(data_dir: Path) -> Path:
    return data_dir / "backup_offsite.json"


def _default_cfg() -> dict[str, Any]:
    return {
        "enabled": False,
        "target_type": "local_folder",  # local_folder | webdav | s3
        "encrypt": True,
        "passphrase": "",
        "keep_count": 14,
        "local_path": "",
        "webdav_url": "",
        "webdav_user": "",
        "webdav_password": "",
        "s3_endpoint": "",
        "s3_bucket": "",
        "s3_prefix": "lannoc-backups/",
        "s3_region": "us-east-1",
        "s3_access_key": "",
        "s3_secret_key": "",
        "last_sync_at": "",
        "last_sync_ok": None,
        "last_sync_error": "",
        "last_sync_error_key": "",
        "last_file": "",
    }


def load_offsite_config(data_dir: Path, redact: bool = True) -> dict[str, Any]:
    with _OFFSITE_LOCK:
        cfg = _default_cfg()
        p = _cfg_path(data_dir)
        if p.is_file():
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    cfg.update(raw)
            except Exception:
                pass
    if redact:
        out = dict(cfg)
        for sf in _SECRET_FIELDS:
            out[f"{sf}_set"] = bool(out.get(sf))
            out[sf] = "__KEEP__" if out.get(sf) else ""
        return out
    return cfg


def save_offsite_config(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(body, dict):
        return {"ok": False, "error": "Invalid config payload"}
    with _OFFSITE_LOCK:
        cur = _default_cfg()
        p = _cfg_path(data_dir)
        if p.is_file():
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    cur.update(raw)
            except Exception:
                pass
        tt = str(body.get("target_type", cur["target_type"]) or "local_folder").strip().lower()
        if tt not in ("local_folder", "webdav", "s3"):
            return {"ok": False, "error": f"Unsupported target_type '{tt}'"}
        cur["enabled"] = bool(body.get("enabled", cur["enabled"]))
        cur["target_type"] = tt
        cur["encrypt"] = bool(body.get("encrypt", cur["encrypt"]))
        cur["keep_count"] = max(1, min(365, int(body.get("keep_count", cur["keep_count"]) or 14)))
        for k in ("local_path", "webdav_url", "webdav_user", "s3_endpoint", "s3_bucket", "s3_prefix", "s3_region", "s3_access_key"):
            if k in body:
                cur[k] = str(body.get(k) or "").strip()[:512]
        for sf in _SECRET_FIELDS:
            if sf in body:
                val = str(body.get(sf) or "")
                if val != "__KEEP__":
                    cur[sf] = val[:256]
        if cur["enabled"] and cur["encrypt"] and not cur["passphrase"]:
            return dict(_PASSPHRASE_REQUIRED)
        write_json(p, cur)  # atomic and readable by the owner only: it holds the passphrase and passwords
    return {"ok": True, "config": load_offsite_config(data_dir, redact=True)}


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out.extend(hmac.new(enc_key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest())
        counter += 1
    return bytes(out[:length])


def encrypt_backup_bytes(plaintext: bytes, passphrase: str) -> bytes:
    """Authenticated stream encryption (PBKDF2-HMAC-SHA256 + HMAC-CTR + Encrypt-then-MAC)."""
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, 120_000, dklen=64)
    enc_key, mac_key = dk[:32], dk[32:]
    ks = _keystream(enc_key, nonce, len(plaintext))
    ct = bytes(a ^ b for a, b in zip(plaintext, ks))
    tag = hmac.new(mac_key, _MAGIC + salt + nonce + ct, hashlib.sha256).digest()
    return _MAGIC + salt + nonce + tag + ct


def decrypt_backup_bytes(blob: bytes, passphrase: str) -> bytes:
    if not blob.startswith(_MAGIC) or len(blob) < len(_MAGIC) + 64:
        raise ValueError("Not a valid encrypted LAN NOC backup archive")
    off = len(_MAGIC)
    salt = blob[off:off + 16]
    nonce = blob[off + 16:off + 32]
    tag = blob[off + 32:off + 64]
    ct = blob[off + 64:]
    dk = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, 120_000, dklen=64)
    enc_key, mac_key = dk[:32], dk[32:]
    expected = hmac.new(mac_key, _MAGIC + salt + nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise ValueError("Invalid passphrase or corrupted backup archive")
    ks = _keystream(enc_key, nonce, len(ct))
    return bytes(a ^ b for a, b in zip(ct, ks))


def build_snapshot_archive(data_dir: Path, topology: dict[str, Any], passphrase: str = "") -> tuple[str, bytes]:
    """Create a gzipped (and optionally encrypted) .lannoc-backup snapshot of topology + settings + RMM state."""
    bundle: dict[str, Any] = {
        "format": "lannoc-snapshot-v1",
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
        "topology": topology,
        "files": {},
    }
    for fname in ("settings.json", "rmm_agents.json"):
        fp = data_dir / fname
        if fp.is_file():
            try:
                bundle["files"][fname] = json.loads(fp.read_text(encoding="utf-8"))
            except Exception:
                pass
    gz = gzip.compress(json.dumps(bundle, separators=(",", ":")).encode("utf-8"), compresslevel=6)
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    if passphrase:
        return f"lannoc-backup-{ts}.lannoc-backup.enc", encrypt_backup_bytes(gz, passphrase)
    return f"lannoc-backup-{ts}.lannoc-backup.gz", gz


def _s3_put_object(cfg: dict[str, Any], key: str, payload: bytes) -> None:
    endpoint = str(cfg.get("s3_endpoint") or "").rstrip("/")
    bucket = str(cfg.get("s3_bucket") or "").strip("/")
    region = str(cfg.get("s3_region") or "us-east-1").strip()
    access = str(cfg.get("s3_access_key") or "").strip()
    secret = str(cfg.get("s3_secret_key") or "").strip()
    if not endpoint or not bucket or not access or not secret:
        raise OffsiteConfigError("Enter the S3 endpoint, bucket, access key and secret key.", "offsiteErrS3")
    url = f"{endpoint}/{bucket}/{key.lstrip('/')}"
    parsed = urllib.parse.urlparse(url)
    now = datetime.datetime.now(datetime.timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")
    payload_hash = hashlib.sha256(payload).hexdigest()
    canonical_headers = f"host:{parsed.netloc}\nx-amz-content-sha256:{payload_hash}\nx-amz-date:{amz_date}\n"
    signed_headers = "host;x-amz-content-sha256;x-amz-date"
    canonical_req = f"PUT\n{parsed.path}\n\n{canonical_headers}\n{signed_headers}\n{payload_hash}"
    scope = f"{date_stamp}/{region}/s3/aws4_request"
    string_to_sign = f"AWS4-HMAC-SHA256\n{amz_date}\n{scope}\n{hashlib.sha256(canonical_req.encode('utf-8')).hexdigest()}"

    def _sign(k: bytes, msg: str) -> bytes:
        return hmac.new(k, msg.encode("utf-8"), hashlib.sha256).digest()

    k_signing = _sign(_sign(_sign(_sign(("AWS4" + secret).encode("utf-8"), date_stamp), region), "s3"), "aws4_request")
    sig = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    auth = f"AWS4-HMAC-SHA256 Credential={access}/{scope}, SignedHeaders={signed_headers}, Signature={sig}"
    req = urllib.request.Request(url, data=payload, method="PUT", headers={
        "Authorization": auth,
        "x-amz-date": amz_date,
        "x-amz-content-sha256": payload_hash,
        "Content-Type": "application/octet-stream",
    })
    with urllib.request.urlopen(req, timeout=45) as resp:
        if resp.status not in (200, 201, 204):
            raise RuntimeError(f"S3 PUT failed: HTTP {resp.status}")


def _save_sync_status(data_dir: Path, ok: bool, error: str = "", error_key: str = "", file: str = "") -> None:
    """Writes only how the sync went, into the settings as they are now: an upload can take a minute, and settings
    saved meanwhile must survive it."""
    with _OFFSITE_LOCK:
        cur = read_json(_cfg_path(data_dir), {})
        cur = cur if isinstance(cur, dict) else {}
        cur["last_sync_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        cur["last_sync_ok"] = ok
        cur["last_sync_error"] = error
        cur["last_sync_error_key"] = error_key
        if file:
            cur["last_file"] = file
        write_json(_cfg_path(data_dir), cur)


def sync_backup_offsite(data_dir: Path, topology: dict[str, Any], force: bool = False) -> dict[str, Any]:
    """Create encrypted archive and push to the configured offsite target with retention pruning."""
    cfg = load_offsite_config(data_dir, redact=False)
    if not cfg.get("enabled") and not force:
        return {"ok": True, "skipped": True}
    passphrase = str(cfg.get("passphrase") or "") if cfg.get("encrypt") else ""
    if cfg.get("encrypt") and not passphrase:  # never fall back to plain text: the archive holds the settings
        _save_sync_status(data_dir, False, _PASSPHRASE_REQUIRED["error"], _PASSPHRASE_REQUIRED["error_key"])
        return dict(_PASSPHRASE_REQUIRED)
    fname, blob = build_snapshot_archive(data_dir, topology, passphrase=passphrase)
    tt = str(cfg.get("target_type") or "local_folder")
    keep = max(1, int(cfg.get("keep_count") or 14))
    try:
        if tt == "local_folder":
            local_path = str(cfg.get("local_path") or "").strip()
            if not local_path:  # Path("") is the working directory, not "no path"
                raise OffsiteConfigError("Enter the folder to save the backups in.", "offsiteErrFolder")
            dest_dir = Path(local_path)
            dest_dir.mkdir(parents=True, exist_ok=True)
            out_path = dest_dir / fname
            out_path.write_bytes(blob)
            existing = sorted(dest_dir.glob("lannoc-backup-*.lannoc-backup.*"), key=lambda x: x.stat().st_mtime, reverse=True)
            for old in existing[keep:]:
                try:
                    old.unlink()
                except OSError:
                    pass
        elif tt == "webdav":
            base_url = str(cfg.get("webdav_url") or "").rstrip("/")
            if not base_url:
                raise OffsiteConfigError("Enter the WebDAV URL.", "offsiteErrWebdav")
            headers = {"Content-Type": "application/octet-stream"}
            user = str(cfg.get("webdav_user") or "")
            pw = str(cfg.get("webdav_password") or "")
            if user:
                tok = base64.b64encode(f"{user}:{pw}".encode("utf-8")).decode("ascii")
                headers["Authorization"] = f"Basic {tok}"
            req = urllib.request.Request(f"{base_url}/{fname}", data=blob, method="PUT", headers=headers)
            with urllib.request.urlopen(req, timeout=45) as resp:
                if resp.status not in (200, 201, 204):
                    raise RuntimeError(f"WebDAV PUT failed: HTTP {resp.status}")
        elif tt == "s3":
            prefix = str(cfg.get("s3_prefix") or "lannoc-backups/").strip("/")
            key = f"{prefix}/{fname}" if prefix else fname
            _s3_put_object(cfg, key, blob)
        else:
            raise ValueError(f"Unknown target_type '{tt}'")
        _save_sync_status(data_dir, True, file=fname)
        return {"ok": True, "file": fname, "bytes": len(blob), "encrypted": bool(passphrase), "target_type": tt}
    except Exception as exc:
        key = getattr(exc, "error_key", "")
        _save_sync_status(data_dir, False, str(exc)[:300], key)
        return {"ok": False, "error": str(exc)[:300], **({"error_key": key} if key else {})}
