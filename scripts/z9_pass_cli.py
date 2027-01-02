#!/usr/bin/env python3
"""Z9 Control Center — Zero-knowledge Password Manager CLI for scripts and automation.

Reads encrypted entries from a scoped vault script token (Z9_VAULT_TOKEN) and decrypts them
locally using the one-time AES-256-GCM decryption key (Z9_VAULT_KEY), which never touches the server.

Usage:
    export Z9_VAULT_TOKEN="z9p_..."
    export Z9_VAULT_KEY="z9pk_..."
    python3 scripts/z9_pass_cli.py --url https://z9.example.com --list
    python3 scripts/z9_pass_cli.py --url https://z9.example.com --title "Prod DB" --field password
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


def _unb64(s: str) -> bytes:
    return base64.b64decode(s)


def _unb64url(s: str) -> bytes:
    pad = "=" * ((4 - len(s) % 4) % 4)
    return base64.urlsafe_b64decode(s + pad)


def decrypt_aes_gcm(key: bytes, ct_b64: str, iv_b64: str, aad: bytes = b"") -> bytes:
    """Decrypt AES-256-GCM ciphertext produced by browser WebCrypto."""
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as exc:
        raise RuntimeError("Python package 'cryptography' is required to decrypt vault entries: pip install cryptography") from exc
    return AESGCM(key).decrypt(_unb64(iv_b64), _unb64(ct_b64), aad or None)


def fetch_and_decrypt(
    base_url: str,
    vault_token: str,
    vault_key: str,
    *,
    folder_id: str = "",
    decrypt_fn=decrypt_aes_gcm,
) -> list[dict[str, Any]]:
    """Fetch encrypted items for a scoped script token and decrypt them locally."""
    if not vault_token.startswith("z9p_"):
        raise ValueError("Z9_VAULT_TOKEN must start with z9p_")
    if not vault_key.startswith("z9pk_"):
        raise ValueError("Z9_VAULT_KEY must start with z9pk_")
    script_key = _unb64url(vault_key[5:])
    url = base_url.rstrip("/") + "/api/passwords/script/items"
    if folder_id:
        url += "?" + urllib.parse.urlencode({"folderId": folder_id})
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {vault_token}"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if not payload.get("ok"):
        raise RuntimeError(payload.get("error") or "Vault request failed")

    folder_keys: dict[str, bytes] = {}
    folder_names: dict[str, str] = {}
    for f in payload.get("folders") or []:
        fid = f["id"]
        folder_names[fid] = f.get("name", fid)
        wk = f.get("wrappedKey") or {}
        if wk.get("ct") and wk.get("iv"):
            folder_keys[fid] = decrypt_fn(script_key, wk["ct"], wk["iv"], b"")

    out: list[dict[str, Any]] = []
    for it in payload.get("items") or []:
        fid = it["folderId"]
        fkey = folder_keys.get(fid)
        if not fkey:
            continue
        plain = json.loads(decrypt_fn(fkey, it["ciphertext"], it["iv"], f"folder:{fid}".encode("utf-8")).decode("utf-8"))
        out.append({
            "id": it["id"],
            "folderId": fid,
            "folderName": folder_names.get(fid, fid),
            "kind": it.get("kind", "login"),
            "rotateAt": it.get("rotateAt", ""),
            **plain,
        })
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Read secrets from Z9 Control Center Password Manager")
    ap.add_argument("--url", required=True, help="Z9 server base URL (e.g. https://z9.example.com)")
    ap.add_argument("--folder", default="", help="Optional folder ID filter")
    ap.add_argument("--title", default="", help="Match entry by exact title (case-insensitive)")
    ap.add_argument("--field", default="", help="Print a single field (e.g. password, username, url, notes)")
    ap.add_argument("--list", action="store_true", help="List entry titles and usernames without printing passwords")
    args = ap.parse_args(argv)

    token = os.environ.get("Z9_VAULT_TOKEN", "").strip()
    vkey = os.environ.get("Z9_VAULT_KEY", "").strip()
    if not token or not vkey:
        print("Set Z9_VAULT_TOKEN and Z9_VAULT_KEY environment variables.", file=sys.stderr)
        return 2

    try:
        entries = fetch_and_decrypt(args.url, token, vkey, folder_id=args.folder)
    except (urllib.error.URLError, ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.title:
        want = args.title.strip().lower()
        entries = [e for e in entries if str(e.get("title") or "").strip().lower() == want]
        if not entries:
            print(f"No entry found with title '{args.title}'.", file=sys.stderr)
            return 1

    if args.list:
        for e in entries:
            print(f"{e['folderName']}\t{e.get('title', '')}\t{e.get('username', '')}")
        return 0
    if args.field:
        print(entries[0].get(args.field, ""))
        return 0
    print(json.dumps(entries, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
