"""Encrypted scheduled HA state sync and manual standby copies (/api/v63/ha/*).

Keeps two Z9 Control Center servers in step by pushing zlib-compressed, PBKDF2+HMAC-SHA256
authenticated encrypted snapshots over HTTPS on a schedule, while tracking last-sync age on
both primary and standby servers.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path
from typing import Any, Callable

import business_mode
import z9_data_store
from z9_airgap_bundle import _checksum
from z9_backup_routes import replace_map
from z9_common import append_audit, now_iso, read_json, write_json
from z9_msp_fleet_data import customer_scope
from z9_rmm_endpoint_tools import confirmed_actor
from z9_secret_box import decrypt_text, encrypt_text

# File -> (the field that has to be in it, its type). The tickets of the ticket desk are in v57_enterprise.json.
_FILES: dict[str, tuple[str, type]] = {
    "topology.json": ("nodes", list),
    "rmm_agents.json": ("agents", dict),
    "v57_enterprise.json": ("tickets", list),
    "golden_templates.json": ("templates", list),
}

_SYNC_LOCK = threading.Lock()
_LOAD_LOCK = threading.Lock()  # two copies that arrive together: the older one must not be loaded last
_RECOVERY = "bitlocker-recovery-v1"  # as z9_rmm_alerts.py stores them
_LAST_SCHED_TRY = 0.0


def _cfg_path(data_dir: Path) -> Path:
    return Path(data_dir) / "ha_sync_config.json"


def _state_path(data_dir: Path) -> Path:
    return Path(data_dir) / "ha_sync_state.json"


def _derive_keys(secret: str, salt: bytes) -> tuple[bytes, bytes]:
    dk = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, 100_000, dklen=64)
    return dk[:32], dk[32:]


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    ctr = 0
    while len(out) < length:
        out.extend(hashlib.sha256(enc_key + nonce + ctr.to_bytes(4, "big")).digest())
        ctr += 1
    return bytes(out[:length])


def encrypt_ha_envelope(snapshot: dict[str, Any], shared_secret: str) -> dict[str, Any]:
    """Compress and encrypt a snapshot dictionary using PBKDF2-SHA256 + Encrypt-then-HMAC-SHA256."""
    secret = str(shared_secret or "").strip()
    if len(secret) < 12:
        raise ValueError("Shared sync secret must be at least 12 characters")
    raw = zlib.compress(json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), level=6)
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(16)
    enc_key, mac_key = _derive_keys(secret, salt)
    ks = _keystream(enc_key, nonce, len(raw))
    ct = bytes(a ^ b for a, b in zip(raw, ks))
    mac = hmac.new(mac_key, b"z9-ha-v1|" + salt + nonce + ct, hashlib.sha256).digest()
    return {
        "v": 1,
        "enc": "zlib+hmac-sha256",
        "generated_at": str(snapshot.get("generated_at") or now_iso()),
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ct": base64.b64encode(ct).decode("ascii"),
        "mac": base64.b64encode(mac).decode("ascii"),
    }


def decrypt_ha_envelope(envelope: dict[str, Any], shared_secret: str) -> dict[str, Any]:
    """Verify HMAC-SHA256, decrypt, decompress, and parse an HA sync envelope."""
    secret = str(shared_secret or "").strip()
    if not secret or not isinstance(envelope, dict) or envelope.get("v") != 1:
        raise ValueError("Invalid encrypted HA sync envelope")
    try:
        salt = base64.b64decode(str(envelope.get("salt") or ""), validate=True)
        nonce = base64.b64decode(str(envelope.get("nonce") or ""), validate=True)
        ct = base64.b64decode(str(envelope.get("ct") or ""), validate=True)
        got_mac = base64.b64decode(str(envelope.get("mac") or ""), validate=True)
    except Exception as exc:
        raise ValueError("Malformed base64 in HA sync envelope") from exc
    enc_key, mac_key = _derive_keys(secret, salt)
    exp_mac = hmac.new(mac_key, b"z9-ha-v1|" + salt + nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(got_mac, exp_mac):
        raise PermissionError("HA sync authentication failed (wrong secret or tampered payload)")
    ks = _keystream(enc_key, nonce, len(ct))
    raw = bytes(a ^ b for a, b in zip(ct, ks))
    data = json.loads(zlib.decompress(raw).decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Decoded HA snapshot is not a JSON object")
    return data


def _load_raw_cfg(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_cfg_path(data_dir), {})
    return raw if isinstance(raw, dict) else {}


def _load_state(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_state_path(data_dir), {})
    return raw if isinstance(raw, dict) else {}


def _save_state(data_dir: Path, patch: dict[str, Any]) -> dict[str, Any]:
    with _SYNC_LOCK:
        st = _load_state(data_dir)
        st.update(patch)
        write_json(_state_path(data_dir), st)
        return st


def _age_seconds(ts_epoch: Any) -> int | None:
    try:
        v = float(ts_epoch)
        if v <= 0:
            return None
        return max(0, int(time.time() - v))
    except (TypeError, ValueError):
        return None


def _get_shared_secret(data_dir: Path) -> str:
    raw = _load_raw_cfg(data_dir)
    stored = str(raw.get("shared_secret") or "")
    if not stored:
        return ""
    return decrypt_text(Path(data_dir), stored)


def get_ha_sync_config(data_dir: Path) -> dict[str, Any]:
    raw = _load_raw_cfg(data_dir)
    st = _load_state(data_dir)
    last_epoch = max(float(st.get("last_pushed_epoch") or 0), float(st.get("last_received_epoch") or 0))
    return {
        "ok": True,
        "enabled": bool(raw.get("enabled", False)),
        "peer_url": str(raw.get("peer_url") or ""),
        "interval_min": max(1, min(1440, int(raw.get("interval_min") or 15))),
        "shared_secret_set": bool(raw.get("shared_secret")),
        "last_pushed_at": str(st.get("last_pushed_at") or ""),
        "last_received_at": str(st.get("last_received_at") or ""),
        "last_sync_age_sec": _age_seconds(last_epoch) if last_epoch > 0 else None,
        "last_error": str(st.get("last_error") or ""),
    }


def save_ha_sync_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    peer = str(payload.get("peer_url") or "").strip().rstrip("/")
    if peer:
        parsed = urllib.parse.urlsplit(peer)
        host = (parsed.hostname or "").lower()
        is_local = host in ("127.0.0.1", "localhost", "::1")
        if parsed.scheme != "https" and not (parsed.scheme == "http" and is_local):
            return {"ok": False, "error_key": "haErrUrl", "error": f"This is not a server address: {peer}", "error_params": {"url": peer or "https://"}}
    cur = _load_raw_cfg(data_dir)
    secret_in = str(payload.get("shared_secret") or "")
    if secret_in and secret_in != "__KEEP__":
        if len(secret_in.strip()) < 12:
            return {"ok": False, "error_key": "haSyncSecret", "error": "Shared secret, the same on both servers, at least 12 characters"}
        stored_secret = encrypt_text(Path(data_dir), secret_in.strip())
    else:
        stored_secret = str(cur.get("shared_secret") or "")
    cfg = {
        "enabled": bool(payload.get("enabled", cur.get("enabled", False))),
        "peer_url": peer if "peer_url" in payload else str(cur.get("peer_url") or ""),
        "interval_min": max(1, min(1440, int(payload.get("interval_min") or cur.get("interval_min") or 15))),
        "shared_secret": stored_secret,
        "updated_at": now_iso(),
    }
    write_json(_cfg_path(data_dir), cfg)
    return get_ha_sync_config(data_dir)


def get_ha_db_health(data_dir: Path) -> dict[str, Any]:
    """Return HA backend health plus last encrypted sync timestamps and age."""
    cfg = get_ha_sync_config(data_dir)
    return {
        "ok": True,
        "backend": "files",
        "realtime_sync_ready": bool(cfg["enabled"] and cfg["peer_url"] and cfg["shared_secret_set"]),
        "snapshot_sync_available": True,
        "last_pushed_at": cfg["last_pushed_at"],
        "last_received_at": cfg["last_received_at"],
        "last_sync_age_sec": cfg["last_sync_age_sec"],
        "last_error": cfg["last_error"],
    }


def _recovery_keys(state: dict[str, Any], change: Callable[[str], str]) -> dict[str, Any]:
    """The recovery keys are encrypted with a key that stays on this server: the copy holds them readable, like the signing
    keys of the endpoints, and the server that loads it encrypts them with its own."""
    agents = state.get("agents") if isinstance(state.get("agents"), dict) else {}
    return {**state, "agents": {
        aid: {**ag, "escrow_recovery_key": change(str(ag["escrow_recovery_key"]))} if isinstance(ag, dict) and ag.get("escrow_recovery_key") else ag
        for aid, ag in agents.items()}}


def export_ha_sync_snapshot(data_dir: Path, topology: dict[str, Any] | None = None, saved: dict[str, Any] | None = None) -> dict[str, Any]:
    """topology: the live map. In Business Mode a database holds it and the file can be older. saved: the settings.
    The accounts and the records of the database are beside the files: a standby with an older version refuses a file that it does not know."""
    found = {name: read_json(data_dir / name, None) for name in _FILES}
    found["topology.json"] = topology or found["topology.json"]
    files = {name: data for name, data in found.items() if isinstance(data, dict)}
    if "rmm_agents.json" in files:
        files["rmm_agents.json"] = _recovery_keys(files["rmm_agents.json"], lambda key: decrypt_text(data_dir, key, purpose=_RECOVERY) or key)
    accounts = business_mode.export_local_accounts(saved if saved is not None else read_json(data_dir / "settings.json", {}))
    more = {"accounts": accounts, "accounts_sha256": _checksum(accounts)} if accounts else {}
    records = z9_data_store.export(data_dir)
    more.update({"records": records, "records_sha256": _checksum(records)} if records else {})
    return {"ok": True, "generated_at": now_iso(), "sha256": _checksum(files), "file_count": len(files), "files": files, **more}


def check_ha_sync_snapshot(snapshot: Any) -> dict[str, Any] | None:
    """Why this copy cannot be loaded, or None."""
    files = snapshot.get("files") if isinstance(snapshot, dict) else None
    if not isinstance(files, dict) or not files or not snapshot.get("sha256"):
        return {"ok": False, "error_key": "standbyErrHaFile", "error": "This is no copy from a Z9 server."}
    if str(snapshot["sha256"]).strip().lower() != _checksum(files):
        return {"ok": False, "error_key": "standbyErrSum", "error": "The checksum does not match: the copy is damaged or was changed."}
    for name, data in files.items():
        field, kind = _FILES.get(name, ("", dict))
        if not field or not isinstance(data, dict) or not isinstance(data.get(field), kind):
            return {"ok": False, "error_key": "standbyErrHaFile", "error": "This is no copy from a Z9 server."}
    if "accounts" in snapshot and not check_accounts(snapshot["accounts"]):
        return {"ok": False, "error_key": "standbyErrHaFile", "error": "This is no copy from a Z9 server."}
    if "accounts" in snapshot and str(snapshot.get("accounts_sha256")) != _checksum(snapshot["accounts"]):
        return {"ok": False, "error_key": "standbyErrSum", "error": "The checksum does not match: the copy is damaged or was changed."}
    records = snapshot.get("records", {})
    if not isinstance(records, dict) or not all(isinstance(doc, dict) for doc in records.values()):
        return {"ok": False, "error_key": "standbyErrHaFile", "error": "This is no copy from a Z9 server."}
    if "records" in snapshot and str(snapshot.get("records_sha256")) != _checksum(records):
        return {"ok": False, "error_key": "standbyErrSum", "error": "The checksum does not match: the copy is damaged or was changed."}
    return None


def check_accounts(copy: Any) -> bool:
    """Whether these are accounts as export_local_accounts gives them."""
    return (isinstance(copy, dict) and isinstance(copy.get("twoFactor"), dict)
            and all(isinstance(g, dict) and isinstance(g.get("permissions"), list) and "name" in g and "description" in g for g in copy.get("groups") or [None])
            and all(isinstance(u, dict) and isinstance(u.get("groups"), list) and set(business_mode.COPIED) <= set(u) for u in copy.get("users") or [None]))


def load_accounts(req: Any, copy: dict[str, Any]) -> bool:
    if not business_mode.load_local_accounts(req.settings(), copy):
        return False

    def second_step(cur: dict[str, Any]) -> None:
        cur["businessMode"] = {**(cur.get("businessMode") or {}), "totpUsers": copy["twoFactor"]}
    req.update_settings(second_step)
    return True


def load_into(req: Any, snapshot: dict[str, Any]) -> list[str]:
    """Each file is replaced under the lock of the feature that writes it."""
    files = snapshot["files"]
    done = ["accounts"] if snapshot.get("accounts") and load_accounts(req, snapshot["accounts"]) else []
    import z9_golden_templates as golden
    import z9_enterprise_store as desk
    import z9_rmm_agent as rmm
    if "topology.json" in files:
        replace_map(req, files["topology.json"], "a standby copy")
    if "rmm_agents.json" in files:
        with rmm._STATE_LOCK:
            rmm._save_state(req.data_dir, _recovery_keys(files["rmm_agents.json"], lambda key: encrypt_text(req.data_dir, key, purpose=_RECOVERY)))
    if "v57_enterprise.json" in files:
        with desk._STATE_LOCK:
            desk._save_state(req.data_dir, files["v57_enterprise.json"])
    if "golden_templates.json" in files:
        with golden._LOCK:
            write_json(golden._golden_path(req.data_dir), files["golden_templates.json"])
    for name, doc in snapshot.get("records", {}).items():
        if name in z9_data_store.DOCUMENTS:  # a newer main server may have more
            z9_data_store.replace(req.data_dir, name, doc)
            done.append(name)
    return [name for name in _FILES if name in files] + done


def push_sync_to_standby(
    data_dir: Path,
    topology: dict[str, Any] | None = None,
    opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Export, encrypt, and POST the current snapshot to the configured standby server."""
    cfg = get_ha_sync_config(data_dir)
    peer = cfg["peer_url"]
    secret = _get_shared_secret(data_dir)
    if not peer or not secret:
        return {"ok": False, "error_key": "haSyncSecret", "error": "Save the address of the standby server and the shared secret first."}
    snap = export_ha_sync_snapshot(data_dir, topology)
    env = encrypt_ha_envelope(snap, secret)
    url = f"{peer}/api/v63/ha/push-receive"
    req_obj = urllib.request.Request(
        url,
        data=json.dumps(env).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "X-Z9-HA-Sync": "1"},
    )
    fn = opener or urllib.request.urlopen
    try:
        with fn(req_obj, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8") or "{}")
        if not body.get("ok"):
            err = str(body.get("error") or "Standby rejected snapshot")
            _save_state(data_dir, {"last_error": err})
            return {"ok": False, "error": err}
        ts = now_iso()
        _save_state(data_dir, {"last_pushed_at": ts, "last_pushed_epoch": time.time(), "last_error": ""})
        return {"ok": True, "pushed_at": ts, "peer_url": peer, "applied_files": body.get("applied_files") or []}
    except urllib.error.HTTPError as exc:  # what the other server says, not only "HTTP Error 403"
        try:
            said = json.loads(exc.read().decode("utf-8") or "{}")
        except ValueError:
            said = {}
        err = str(said.get("error") or exc)
        _save_state(data_dir, {"last_error": err})
        return {"ok": False, "error": err, **{k: said[k] for k in ("error_key",) if said.get(k)}}
    except Exception as exc:
        err = str(exc)
        _save_state(data_dir, {"last_error": err})
        return {"ok": False, "error": err}


def maybe_run_scheduled_ha_sync(data_dir: Path, load_topology: Callable[[], dict[str, Any]]) -> bool:
    """Called every minute from the background monitor; pushes when enabled and interval has elapsed."""
    global _LAST_SCHED_TRY
    cfg = get_ha_sync_config(data_dir)
    if not (cfg["enabled"] and cfg["peer_url"] and cfg["shared_secret_set"]):
        return False
    now = time.time()
    interval = cfg["interval_min"] * 60
    st = _load_state(data_dir)
    last_push = float(st.get("last_pushed_epoch") or 0)
    if (now - max(last_push, _LAST_SCHED_TRY)) < interval:
        return False
    _LAST_SCHED_TRY = now
    res = push_sync_to_standby(data_dir, load_topology())
    return bool(res.get("ok"))


def _administrator(req: Any, body: dict[str, Any]) -> str:
    """Who is acting, or "" after answering 403."""
    if customer_scope(req) is not None or not req.http._report_admin_ok():
        req.send(403, {"ok": False, "error_key": "standbyErrAdmin", "error": "The copy holds everything: only an administrator who sees every customer can take or load it."})
        return ""
    return confirmed_actor(req, body)


def _route_health(req: Any) -> None:
    req.send(200, get_ha_db_health(req.data_dir))


def _route_sync_config_get(req: Any) -> None:
    req.send(200, get_ha_sync_config(req.data_dir))


def _route_sync_config_post(req: Any) -> None:
    """Where the copies go. They hold the signing keys of every endpoint, so this is as sensitive as taking one."""
    body = req.body()
    if actor := _administrator(req, body):
        res = save_ha_sync_config(req.data_dir, body)
        if res.get("ok"):
            append_audit(req.data_dir, "ha_sync_config_saved", actor=actor, detail=res["peer_url"])
        req.send_result(res)


def _route_push_now(req: Any) -> None:
    if _administrator(req, req.body(allow_empty=True)):
        req.send_result(push_sync_to_standby(req.data_dir, req.topology()))


def _route_push_receive(req: Any) -> None:
    secret = _get_shared_secret(req.data_dir)
    if not secret:
        req.send(403, {"ok": False, "error": "Standby shared sync secret is not configured."})
        return
    try:
        snapshot = decrypt_ha_envelope(req.body(), secret)
    except PermissionError as exc:
        req.send(403, {"ok": False, "error": str(exc)})
        return
    except ValueError as exc:
        req.send(400, {"ok": False, "error": str(exc)})
        return
    refused = check_ha_sync_snapshot(snapshot)
    if refused:
        req.send(400, refused)
        return
    made = str(snapshot.get("generated_at") or "")
    with _LOAD_LOCK:
        # A copy that somebody recorded on the way and sends again would bring back removed endpoints and old keys.
        if made <= str(_load_state(req.data_dir).get("source_generated_at") or ""):
            req.send(409, {"ok": False, "error_key": "haErrOld", "error": "This server already has this copy or a newer one."})
            return
        applied = load_into(req, snapshot)
        ts = now_iso()
        _save_state(req.data_dir, {
            "last_received_at": ts,
            "last_received_epoch": time.time(),
            "source_generated_at": made,
            "last_error": "",
        })
    append_audit(req.data_dir, "ha_scheduled_sync_received", actor="ha-sync", detail=", ".join(applied))
    req.send(200, {"ok": True, "applied_files": applied, "applied_at": ts})


def _route_export(req: Any) -> None:
    actor = _administrator(req, {})
    if actor:
        append_audit(req.data_dir, "ha_snapshot_exported", actor=actor)
        req.send(200, export_ha_sync_snapshot(req.data_dir, req.topology(), req.settings()))


def _route_apply(req: Any) -> None:
    body = req.body()
    actor = _administrator(req, body)
    if not actor:
        return
    refused = check_ha_sync_snapshot(body)
    if refused:
        req.send(400, refused)
        return
    applied = load_into(req, body)
    ts = now_iso()
    _save_state(req.data_dir, {"last_received_at": ts, "last_received_epoch": time.time(), "last_error": ""})
    append_audit(req.data_dir, "ha_snapshot_loaded", actor=actor, detail=", ".join(applied))
    req.send(200, {"ok": True, "applied_files": applied, "applied_at": ts})


ROUTES = [
    ("GET",  "/api/v63/ha/db-health",     _route_health,           None),
    ("GET",  "/api/v63/ha/sync-config",   _route_sync_config_get,  None),
    ("POST", "/api/v63/ha/sync-config",   _route_sync_config_post, None),
    ("POST", "/api/v63/ha/push-now",      _route_push_now,         None),
    ("POST", "/api/v63/ha/push-receive",  _route_push_receive,     None),
    ("GET",  "/api/v63/ha/sync-snapshot", _route_export,           None),
    ("POST", "/api/v63/ha/sync-snapshot", _route_apply,            None),
]
