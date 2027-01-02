"""The encrypted offsite backup: the map, the settings and the endpoints in one file, in a folder, on WebDAV or in S3.

It runs by itself while *Enable Offsite Sync* is on: every 24 hours, or as often as *Local Auto* says. After a failure it
tries again each hour, and the first failure raises an alert. It deletes the oldest of its own earlier copies beyond the
number to keep, never a file it did not write. Putting a copy back is in z9_offsite_restore.py.
"""
from __future__ import annotations

import base64
import datetime
import gzip
import hashlib
import hmac
import io
import json
import sys
import re
import secrets
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path
from typing import Any, Callable

import z9_data_store
from business_mode import LOCAL_FILE, export_local_accounts
from z9_cloud_backup import drop_old
from z9_common import KeyedError, open_url, read_json, read_text_file, secret_for, service_refused, write_json, load_json

_OFFSITE_LOCK = threading.Lock()
_MAGIC = b"LNOCBK1\n"
_SECRET_FIELDS = ("passphrase", "webdav_password", "s3_secret_key")
_HIDDEN = ("uploaded", "last_ok_ts", "last_try_ts")
_TIMEOUT = 60
_RETRY_SEC = 3600  # after a failed run
_MAX_UNPACKED = 200 * 1024 * 1024


def _passphrase_required() -> KeyedError:
    return KeyedError("offsiteErrPassphraseRequired", "Encrypt is on, but no passphrase is set. Set a passphrase or turn Encrypt off.")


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
        "last_sync_error_params": {},
        "last_file": "",
    }


def load_offsite_config(data_dir: Path, redact: bool = True) -> dict[str, Any]:
    with _OFFSITE_LOCK:
        cfg = _default_cfg()
        p = _cfg_path(data_dir)
        cfg.update(read_json(p, {}, dict))
    if redact:
        out = dict(cfg)
        for sf in _SECRET_FIELDS:
            out[f"{sf}_set"] = bool(out.get(sf))
            out[sf] = "__KEEP__" if out.get(sf) else ""
        for k in _HIDDEN:
            out.pop(k, None)
        return out
    return cfg


def save_offsite_config(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(body, dict):
        return {"ok": False, "error": "Invalid config payload"}
    with _OFFSITE_LOCK:
        cur = _default_cfg()
        p = _cfg_path(data_dir)
        cur.update(load_json(p, {}, dict))
        tt = str(body.get("target_type", cur["target_type"]) or "local_folder").strip().lower()
        if tt not in ("local_folder", "webdav", "s3"):
            return {"ok": False, "error": f"Unsupported target_type '{tt}'"}
        # A saved password goes only to the server it was saved for.
        for sf, url in (("webdav_password", "webdav_url"), ("s3_secret_key", "s3_endpoint")):
            if cur[sf] and cur[url] and body.get(url) and body.get(sf, "__KEEP__") == "__KEEP__":
                secret_for("", cur[sf], body[url], cur[url])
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
            return _passphrase_required().refusal()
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
        raise ValueError("Not an encrypted Z9 backup")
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


_EXTRA_STATE_FILES = (
    "v57_enterprise.json",
    "ticket_signature.json",
    "z9_psa_ext.json",
    "rack_cabinets.json",
    "v45_cable_book.json",
    *z9_data_store.DOCUMENTS,
    "device-history.json",
    "history.json",
    "runbook_wiki.json",
    "profiles.json",
    "rmm_filevault_escrow.json",
    "laps_escrow_v30.json",
)
_SECRET_KEY_FILES = (".z9_secrets.key", ".psa_secrets.key", "laps_master.key")
_MAX_IMAGE_BUNDLE_BYTES = 16 * 1024 * 1024


def build_snapshot_archive(data_dir: Path, topology: dict[str, Any], passphrase: str = "") -> tuple[str, bytes]:
    """The file name and the packed (and, with a passphrase, encrypted) copy of the map, settings, endpoints, tickets, racks, history and images."""
    bundle: dict[str, Any] = {
        "format": "lannoc-snapshot-v1",
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
        "topology": topology,
        "files": {},
        "images": {},
        "ticket_pictures": {},
        "wiki_images": {},
    }
    for fname in ("settings.json", "rmm_agents.json"):
        fp = data_dir / fname
        if fp.is_file():
            try:
                bundle["files"][fname] = json.loads(read_text_file(fp, "utf-8-sig"))
            except (OSError, ValueError):  # a copy without it would push the good ones out
                raise KeyedError("offsiteErrFile", f"{fname} on the server cannot be read, so no backup was made.", {"file": fname}) from None
    bundle["files"].update(z9_data_store.export(data_dir))
    for fname in _EXTRA_STATE_FILES:
        fp = data_dir / fname
        if fp.is_file() and fname not in bundle["files"]:
            try:
                bundle["files"][fname] = json.loads(read_text_file(fp, "utf-8-sig"))
            except (OSError, ValueError):
                raise KeyedError("offsiteErrFile", f"{fname} on the server cannot be read, so no backup was made.", {"file": fname}) from None
    # Include at-rest encryption keys, and the accounts with their password hashes, only when the backup itself is passphrase-encrypted
    if passphrase:
        skeys: dict[str, str] = {}
        for kname in _SECRET_KEY_FILES:
            kp = data_dir / kname
            if kp.is_file():
                try:
                    skeys[kname] = kp.read_text(encoding="utf-8").strip()
                except (OSError, ValueError):
                    raise KeyedError("offsiteErrFile", f"{kname} on the server cannot be read, so no backup was made.", {"file": kname}) from None
        if skeys:
            bundle["secret_keys"] = skeys
        try:
            bundle["accounts"] = export_local_accounts(bundle["files"].get("settings.json") or {})
        except sqlite3.Error:
            raise KeyedError("offsiteErrFile", f"{LOCAL_FILE} on the server cannot be read, so no backup was made.", {"file": LOCAL_FILE}) from None
    img_bytes = 0
    for folder in ("images", "ticket_pictures", "wiki_images"):
        img_dir = data_dir / folder
        if not img_dir.is_dir():
            continue
        for ip in sorted(img_dir.iterdir()):
            if not ip.is_file() or ip.name.startswith("."):
                continue
            try:
                raw_img = ip.read_bytes()
            except OSError as exc:
                print(f"[offsite backup] image left out: {ip.name}: {exc}", file=sys.stderr, flush=True)
                continue
            if img_bytes + len(raw_img) > _MAX_IMAGE_BUNDLE_BYTES:
                print(f"[offsite backup] image left out, more than {_MAX_IMAGE_BUNDLE_BYTES // 1048576} MB in all: {ip.name}", file=sys.stderr, flush=True)
                continue
            bundle[folder][ip.name] = base64.b64encode(raw_img).decode("ascii")
            img_bytes += len(raw_img)
    gz = gzip.compress(json.dumps(bundle, separators=(",", ":")).encode("utf-8"), compresslevel=6)
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    if passphrase:
        return f"z9-backup-{ts}.z9-backup.enc", encrypt_backup_bytes(gz, passphrase)
    return f"z9-backup-{ts}.z9-backup.gz", gz


def open_snapshot_archive(blob: bytes, passphrase: str) -> dict[str, Any]:
    """The other way: what build_snapshot_archive put in, or a KeyedError."""
    if blob.startswith(_MAGIC):
        if not passphrase:
            raise KeyedError("offsiteErrPassMissing", "This backup is encrypted. Enter its passphrase.")
        try:
            blob = decrypt_backup_bytes(blob, passphrase)
        except ValueError:
            raise KeyedError("offsiteErrOpen", "The passphrase is wrong, or the file is damaged.") from None
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(blob)) as gz:
            raw = gz.read(_MAX_UNPACKED + 1)
        bundle = json.loads(raw) if len(raw) <= _MAX_UNPACKED else None
    except (OSError, EOFError, ValueError, zlib.error):
        bundle = None
    topo = bundle.get("topology") if isinstance(bundle, dict) else None
    if not isinstance(topo, dict) or not isinstance(topo.get("nodes"), list) or not isinstance(topo.get("links"), list):
        raise KeyedError("standbyErrHaFile", "This is no copy from a Z9 server.")
    if not isinstance(bundle.get("files"), dict):
        bundle["files"] = {}
    return bundle


def _web_address(raw: Any, key: str, text: str) -> str:
    url = str(raw or "").strip().rstrip("/")
    if not url:
        raise KeyedError(key, text)
    if not re.match(r"https?://[^/]", url, re.I):
        raise KeyedError("cbErrUrl", "Enter the server address first, starting with http:// or https://.")
    return url


def _refused(service: str, exc: urllib.error.HTTPError) -> KeyedError:
    """S3 and WebDAV explain themselves in XML: its message, or else the plain reason."""
    try:
        body = exc.read(4000).decode("utf-8", "replace")
    except OSError:
        body = ""
    said = re.search(r"<(?:\w+:)?message>([^<]+)</", body, re.I)
    return service_refused(service, exc.code, said[1] if said else exc.reason)


class _FolderPlace:
    def __init__(self, cfg: dict[str, Any]) -> None:
        path = str(cfg.get("local_path") or "").strip()
        if not path:  # Path("") is the working directory, not "no path"
            raise KeyedError("offsiteErrFolder", "Enter the folder to save the backups in.")
        self.dir = Path(path)
        self.place = f"folder|{path}"

    def put(self, name: str, blob: bytes) -> None:
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            (self.dir / name).write_bytes(blob)
        except OSError as exc:
            raise KeyedError("offsiteErrWrite", f"The folder {self.dir} cannot be written to: {exc.strerror or exc}",
                             {"folder": str(self.dir), "reason": str(exc.strerror or exc)}) from exc

    def delete(self, item: dict[str, str]) -> None:
        (self.dir / item["name"]).unlink()

    def earlier(self) -> list[dict[str, str]]:
        """Copies from before this server kept a list of its own, newest first."""
        try:
            found = sorted((p for n in ("z9", "lannoc") for p in self.dir.glob(f"{n}-backup-*.{n}-backup.*")), key=lambda p: p.name.split("-backup-")[1], reverse=True)
        except OSError:
            return []
        return [{"place": self.place, "name": p.name} for p in found]


class _DavPlace:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.url = _web_address(cfg.get("webdav_url"), "offsiteErrWebdav", "Enter the WebDAV URL.")
        self.place = f"webdav|{self.url}"
        self.headers: dict[str, str] = {}
        if cfg.get("webdav_user"):
            both = f"{cfg['webdav_user']}:{cfg.get('webdav_password') or ''}".encode("utf-8")
            self.headers["Authorization"] = "Basic " + base64.b64encode(both).decode("ascii")

    def _send(self, method: str, url: str, blob: bytes | None = None) -> None:
        head = {**self.headers, **({"Content-Type": "application/octet-stream"} if blob is not None else {})}
        with open_url(urllib.request.Request(url, data=blob, method=method, headers=head), _TIMEOUT) as resp:
            resp.read()

    def put(self, name: str, blob: bytes) -> None:
        try:
            try:
                self._send("PUT", f"{self.url}/{name}", blob)
            except urllib.error.HTTPError as exc:
                if exc.code not in (404, 409):  # the folder is not there yet
                    raise
                self._send("MKCOL", self.url + "/")
                self._send("PUT", f"{self.url}/{name}", blob)
        except urllib.error.HTTPError as exc:
            raise _refused("WebDAV", exc) from exc

    def delete(self, item: dict[str, str]) -> None:
        self._send("DELETE", f"{self.url}/{item['name']}")


class _S3Place:
    def __init__(self, cfg: dict[str, Any]) -> None:
        need = "Enter the S3 endpoint, bucket, access key and secret key."
        self.url = _web_address(cfg.get("s3_endpoint"), "offsiteErrS3", need)
        self.bucket = str(cfg.get("s3_bucket") or "").strip().strip("/")
        self.region = str(cfg.get("s3_region") or "us-east-1").strip()
        self.access, self.secret = (str(cfg.get(k) or "").strip() for k in ("s3_access_key", "s3_secret_key"))
        if not self.bucket or not self.access or not self.secret:
            raise KeyedError("offsiteErrS3", need)
        self.prefix = str(cfg.get("s3_prefix") or "").strip().strip("/")
        self.place = f"s3|{self.url}/{self.bucket}/{self.prefix}"

    def _send(self, method: str, name: str, blob: bytes) -> None:
        """One request, signed with AWS Signature Version 4. The signature is over the path as it is sent, so encoded."""
        key = "/".join(p for p in (self.bucket, self.prefix, name) if p)
        url = f"{self.url}/{urllib.parse.quote(key, safe='/-_.~')}"
        parsed = urllib.parse.urlsplit(url)
        now = datetime.datetime.now(datetime.timezone.utc)
        amz_date, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
        digest = hashlib.sha256(blob).hexdigest()
        signed = "host;x-amz-content-sha256;x-amz-date"
        canonical = (f"{method}\n{parsed.path}\n\nhost:{parsed.netloc}\nx-amz-content-sha256:{digest}\nx-amz-date:{amz_date}\n\n"
                     f"{signed}\n{digest}")
        scope = f"{day}/{self.region}/s3/aws4_request"
        to_sign = f"AWS4-HMAC-SHA256\n{amz_date}\n{scope}\n{hashlib.sha256(canonical.encode('utf-8')).hexdigest()}"
        k = ("AWS4" + self.secret).encode("utf-8")
        for part in (day, self.region, "s3", "aws4_request"):
            k = hmac.new(k, part.encode("utf-8"), hashlib.sha256).digest()
        sig = hmac.new(k, to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        head = {"Authorization": f"AWS4-HMAC-SHA256 Credential={self.access}/{scope}, SignedHeaders={signed}, Signature={sig}",
                "x-amz-date": amz_date, "x-amz-content-sha256": digest, "Content-Type": "application/octet-stream"}
        with open_url(urllib.request.Request(url, data=blob if method == "PUT" else None, method=method, headers=head), _TIMEOUT) as resp:
            resp.read()

    def put(self, name: str, blob: bytes) -> None:
        try:
            self._send("PUT", name, blob)
        except urllib.error.HTTPError as exc:
            raise _refused("S3", exc) from exc

    def delete(self, item: dict[str, str]) -> None:
        self._send("DELETE", item["name"], b"")


_PLACES: dict[str, Any] = {"local_folder": _FolderPlace, "webdav": _DavPlace, "s3": _S3Place}


def _save_sync_status(data_dir: Path, refusal: dict[str, Any] | None = None, file: str = "", uploaded: list[dict[str, str]] | None = None) -> None:
    """Writes only how the sync went, into the settings as they are now: an upload can take a minute, and settings
    saved meanwhile must survive it."""
    with _OFFSITE_LOCK:
        cur = read_json(_cfg_path(data_dir), {})
        cur = cur if isinstance(cur, dict) else {}
        no, now = refusal or {}, time.time()
        cur.update({"last_sync_at": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
                    "last_sync_ok": refusal is None, "last_sync_error": str(no.get("error") or "")[:300],
                    "last_sync_error_key": no.get("error_key", ""), "last_sync_error_params": no.get("error_params", {}), "last_try_ts": now})
        if refusal is None:
            cur.update({"last_ok_ts": now, "last_file": file, "uploaded": uploaded or []})
        write_json(_cfg_path(data_dir), cur)


def sync_backup_offsite(data_dir: Path, topology: dict[str, Any], force: bool = False) -> dict[str, Any]:
    """Makes one copy, sends it to the chosen place and deletes the oldest of its own beyond the number to keep."""
    cfg = load_offsite_config(data_dir, redact=False)
    if not cfg.get("enabled") and not force:
        return {"ok": True, "skipped": True}
    try:
        passphrase = str(cfg.get("passphrase") or "") if cfg.get("encrypt") else ""
        if cfg.get("encrypt") and not passphrase:  # never fall back to plain text: the archive holds the settings
            raise _passphrase_required()
        tt = str(cfg.get("target_type") or "local_folder")
        place = _PLACES[tt](cfg)
        fname, blob = build_snapshot_archive(data_dir, topology, passphrase=passphrase)
        mine = cfg.get("uploaded")
        if not isinstance(mine, list):
            mine = place.earlier() if tt == "local_folder" else []
        place.put(fname, blob)
        mine = drop_old(place, [{"place": place.place, "name": fname}, *mine], max(1, int(cfg.get("keep_count") or 14)))
        _save_sync_status(data_dir, file=fname, uploaded=mine)
        return {"ok": True, "file": fname, "bytes": len(blob), "encrypted": bool(passphrase), "target_type": tt}
    except Exception as exc:
        refusal = exc.refusal() if isinstance(exc, KeyedError) else {"ok": False, "error": str(exc)[:300]}
        _save_sync_status(data_dir, refusal)
        return refusal


def offsite_due(data_dir: Path, local_auto_hours: int, now: float | None = None) -> bool:
    """True when the copy is switched on and the last good one is older than the interval (after a failure: hourly)."""
    cfg = load_offsite_config(data_dir, redact=False)
    if not cfg.get("enabled"):
        return False
    now = time.time() if now is None else now
    hours = local_auto_hours if local_auto_hours in (24, 168) else 24
    # "0 <=": a time in the future (the clock was wrong) must not hold backups back
    if 0 <= now - float(cfg.get("last_ok_ts") or 0) < hours * 3600:
        return False
    return cfg.get("last_sync_ok") is not False or not 0 <= now - float(cfg.get("last_try_ts") or 0) < _RETRY_SEC


def run_scheduled_offsite(data_dir: Path, topology: dict[str, Any], notify: Callable[..., Any] | None, log: Callable[[str], None]) -> dict[str, Any]:
    failed_before = load_offsite_config(data_dir).get("last_sync_ok") is False
    res = sync_backup_offsite(data_dir, topology)
    log(f"Offsite backup uploaded {res.get('file')}" if res["ok"] else f"Offsite backup failed: {res['error']}")
    if not res["ok"] and not failed_before and notify:
        notify("backup_failed", "offsite-backup", "Offsite backup", f"The offsite backup failed: {res['error']}")
    return res
