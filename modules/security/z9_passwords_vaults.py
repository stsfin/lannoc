"""Password manager: the vault of a person. Its keys are made and encrypted in the browser, with the master password and with the Recovery Key."""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from z9_common import KeyedError, append_audit, now_iso
from z9_passwords_store import Person, change, drop_contents, load, log, sealed, user_key, whole

ROUNDS = range(600_000, 5_000_001)  # of PBKDF2, for a master password
PARTS = ("encPrivateKey", "encPersonalKey", "recoveryEncPrivateKey", "recoveryEncPersonalKey")


def _sealed_keys(payload: dict[str, Any]) -> dict[str, Any]:
    """The private key and the key of the personal folder, each encrypted twice. All four, or the Recovery Key would open an old state."""
    rounds = whole(payload.get("kdfIterations"), 0)
    try:
        keys = {name: sealed(payload.get(name), ("ct", "iv", "salt")) for name in PARTS}
    except KeyedError:
        rounds = 0
    if rounds not in ROUNDS:
        raise KeyedError("pwErrInvalidKey", "Invalid vault key bundle.")
    return {**keys, "kdfIterations": rounds}


def personal_folder(doc: dict[str, Any], key: str) -> dict[str, Any] | None:
    return next((f for f in doc["folders"] if f["kind"] == "personal" and user_key(f.get("owner")) == key), None)


def status(data_dir: Path, who: Person) -> dict[str, Any]:
    doc = load(data_dir)
    keys, personal = doc["keys"].get(who.key), personal_folder(doc, who.key)
    out = {"ok": True, "username": who.name, "initialized": bool(keys), "keepsTeam": who.keeps_team, "mayShare": who.keeps_team and not who.limited,
           "mayCreate": who.creates, "admin": who.admin}
    if keys:
        out.update({n: keys.get(n) for n in ("publicKeyJwk", "kdfIterations", *PARTS)}, personalFolderId=personal["id"] if personal else "")
    return out


def set_up(data_dir: Path, who: Person, payload: dict[str, Any]) -> dict[str, Any]:
    """The first time only: new keys over old ones would make everything that is there unreadable."""
    pub, keys, now = payload.get("publicKeyJwk"), _sealed_keys(payload), now_iso()
    if not isinstance(pub, dict) or pub.get("kty") != "RSA" or not pub.get("n") or not pub.get("e") or "d" in pub:
        raise KeyedError("pwErrInvalidKey", "Invalid vault key bundle.")

    def run(doc: dict[str, Any]) -> dict[str, Any]:
        if who.key in doc["keys"]:
            raise KeyedError("pwErrHaveVault", "You have a vault already. Load the page again.")
        doc["keys"][who.key] = {"username": who.name, "publicKeyJwk": {k: str(pub[k]) for k in ("kty", "n", "e")}, **keys, "createdAt": now, "updatedAt": now}
        folder = {"id": "pwf_p_" + secrets.token_hex(6), "name": "Personal", "kind": "personal", "owner": who.name, "customerId": "", "keyVersion": 1,
                  "grants": {"users": {}, "groups": {}}, "keys": {}, "createdAt": now, "updatedAt": now}
        doc["folders"].append(folder)
        log(doc, "vault_init", who.name)
        return {"personalFolderId": folder["id"]}

    done = change(data_dir, run)
    append_audit(data_dir, "passwords_vault_setup", actor=who.name)
    return done


def new_master(data_dir: Path, who: Person, payload: dict[str, Any]) -> None:
    """The same keys, encrypted with another master password and another Recovery Key."""
    keys = _sealed_keys(payload)

    def run(doc: dict[str, Any]) -> None:
        cur = doc["keys"].get(who.key)
        if not cur:
            raise KeyedError("pwErrNotSetup", "Your password vault has not been set up yet.")
        cur.update(keys, updatedAt=now_iso())
        log(doc, "vault_master", who.name)

    change(data_dir, run)
    append_audit(data_dir, "passwords_master_changed", actor=who.name)


def _drop_vault(doc: dict[str, Any], key: str) -> None:
    personal = personal_folder(doc, key)
    doc["keys"].pop(key, None)
    gone = {personal["id"]} if personal else set()
    for f in doc["folders"]:
        if f["keys"].pop(key, None) and not f["keys"]:  # nobody else can open it
            gone.add(f["id"])
    drop_contents(doc, gone)
    for tok in doc["tokens"]:
        if user_key(tok.get("createdBy")) == key:
            tok.update(revoked=True, wrappedFolderKeys={})


def start_over(data_dir: Path, who: Person) -> None:
    """Master password and Recovery Key are lost. The rights in team folders stay: somebody who manages them gives the new key."""
    def run(doc: dict[str, Any]) -> None:
        _drop_vault(doc, who.key)
        log(doc, "vault_reset", who.name)

    change(data_dir, run)
    append_audit(data_dir, "passwords_vault_reset", actor=who.name)


def only_manager_of(data_dir: Path, name: str) -> list[str]:
    """The names of shared folders with entries or certificates that nobody could manage without this account."""
    doc, key = load(data_dir), user_key(name)
    full = {x["folderId"] for s in ("items", "certs") for x in doc[s]}
    return [f["name"] for f in doc["folders"] if f["kind"] == "shared" and f["id"] in full and "share" in (f["grants"]["users"].get(key) or {}).get("rights", [])
            and not any("share" in u["rights"] and k != key and k in f["keys"] for k, u in f["grants"]["users"].items())
            and not any("share" in g["rights"] for g in f["grants"]["groups"].values())]


def forget_account(data_dir: Path, name: str) -> None:
    """The account is gone: a new one with the same name must get neither its vault nor its rights."""
    key = user_key(name)
    doc = load(data_dir)
    if key not in doc["keys"] and key not in doc["creators"] and not any(key in f["grants"]["users"] for f in doc["folders"]):
        return

    def run(now: dict[str, Any]) -> None:
        _drop_vault(now, key)
        now["creators"].pop(key, None)
        for f in now["folders"]:
            f["grants"]["users"].pop(key, None)
        for s in now["shares"]:
            if user_key(s.get("createdBy")) == key:
                s.update(revoked=True, ciphertext="", iv="")

    change(data_dir, run)