"""Local admin passwords (LAPS): sets a new one on an endpoint, keeps it encrypted, and shows it after a fresh confirmation."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError, read_json, write_json as _save_json


_LOCK = threading.RLock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _load_json(path: Path, default: Any) -> Any:
    return read_json(path, json.loads(json.dumps(default)))  # a copy: callers change it


_LAPS_ALPHABET_UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_LAPS_ALPHABET_LOWER = "abcdefghijkmnopqrstuvwxyz"
_LAPS_ALPHABET_DIGIT = "23456789"
_LAPS_ALPHABET_SYM = "!@#%^&*()-_=+"
_OLDER_MAX = 5
_RETRY_SEC = 24 * 3600  # after a rotation that did not work, before the next automatic one


def _laps_master_key(data_dir: Path) -> bytes:
    kp = Path(data_dir) / "laps_master.key"
    with _LOCK:
        if kp.exists():
            raw = kp.read_bytes().strip()
            if re.fullmatch(rb"[0-9a-fA-F]{64}", raw):
                return bytes.fromhex(raw.decode("ascii"))
            # Never a new key in its place: no saved password could be opened with it.
            raise KeyedError("fileErrDamaged", f"{kp.name} is damaged. Restore it from a backup.", {"file": kp.name})
        key = secrets.token_bytes(32)
        if any(isinstance(r, dict) for r in (_load_json(_laps_store_path(data_dir), {}).get("escrow") or {}).values()):
            raise KeyedError("fileErrDamaged", f"{kp.name} is missing. Restore it from a backup.", {"file": kp.name})
        kp.parent.mkdir(parents=True, exist_ok=True)
        tmp = kp.with_suffix(".tmp")
        tmp.unlink(missing_ok=True)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as fh:
            fh.write(key.hex())
        os.replace(tmp, kp)
        return key


def _laps_encrypt(key: bytes, plaintext: str) -> str:
    """Authenticated stream encryption (SHA-256 CTR + HMAC-SHA256) using Python stdlib."""
    nonce = secrets.token_bytes(16)
    pt = plaintext.encode("utf-8")
    ct = bytearray(len(pt))
    blk = 0
    pos = 0
    while pos < len(pt):
        ks = hashlib.sha256(key + nonce + blk.to_bytes(4, "big")).digest()
        for b in ks:
            if pos >= len(pt):
                break
            ct[pos] = pt[pos] ^ b
            pos += 1
        blk += 1
    mac = hmac.new(key, b"laps-v1:" + nonce + bytes(ct), hashlib.sha256).hexdigest()
    return f"v1:{nonce.hex()}:{bytes(ct).hex()}:{mac}"


def _escrow_damaged() -> KeyedError:
    name = _laps_store_path(Path()).name
    return KeyedError("fileErrDamaged", f"{name} is damaged. Restore it from a backup.", {"file": name})


def _laps_decrypt(key: bytes, token: str) -> str:
    parts = str(token or "").split(":")
    if len(parts) != 4 or parts[0] != "v1":
        raise _escrow_damaged()
    nonce = bytes.fromhex(parts[1])
    ct = bytes.fromhex(parts[2])
    expected = hmac.new(key, b"laps-v1:" + nonce + ct, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, parts[3]):
        raise _escrow_damaged()
    pt = bytearray(len(ct))
    blk = 0
    pos = 0
    while pos < len(ct):
        ks = hashlib.sha256(key + nonce + blk.to_bytes(4, "big")).digest()
        for b in ks:
            if pos >= len(ct):
                break
            pt[pos] = ct[pos] ^ b
            pos += 1
        blk += 1
    return pt.decode("utf-8")


def _generate_laps_password(length: int = 20) -> str:
    length = max(14, min(32, int(length or 20)))
    all_chars = _LAPS_ALPHABET_UPPER + _LAPS_ALPHABET_LOWER + _LAPS_ALPHABET_DIGIT + _LAPS_ALPHABET_SYM
    chars = [
        secrets.choice(_LAPS_ALPHABET_UPPER),
        secrets.choice(_LAPS_ALPHABET_LOWER),
        secrets.choice(_LAPS_ALPHABET_DIGIT),
        secrets.choice(_LAPS_ALPHABET_SYM),
    ] + [secrets.choice(all_chars) for _ in range(length - 4)]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _laps_store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "laps_escrow_v30.json"


def _default_laps_store() -> dict[str, Any]:
    return {
        "policy": {
            "enabled": True,
            "rotation_days": 14,
            "password_length": 20,
            "win_account": "Administrator",
            "linux_account": "root",
            "auto_rotate": True,
        },
        "escrow": {},
    }


def _laps_command_status(data_dir: Path, cmd_id: str) -> str:
    """Status of the rotation command ("queued", "dispatched", "completed", "failed"; "never_sent" when the endpoint
    stayed off for too long; "" once it left the history)."""
    try:
        from lannoc_rmm_agent import get_command_statuses
        cmd = get_command_statuses(data_dir, [cmd_id]).get(cmd_id) or {}
        return "never_sent" if cmd.get("never_sent") else str(cmd.get("status") or "")
    except Exception:
        return ""


def _keep_older(rec: dict[str, Any], entry: dict[str, Any]) -> None:
    """Keeps a password the endpoint may still use: Reveal shows it below the current one."""
    if entry.get("ciphertext"):
        kept = {k: entry[k] for k in ("ciphertext", "account", "rotated_at", "expires_at", "expires_epoch", "rotated_by", "cmd_id") if entry.get(k)}
        rec["older"] = [kept, *(rec.get("older") or [])][:_OLDER_MAX]


def _confirmed(rec: dict[str, Any], entry: dict[str, Any]) -> None:
    """This password is the one in use now. Of another account, the last one stays: nothing has changed it there."""
    if rec.get("account") != entry.get("account"):
        _keep_older(rec, {k: v for k, v in rec.items() if k != "cmd_id"})
    rec["older"] = [o for o in rec.get("older") or [] if o.get("account") != entry.get("account")]
    if not rec["older"]:
        rec.pop("older")
    for k in ("ciphertext", "account", "rotated_at", "expires_at", "expires_epoch", "rotated_by"):
        rec[k] = entry.get(k)
    rec["rotation_count"] = int(rec.get("rotation_count") or 0) + 1
    rec.pop("last_error", None)
    rec.pop("retry_epoch", None)


def _laps_settle(data_dir: Path, st: dict[str, Any]) -> bool:
    """Promote a pending rotation once the endpoint ran it without error; drop it if the command failed.

    The new password only replaces the escrowed one after the endpoint confirmed the change, so a rotation
    that never ran (agent offline, wrong account name) cannot leave the escrow holding a password the
    machine does not use. When the endpoint got the command but never answered, it may have run: that password is
    kept beside the escrowed one. Returns True when the store changed. Caller holds _LOCK.
    """
    changed = False
    for rec in (st.get("escrow") or {}).values():
        if not isinstance(rec, dict):
            continue
        for old in [o for o in rec.get("older") or [] if o.get("cmd_id")]:  # an answer that came late
            status = _laps_command_status(data_dir, str(old["cmd_id"]))
            if status in ("completed", "failed"):
                rec["older"] = [o for o in rec.get("older") or [] if o is not old]
                if status == "completed" and str(old.get("rotated_at") or "") > str(rec.get("rotated_at") or ""):
                    _confirmed(rec, old)
                if not rec.get("older"):
                    rec.pop("older", None)
                changed = True
        pend = rec.get("pending")
        if not isinstance(pend, dict):
            continue
        status = _laps_command_status(data_dir, str(pend.get("cmd_id") or ""))
        gone = status == "" and time.time() - float(pend.get("queued_epoch") or 0) > 24 * 3600
        if status == "completed":
            rec.pop("pending")
            _confirmed(rec, pend)
            changed = True
        elif status in ("failed", "never_sent", "cancelled", "timed_out") or gone:
            rec["last_error"] = "rotation_failed" if status == "failed" else "rotation_not_confirmed"
            rec["retry_epoch"] = time.time() + _RETRY_SEC
            rec.pop("pending")
            if status == "timed_out" or gone:
                _keep_older(rec, pend)
            changed = True
    return changed


def _account_name(raw: Any, windows: bool) -> str:
    """The account name without anything a script could trip over. Windows names its administrator in its own language
    ("Järjestelmänvalvoja") and allows spaces, so letters of every language stay."""
    return re.sub(r"[^\w .-]" if windows else r"[^A-Za-z0-9._-]", "", str(raw or "")).strip()[:48]


def get_laps_state(data_dir: Path) -> dict[str, Any]:
    """Return LAPS policy + redacted per-endpoint escrow metadata (NEVER returns passwords or ciphertext)."""
    with _LOCK:
        st = _load_json(_laps_store_path(data_dir), _default_laps_store())
        if _laps_settle(data_dir, st):
            _save_json(_laps_store_path(data_dir), st)
        pol = dict(_default_laps_store()["policy"])
        if isinstance(st.get("policy"), dict):
            pol.update(st["policy"])
        now = time.time()
        items: list[dict[str, Any]] = []
        for aid, rec in (st.get("escrow") or {}).items():
            if not isinstance(rec, dict):
                continue
            exp = float(rec.get("expires_epoch") or 0)
            items.append({
                "agent_id": aid,
                "hostname": rec.get("hostname") or aid,
                "os": rec.get("os") or "",
                "account": rec.get("account") or "",
                "rotated_at": rec.get("rotated_at") or "",
                "expires_at": rec.get("expires_at") or "",
                "expired": bool(exp and now >= exp),
                "days_left": max(0, int((exp - now) / 86400)) if exp else 0,
                "rotated_by": rec.get("rotated_by") or "",
                "rotation_count": int(rec.get("rotation_count") or 0),
                "has_escrow": bool(rec.get("ciphertext") or rec.get("older") or isinstance(rec.get("pending"), dict)),
                "pending": isinstance(rec.get("pending"), dict),
                "last_error": rec.get("last_error") or "",
            })
        items.sort(key=lambda x: x["hostname"].lower())
        return {"ok": True, "policy": pol, "endpoints": items}


def save_laps_policy(data_dir: Path, patch: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    with _LOCK:
        p = _laps_store_path(data_dir)
        st = _load_json(p, _default_laps_store())
        pol = dict(_default_laps_store()["policy"])
        if isinstance(st.get("policy"), dict):
            pol.update(st["policy"])
        if "enabled" in patch:
            pol["enabled"] = bool(patch["enabled"])
        if "auto_rotate" in patch:
            pol["auto_rotate"] = bool(patch["auto_rotate"])
        if "rotation_days" in patch:
            pol["rotation_days"] = max(7, min(90, int(patch["rotation_days"] or 14)))
        if "password_length" in patch:
            pol["password_length"] = max(14, min(32, int(patch["password_length"] or 20)))
        if "win_account" in patch and str(patch["win_account"]).strip():
            pol["win_account"] = _account_name(patch["win_account"], True) or "Administrator"
        if "linux_account" in patch and str(patch["linux_account"]).strip():
            pol["linux_account"] = _account_name(patch["linux_account"], False) or "root"
        st["policy"] = pol
        _save_json(p, st)
    try:
        import lannoc_compliance_log as _csc
        _csc.append_compliance_audit(data_dir, actor, "laps.policy_save", f"rotation_days={pol['rotation_days']}")
    except Exception:
        pass
    return {"ok": True, "policy": pol}


def rotate_laps_password(
    data_dir: Path,
    agent_id: str,
    actor: str = "admin",
    account_override: str = "",
    agents: list[dict[str, Any]] | None = None,
    dispatch_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate ephemeral local admin password, dispatch signed rotation command, and escrow encrypted."""
    aid = str(agent_id or "").strip()
    if not aid:
        return {"ok": False, "error": "agent_id is required"}
    if agents is None:
        from lannoc_rmm_agent import list_rmm_agents
        agents = list_rmm_agents(data_dir).get("agents") or []
    ag = next((a for a in (agents or []) if str(a.get("agent_id") or "") == aid), None)
    if not ag:
        return {"ok": False, "error": "Agent not found"}

    st_meta = get_laps_state(data_dir)
    pol = st_meta["policy"]
    os_low = str(ag.get("os") or "windows").lower()
    is_win = os_low.startswith("win")
    is_mac = "mac" in os_low or "darwin" in os_low
    default_acct = pol["win_account"] if is_win else pol["linux_account"]
    acct = _account_name(account_override or default_acct, is_win) or default_acct
    pw = _generate_laps_password(int(pol.get("password_length") or 20))

    if is_win:
        shell = "powershell"
        script = (
            f"$pw = ConvertTo-SecureString '{pw}' -AsPlainText -Force; "
            f"Set-LocalUser -Name '{acct}' -Password $pw -ErrorAction Stop; "
            f"Write-Output 'LAPS_ROTATED_OK'"
        )
    elif is_mac:
        shell = "bash"
        script = f"dscl . -passwd '/Users/{acct}' '{pw}' && echo 'LAPS_ROTATED_OK'"
    else:
        shell = "bash"
        script = f"printf '%s:%s\\n' '{acct}' '{pw}' | chpasswd && echo 'LAPS_ROTATED_OK'"

    if dispatch_fn is None:
        from lannoc_rmm_agent import dispatch_signed_command
        dispatch_fn = dispatch_signed_command
    now = time.time()
    rot_days = max(7, min(90, int(pol.get("rotation_days") or 14)))
    exp_epoch = now + rot_days * 86400
    exp_iso = datetime.fromtimestamp(exp_epoch, timezone.utc).isoformat().replace("+00:00", "Z")
    # Saved before it is sent: a password that is on the endpoint and nowhere else locks everybody out.
    with _LOCK:
        ct = _laps_encrypt(_laps_master_key(data_dir), pw)
        p = _laps_store_path(data_dir)
        st = _load_json(p, _default_laps_store())
        before = (st.setdefault("escrow", {})).get(aid)
        if isinstance(before, dict) and isinstance(before.get("pending"), dict):
            return {"ok": False, "error_key": "v86LapsPending", "error": "Waiting for the endpoint to confirm the new password"}
        rec = st["escrow"].setdefault(aid, {"agent_id": aid, "rotation_count": 0})
        rec["hostname"] = str(ag.get("hostname") or aid)
        rec["os"] = os_low
        # Held apart until the endpoint confirms the change (see _laps_settle); the escrowed password stays valid.
        rec["pending"] = {
            "cmd_id": "",
            "queued_epoch": now,
            "account": acct,
            "ciphertext": ct,
            "rotated_at": _now_iso(),
            "expires_at": exp_iso,
            "expires_epoch": exp_epoch,
            "rotated_by": actor,
        }
        _save_json(p, st)
        cmd_res: dict[str, Any] = {}
        try:
            cmd_res = dispatch_fn(
                data_dir,
                aid,
                script,
                shell=shell,
                script_name=f"[LAPS] Rotate Local Admin ({acct})",
                timeout_sec=60,
                actor=actor,
                secret_values=[pw],
            )
        finally:
            if cmd_res.get("ok"):
                rec["pending"]["cmd_id"] = str((cmd_res.get("command") or {}).get("cmd_id") or "")
            elif rec.get("ciphertext") or rec.get("older"):
                rec.pop("pending")
            else:
                st["escrow"].pop(aid)
            _save_json(p, st)
        if not cmd_res.get("ok"):
            return cmd_res

    try:
        import lannoc_compliance_log as _csc
        _csc.append_compliance_audit(data_dir, actor, "laps.rotate", f"{ag.get('hostname') or aid} ({acct})")
    except Exception:
        pass
    return {
        "ok": True,
        "agent_id": aid,
        "hostname": str(ag.get("hostname") or aid),
        "account": acct,
        "expires_at": exp_iso,
        "pending": True,
        "command": cmd_res.get("command"),
    }


def reveal_laps_password(data_dir: Path, agent_id: str, actor: str = "admin", reason: str = "") -> dict[str, Any]:
    """Decrypt and return escrowed LAPS password (caller MUST enforce Step-Up Auth first)."""
    aid = str(agent_id or "").strip()
    if not aid:
        return {"ok": False, "error": "agent_id is required"}
    with _LOCK:
        st = _load_json(_laps_store_path(data_dir), _default_laps_store())
        if _laps_settle(data_dir, st):
            _save_json(_laps_store_path(data_dir), st)
        rec = (st.get("escrow") or {}).get(aid)
    pend = rec.get("pending") if isinstance(rec, dict) else None
    if not isinstance(rec, dict) or not (rec.get("ciphertext") or rec.get("older") or isinstance(pend, dict)):
        return {"ok": False, "error": "No LAPS password escrowed for this endpoint yet"}
    key = _laps_master_key(data_dir)
    pw = _laps_decrypt(key, str(rec["ciphertext"])) if rec.get("ciphertext") else ""
    pending_pw = _laps_decrypt(key, str(pend["ciphertext"])) if isinstance(pend, dict) else ""
    if not pw:
        # First rotation not confirmed yet: the endpoint uses either this password or its old one.
        pw, pending_pw = pending_pw, ""
    older = [{"account": o.get("account") or "", "password": _laps_decrypt(key, str(o.get("ciphertext"))), "rotated_at": o.get("rotated_at") or ""}
             for o in rec.get("older") or []]
    try:
        import lannoc_compliance_log as _csc
        _csc.append_compliance_audit(
            data_dir,
            actor,
            "laps.reveal",
            f"{rec.get('hostname') or aid} ({rec.get('account')})",
            details={"reason": str(reason or "")[:160]},
        )
    except Exception:
        pass
    return {
        "ok": True,
        "agent_id": aid,
        "hostname": rec.get("hostname") or aid,
        "password": pw,
        # Set while a newer rotation waits for the endpoint to confirm it: until then either password may be in use.
        "pending_password": pending_pw,
        "unconfirmed": isinstance(pend, dict),
        # Of rotations without an answer, and the last ones of accounts that were used before.
        "older": older,
        "account": rec.get("account") or (pend or {}).get("account") or "",
        "rotated_at": rec.get("rotated_at") or "",
        "expires_at": rec.get("expires_at") or "",
    }


def rotate_due_laps_passwords(
    data_dir: Path,
    agents: list[dict[str, Any]] | None = None,
    dispatch_fn: Callable[..., dict[str, Any]] | None = None,
    now_epoch: float | None = None,
) -> dict[str, Any]:
    """Automatically rotate expired LAPS passwords for online agents when auto_rotate is enabled."""
    now = float(now_epoch if now_epoch is not None else time.time())
    with _LOCK:
        st = _load_json(_laps_store_path(data_dir), _default_laps_store())
        if _laps_settle(data_dir, st):
            _save_json(_laps_store_path(data_dir), st)
    pol = st.get("policy") or {}
    if not pol.get("enabled", True) or not pol.get("auto_rotate", True):
        return {"ok": True, "rotated": 0}
    if agents is None:
        try:
            from lannoc_rmm_agent import list_rmm_agents
            agents = list_rmm_agents(data_dir).get("agents") or []
        except Exception:
            agents = []
    online_ids = {str(a.get("agent_id")) for a in (agents or []) if a.get("online") and not a.get("revoked")}
    rotated = 0
    for aid, rec in list((st.get("escrow") or {}).items()):
        if aid not in online_ids or isinstance(rec.get("pending"), dict):
            continue  # offline, or a rotation is still waiting for the endpoint
        if now >= max(float(rec.get("expires_epoch") or 0), float(rec.get("retry_epoch") or 0)):
            r = rotate_laps_password(data_dir, aid, actor="z9-laps-auto", agents=agents, dispatch_fn=dispatch_fn)
            if r.get("ok"):
                rotated += 1
    return {"ok": True, "rotated": rotated}


def restore_laps_escrow(data_dir: Path, saved: Any, key_hex: str) -> int:
    """Takes passwords out of a backup: closed again with this server's key, and never over a newer one. key_hex is the key
    of the server that made it ("" when the backup has none: then only what this server's own key opens). Returns how many
    endpoints it had something for."""
    rows = saved.get("escrow") if isinstance(saved, dict) else None
    taken = 0
    with _LOCK:
        p = _laps_store_path(data_dir)
        st = _load_json(p, {**_default_laps_store(), "policy": saved.get("policy")} if rows and isinstance(saved.get("policy"), dict) else _default_laps_store())
        own = _laps_master_key(data_dir)
        old_key = bytes.fromhex(key_hex) if re.fullmatch(r"[0-9a-fA-F]{64}", key_hex.strip()) else own

        def again(entry: dict[str, Any]) -> dict[str, Any] | None:
            try:
                return {**{k: v for k, v in entry.items() if k != "cmd_id"}, "ciphertext": _laps_encrypt(own, _laps_decrypt(old_key, str(entry.get("ciphertext"))))}
            except ValueError:
                return None

        for aid, theirs in (rows or {}).items():
            if not isinstance(theirs, dict):
                continue
            pend = theirs.get("pending") if isinstance(theirs.get("pending"), dict) else None
            old = [e for e in map(again, [e for e in (pend, *(theirs.get("older") or [])) if isinstance(e, dict)]) if e]
            main = again({k: v for k, v in theirs.items() if k not in ("pending", "older")})
            if not main and not old:
                continue
            taken += 1
            here = st.setdefault("escrow", {}).get(aid)
            if not isinstance(here, dict):
                here = st["escrow"][aid] = main or {k: theirs.get(k) for k in ("agent_id", "hostname", "os", "rotation_count")}
                main = None
            mine = {_laps_decrypt(own, str(e["ciphertext"])) for e in (here, here.get("pending") or {}, *(here.get("older") or [])) if e.get("ciphertext")}
            for entry in [*reversed(old), *([main] if main else [])]:
                if _laps_decrypt(own, entry["ciphertext"]) not in mine:
                    _keep_older(here, entry)
        _save_json(p, st)
    return taken


def route_laps_state(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import visible
    res = get_laps_state(req.data_dir)
    req.send(200, {**res, "endpoints": visible(req, res["endpoints"])})


def route_laps_policy(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import allowed
    from lannoc_rmm_scope_gate import own_customers_only
    if not allowed(req, "rmm_agent_admin") or not own_customers_only(req, ""):
        return
    req.send(200, save_laps_policy(req.data_dir, req.body(), actor=req.actor()))


def route_laps_rotate(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import allowed
    body = req.body()
    if not allowed(req, "rmm_agent_admin", [body.get("agent_id")]):
        return
    ok, stp = req.require_step_up(body, "Fresh Step-Up verification is required to rotate LAPS credentials.", "stepUpRequired")
    if not ok:
        return
    req.send_result(rotate_laps_password(
        req.data_dir,
        str(body.get("agent_id") or ""),
        actor=req.actor(stp),
        account_override=str(body.get("account") or ""),
    ))


def route_laps_reveal(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import allowed
    body = req.body()
    if not allowed(req, "rmm_agent_admin", [body.get("agent_id")]):
        return
    ok, stp = req.require_step_up(body, "Fresh Step-Up verification is required to reveal escrowed LAPS passwords.", "stepUpRequired")
    if not ok:
        return
    req.send_result(reveal_laps_password(
        req.data_dir,
        str(body.get("agent_id") or ""),
        actor=req.actor(stp),
        reason=str(body.get("reason") or ""),
    ), fail_status=404)


ROUTES = [
    ("GET", "/api/v86/laps/state", route_laps_state, "rmm"),
    ("POST", "/api/v86/laps/policy", route_laps_policy, "rmm"),
    ("POST", "/api/v86/laps/rotate", route_laps_rotate, "rmm"),
    ("POST", "/api/v86/laps/reveal", route_laps_reveal, "rmm"),
]
