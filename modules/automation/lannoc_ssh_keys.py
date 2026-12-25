"""The SSH key vault: private keys in files of their own that never leave the server (/api/v41/ssh-keys)."""
from __future__ import annotations

import os
import re
import secrets
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, list_full, read_json, write_json


def _ssh_vault_dir(data_dir: Path) -> Path:
    d = Path(data_dir) / "ssh_keys"
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


def _vault_index_path(data_dir: Path) -> Path:
    return _ssh_vault_dir(data_dir) / "index.json"


_VAULT_LOCK = threading.Lock()
MAX_SSH_KEYS = 50


def _read_vault_index(data_dir: Path) -> list[dict[str, Any]]:
    raw = read_json(_vault_index_path(data_dir), [])
    return [it for it in raw if isinstance(it, dict)] if isinstance(raw, list) else []


def _add_to_vault(data_dir: Path, meta: dict[str, Any]) -> None:
    with _VAULT_LOCK:
        write_json(_vault_index_path(data_dir), [meta, *_read_vault_index(data_dir)])


def _safe_key_chmod(path: Path) -> None:
    """Only this account may read the key: ssh ignores one that others can open. Windows files get the rights of their folder."""
    try:
        os.chmod(path, 0o600)
        if os.name == "nt":
            who = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
            sid = re.search(r"S-1-[0-9-]+", who.stdout)
            if sid:
                subprocess.run(["icacls", str(path), "/inheritance:r", "/grant:r", f"*{sid[0]}:F", "*S-1-5-18:F"],
                               capture_output=True, timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass


def _keygen() -> str:
    exe = shutil.which("ssh-keygen")
    if not exe:
        raise RuntimeError("ssh-keygen is not installed on this host")
    return exe


def _fingerprint_for(path: Path) -> str:
    """The key's fingerprint, or "" when ssh-keygen cannot read the file as a key."""
    try:
        cp = subprocess.run([_keygen(), "-lf", str(path)], capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL)
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return ""
    parts = cp.stdout.split()
    return parts[1] if cp.returncode == 0 and len(parts) >= 2 else ""


def _public_half(path: Path) -> str:
    """The public key of a private key file. KeyedError when ssh could not use it either: nobody is there to type a passphrase."""
    cp = subprocess.run([_keygen(), "-y", "-P", "", "-f", str(path)], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
    if cp.returncode == 0 and cp.stdout.strip():
        return cp.stdout.strip()
    if "passphrase" in cp.stderr.lower():
        raise KeyedError("errSshKeyPass", "This key has a passphrase, so flows and the console can't use it. Import a key without one.")
    raise KeyedError("errSshKeyBad", "This isn't a private key that ssh can read.")


def list_ssh_keys(data_dir: Path) -> list[dict[str, Any]]:
    """Return SSH key metadata only — NEVER returns private key material.
    Also auto-discovers manually placed or Docker read-only mounted *.key / id_* files in /data/ssh_keys/.
    """
    d = _ssh_vault_dir(data_dir)
    out: list[dict[str, Any]] = []
    seen_files: set[str] = set()
    for it in _read_vault_index(data_dir):
        kid = str(it.get("id") or "")
        fp = d / f"{kid}.key"
        if not kid or not fp.is_file():
            continue
        seen_files.add(fp.name)
        out.append({
            "id": kid,
            "name": str(it.get("name") or kid),
            "keyType": str(it.get("keyType") or "ed25519"),
            "fingerprint": str(it.get("fingerprint") or ""),
            "publicKey": str(it.get("publicKey") or ""),
            "createdAt": str(it.get("createdAt") or ""),
            "manual": False,
        })
    # Auto-discover manually mounted/placed keys (e.g. Docker :ro bind mounts)
    for fp in sorted(d.iterdir()):
        if not fp.is_file() or fp.name in seen_files or fp.name == "index.json" or fp.name.endswith(".pub"):
            continue
        if not (fp.name.endswith((".key", ".pem")) or fp.name.startswith("id_")):
            continue
        kid = fp.stem if fp.name.endswith((".key", ".pem")) else fp.name
        pub_fp = Path(str(fp) + ".pub")
        pub_txt = pub_fp.read_text(encoding="utf-8", errors="replace").strip() if pub_fp.is_file() else ""
        fp_str = _fingerprint_for(fp)
        out.append({
            "id": f"file:{fp.name}",
            "name": f"{kid} (mounted)",
            "keyType": "manual",
            "fingerprint": fp_str,
            "publicKey": pub_txt,
            "createdAt": time.strftime("%Y-%m-%d", time.gmtime(fp.stat().st_mtime)),
            "manual": True,
        })
    return out


def generate_ssh_key(data_dir: Path, name: str) -> dict[str, Any]:
    label = str(name or "").strip()[:60]
    if not label:
        raise ValueError("Key name is required")
    keygen = _keygen()
    if len(_read_vault_index(data_dir)) >= MAX_SSH_KEYS:
        raise list_full(MAX_SSH_KEYS)
    d = _ssh_vault_dir(data_dir)
    kid = "k_" + secrets.token_hex(6)
    priv_path = d / f"{kid}.key"
    pub_path = d / f"{kid}.key.pub"
    comment = re.sub(r"[^a-zA-Z0-9._@-]", "-", f"lannoc-{label}")
    cp = subprocess.run(
        [keygen, "-t", "ed25519", "-N", "", "-C", comment, "-f", str(priv_path)],
        capture_output=True, text=True, timeout=15,
    )
    if cp.returncode != 0 or not priv_path.is_file():
        raise RuntimeError(cp.stderr.strip() or "ssh-keygen failed")
    _safe_key_chmod(priv_path)
    pub_txt = pub_path.read_text(encoding="utf-8", errors="replace").strip() if pub_path.is_file() else ""
    fp = _fingerprint_for(priv_path)
    meta = {
        "id": kid,
        "name": label,
        "keyType": "ed25519",
        "fingerprint": fp,
        "publicKey": pub_txt,
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    _add_to_vault(data_dir, meta)
    return meta


def import_ssh_key(data_dir: Path, name: str, private_key: str, public_key: str = "") -> dict[str, Any]:
    del public_key  # worked out from the private key, so the two always belong together
    label = str(name or "").strip()[:60]
    pem = str(private_key or "").strip()
    if not label:
        raise ValueError("Key name is required")
    if "PRIVATE KEY" not in pem or "-----BEGIN " not in pem:
        raise ValueError("Valid PEM / OpenSSH private key is required")
    if len(_read_vault_index(data_dir)) >= MAX_SSH_KEYS:
        raise list_full(MAX_SSH_KEYS)
    d = _ssh_vault_dir(data_dir)
    kid = "k_" + secrets.token_hex(6)
    priv_path = d / f"{kid}.key"
    with os.fdopen(os.open(priv_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(pem.replace("\r\n", "\n") + "\n")
    _safe_key_chmod(priv_path)
    try:
        pub_txt = _public_half(priv_path)
    except Exception:
        priv_path.unlink()
        raise
    (d / f"{kid}.key.pub").write_text(pub_txt + "\n", encoding="utf-8", newline="\n")
    ktype = pub_txt.split()[0].removeprefix("ssh-").removeprefix("ecdsa-sha2-")
    fp = _fingerprint_for(priv_path)
    meta = {
        "id": kid,
        "name": label,
        "keyType": ktype,
        "fingerprint": fp,
        "publicKey": pub_txt,
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    _add_to_vault(data_dir, meta)
    return meta


def delete_ssh_key(data_dir: Path, key_id: str) -> list[dict[str, Any]]:
    if str(key_id or "").startswith("file:"):
        raise KeyedError("errSshKeyMounted", "This key was put on the server as a file. Remove the file there.")
    kid = re.sub(r"[^a-zA-Z0-9_-]", "", str(key_id or ""))
    d = _ssh_vault_dir(data_dir)
    with _VAULT_LOCK:
        items = _read_vault_index(data_dir)
        if kid not in [str(it.get("id")) for it in items]:
            raise ValueError("SSH key not found")
        for suffix in (".key", ".key.pub"):
            (d / f"{kid}{suffix}").unlink(missing_ok=True)
        write_json(_vault_index_path(data_dir), [it for it in items if str(it.get("id")) != kid])
    return list_ssh_keys(data_dir)


def resolve_ssh_key_path(data_dir: Path, key_id: str) -> Path | None:
    raw = str(key_id or "").strip()
    if not raw:
        return None
    if raw.startswith("file:"):
        fname = Path(raw[5:]).name
        p = _ssh_vault_dir(data_dir) / fname
        return p if p.is_file() else None
    kid = re.sub(r"[^a-zA-Z0-9_-]", "", raw)
    if not kid:
        return None
    p = _ssh_vault_dir(data_dir) / f"{kid}.key"
    return p if p.is_file() else None


def _route_ssh_keys_get(req: Any) -> None:
    req.send(200, {"ok": True, "keys": list_ssh_keys(req.data_dir)})


def _route_ssh_keys_generate(req: Any) -> None:
    body = req.body(allow_empty=False)
    meta = generate_ssh_key(req.data_dir, str(body.get("name") or ""))
    req.send(200, {"ok": True, "key": meta, "keys": list_ssh_keys(req.data_dir)})


def _route_ssh_keys_import(req: Any) -> None:
    body = req.body(allow_empty=False)
    meta = import_ssh_key(req.data_dir, str(body.get("name") or ""), str(body.get("privateKey") or ""), str(body.get("publicKey") or ""))
    req.send(200, {"ok": True, "key": meta, "keys": list_ssh_keys(req.data_dir)})


def _route_ssh_keys_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "keys": delete_ssh_key(req.data_dir, str(body.get("id") or ""))})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v41/ssh-keys",           _route_ssh_keys_get,          None),
    ("POST", "/api/v41/ssh-keys/generate",  _route_ssh_keys_generate,     None),
    ("POST", "/api/v41/ssh-keys/import",    _route_ssh_keys_import,       None),
    ("POST", "/api/v41/ssh-keys/delete",    _route_ssh_keys_delete,       None),
]
