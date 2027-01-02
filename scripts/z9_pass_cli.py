#!/usr/bin/env python3
"""Reads entries of the Z9 Control Center password manager in a script.

A script token (password manager, Script tokens) opens the folders chosen for it, and nothing can be changed with it. The entries are
decrypted here with Z9_VAULT_KEY, which the server does not have. Needs the Python package "cryptography".

    export Z9_VAULT_TOKEN="z9p_..."
    export Z9_VAULT_KEY="z9pk_..."
    python3 z9_pass_cli.py --url https://z9.example.com --list
    python3 z9_pass_cli.py --url https://z9.example.com --title "Prod DB" --field password

Exit codes: 0 found, 1 not found or refused, 2 called in a wrong way.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable


def decrypt_aes_gcm(key: bytes, ct_b64: str, iv_b64: str, aad: bytes = b"") -> bytes:
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError:
        raise RuntimeError("the Python package 'cryptography' is missing: pip install cryptography") from None
    try:
        return AESGCM(key).decrypt(base64.b64decode(iv_b64), base64.b64decode(ct_b64), aad or None)
    except InvalidTag:
        raise ValueError("Z9_VAULT_KEY does not belong to this token") from None


def fetch_and_decrypt(base_url: str, token: str, vault_key: str, *, folder_id: str = "", ca_file: str = "", decrypt_fn: Callable[..., bytes] = decrypt_aes_gcm) -> list[dict[str, Any]]:
    """The entries that the token opens, decrypted."""
    if not token.startswith("z9p_") or not vault_key.startswith("z9pk_"):
        raise ValueError("Z9_VAULT_TOKEN starts with z9p_ and Z9_VAULT_KEY with z9pk_")
    key = base64.urlsafe_b64decode(vault_key[5:] + "=" * (-len(vault_key[5:]) % 4))
    url = base_url.rstrip("/") + "/api/passwords/script/items" + ("?" + urllib.parse.urlencode({"folderId": folder_id}) if folder_id else "")
    context = ssl.create_default_context(cafile=ca_file) if ca_file else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"}), timeout=20, context=context) as resp:
            got = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            reason = json.loads(exc.read().decode("utf-8")).get("error")
        except (ValueError, AttributeError):
            reason = ""
        raise RuntimeError(reason or f"HTTP {exc.code}") from None

    folders = {f["id"]: (f["name"], decrypt_fn(key, f["wrappedKey"]["ct"], f["wrappedKey"]["iv"])) for f in got["folders"]}
    out = []
    for it in got["items"]:
        name, folder_key = folders[it["folderId"]]
        plain = json.loads(decrypt_fn(folder_key, it["ciphertext"], it["iv"], f"folder:{it['folderId']}".encode()).decode("utf-8"))
        out.append({**plain, "id": it["id"], "folderId": it["folderId"], "folderName": name, "kind": it["kind"], "rotateAt": it["rotateAt"]})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Read entries of the Z9 Control Center password manager")
    ap.add_argument("--url", required=True, help="address of Z9, such as https://z9.example.com")
    ap.add_argument("--folder", default="", help="only this folder: its name or ID")
    ap.add_argument("--title", default="", help="only the entry with this title; capital letters do not matter")
    ap.add_argument("--field", default="", help="print one field of one entry, such as password, username, url or notes")
    ap.add_argument("--list", action="store_true", help="print folders, titles and user names, without passwords")
    ap.add_argument("--ca", default="", help="certificate file of your own certificate authority")
    args = ap.parse_args(argv)

    def fail(text: str, code: int = 1) -> int:
        print(text, file=sys.stderr)
        return code

    token, key = (os.environ.get(n, "").strip() for n in ("Z9_VAULT_TOKEN", "Z9_VAULT_KEY"))
    if not token or not key:
        return fail("Set the environment variables Z9_VAULT_TOKEN and Z9_VAULT_KEY.", 2)
    if args.field and not args.title:
        return fail("--field needs --title: which entry?", 2)
    try:
        entries = fetch_and_decrypt(args.url, token, key, ca_file=args.ca)
    except (OSError, ValueError, RuntimeError) as exc:
        return fail(f"Error: {getattr(exc, 'reason', None) or exc}")

    wanted = [e for e in entries if (not args.folder or args.folder in (e["folderId"], e["folderName"]))
              and (not args.title or str(e.get("title") or "").strip().casefold() == args.title.strip().casefold())]
    if not wanted and (args.title or args.folder):
        return fail("No such entry.")
    if args.list:
        for e in wanted:
            print(f"{e['folderName']}\t{e.get('title', '')}\t{e.get('username', '')}")
    elif args.field:
        if len(wanted) > 1:
            return fail(f"{len(wanted)} entries have this title, in: {', '.join(sorted({e['folderName'] for e in wanted}))}. Choose one with --folder.")
        if not wanted[0].get(args.field):
            return fail(f"The entry has no field \"{args.field}\".")
        print(wanted[0][args.field])
    else:
        print(json.dumps(wanted, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
