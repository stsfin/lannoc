"""FileVault recovery keys and the security posture of macOS endpoints.

macOS never shows the key of a disk that is already encrypted. So Z9 gets a key in two ways: somebody types it in, or Z9
turns FileVault on. Then macOS asks the user for the password at the next sign-in and writes the new key to a file that only
root can read; the agent sends it here, and removes the file once Z9 says that the key is saved.
"""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from z9_common import KeyedError
from z9_secret_box import decrypt_text, encrypt_text
from z9_rmm_endpoint_tools import (
    _LOCK, _agent_os_kind, _agents_lock, _audit, _load_agents, _now_iso, _queue_agent_cmd, _read_json, _save_agents, _write_json,
    allowed, confirmed_actor, endpoint, visible,
)

_FLAGS = ("filevault_enabled", "sip_enabled", "gatekeeper_enabled", "firewall_enabled", "mdm_enrolled")
_FV_PURPOSE = "filevault-recovery-v1"
_KEY_RE = r"[A-Z0-9]{4}(-[A-Z0-9]{4}){5}"
_KEY_FILE = "/Library/Application Support/LAN-NOC/filevault.plist"
PICKUP_TRIES, PICKUP_EVERY_SEC = 5, 900

# 9999: macOS asks at every sign-in until the user agrees, and never keeps anybody out.
_ENABLE_SH = f"""fdesetup status | grep -q 'FileVault is Off' || {{ echo 'FileVault is not off on this Mac.' >&2; exit 1; }}
mkdir -p '{_KEY_FILE.rsplit("/", 1)[0]}'
fdesetup enable -defer '{_KEY_FILE}' -forceatlogin 9999 -dontaskatlogout </dev/null || exit $?
echo 'macOS asks for the password at the next sign-in.'"""
# Only while it is off: "disable" also turns FileVault off.
_CANCEL_SH = f"""fdesetup status | grep -q 'FileVault is Off' || {{ echo 'FileVault is not off on this Mac.' >&2; exit 1; }}
fdesetup disable </dev/null || exit $?
rm -f '{_KEY_FILE}'
echo 'FileVault stays off.'"""


def _pickup_script() -> str:
    from z9_rmm_script_sdk import _MAC_CFG_SH
    return _MAC_CFG_SH + f"""F='{_KEY_FILE}'
[ -f "$F" ] || {{ echo 'There is no new recovery key on this Mac.' >&2; exit 1; }}
KEY="$(plutil -convert xml1 -o - "$F" 2>/dev/null | grep -Eo '>{_KEY_RE}<' | head -n 1 | tr -d '<>')"
[ -n "$KEY" ] || {{ echo 'The file has no recovery key yet.' >&2; exit 1; }}
SAID="$(printf '{{"action":"report_inventory","encryption":{{"status":"encrypted","method":"FileVault","recovery_key":"%s"}}}}' "$KEY" \
  | curl -fsS -m 30 $CURLPIN -X POST -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" --data-binary @- "$SERVER/api/v56/rmm-agent/script-callback")"
printf '%s' "$SAID" | grep -Eq '"key_saved": *true' || {{ echo 'Z9 did not save the key. It stays on this Mac.' >&2; exit 1; }}
rm -f "$F"
echo 'The recovery key is saved in Z9.'"""


def queue_key_pickup(st: dict[str, Any], ag: dict[str, Any], agent_id: str, now: float) -> None:
    """At a check-in, with the agents' lock held: FileVault is on now, so fetch the key that macOS wrote."""
    if (ag.get("telemetry") or {}).get("bitlocker_active") is not True or now - float(ag.get("fv_key_try_ts") or 0) < PICKUP_EVERY_SEC:
        return
    ag["fv_key_try_ts"] = now
    ag["fv_key_tries_left"] = int(ag["fv_key_tries_left"]) - 1
    cid = f"cmd_{secrets.token_hex(6)}"
    st.setdefault("commands", {})[cid] = {
        "cmd_id": cid, "agent_id": agent_id, "hostname": ag.get("hostname") or agent_id, "script_name": "FileVault: collect the recovery key",
        "shell": "bash", "script": _pickup_script(), "timeout_sec": 60, "status": "queued", "created_at": _now_iso(), "actor": "schedule"}


def plan_filevault(data_dir: Path, agent_id: str, on: bool, actor: str = "admin") -> dict[str, Any]:
    """Have macOS turn FileVault on at the next sign-in, or take that back."""
    ag = endpoint(data_dir, agent_id)
    if _agent_os_kind(ag) != "macos" or (ag.get("telemetry") or {}).get("bitlocker_active") is True:
        raise KeyedError("fvErrMac", "This works only on Macs where FileVault is off.")
    res = _queue_agent_cmd(data_dir, agent_id, "FileVault: turn on at the next sign-in" if on else "FileVault: leave off", "bash",
                           _ENABLE_SH if on else _CANCEL_SH, actor=actor, timeout_sec=60)
    if not res.get("ok"):
        return res
    with _agents_lock():
        st = _load_agents(data_dir)
        if ag := st["agents"].get(agent_id):
            ag["fv_plan"] = {"cmd_id": res["command_id"], "on": on}
            # A cancel can fail, so the key is looked for as long as FileVault might still come on.
            ag.update(fv_key_tries_left=PICKUP_TRIES, fv_key_try_ts=0)
            _save_agents(data_dir, st)
    _audit(data_dir, "rmm_filevault_enable" if on else "rmm_filevault_enable_cancel", actor=actor, agent_id=agent_id)
    return {"ok": True, "command_id": res["command_id"]}


def _plan_state(ag: dict[str, Any], commands: dict[str, Any]) -> dict[str, str]:
    """How far a planned FileVault is: sent, waiting (for the sign-in), collecting (the key), missed or failed; {} without a plan."""
    plan = ag.get("fv_plan")
    if not isinstance(plan, dict):
        return {}
    if (ag.get("telemetry") or {}).get("bitlocker_active") is True:
        return {"state": "collecting" if ag.get("fv_key_tries_left") else "missed"} if plan.get("on") else {}
    cmd = commands.get(plan.get("cmd_id")) or {"status": "completed"}
    if cmd.get("status") in ("failed", "timed_out", "cancelled"):
        return {"state": "failed", "error": str(cmd.get("stderr") or cmd.get("stdout") or "").strip()[-300:]}
    if cmd.get("status") != "completed":
        return {"state": "sent"}
    return {"state": "waiting"} if plan.get("on") else {}


def take_mac_report(data_dir: Path, agent_id: str, body: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Before an inventory report of a Mac is saved: keep its posture and its new recovery key here. Returns the report
    without the key, and whether a key was saved."""
    enc, posture = body.get("encryption"), body.get("posture")
    ag = (_load_agents(data_dir).get("agents") or {}).get(agent_id) or {}
    if ag.get("revoked") or _agent_os_kind(ag) != "macos":
        return body, False
    key = str(enc.get("recovery_key") or "").strip() if isinstance(enc, dict) else ""
    posture = posture if isinstance(posture, dict) else {}
    if key or posture:
        store_filevault_escrow(data_dir, agent_id, recovery_key=key, mdm_vendor=str(posture.get("mdm_vendor") or ""),
                               **{k: posture.get(k) for k in _FLAGS if k != "filevault_enabled"})
    if not key:
        return body, False
    with _agents_lock():
        st = _load_agents(data_dir)
        for k in ("fv_plan", "fv_key_tries_left", "fv_key_try_ts"):
            st["agents"][agent_id].pop(k, None)
        _save_agents(data_dir, st)
    return {**body, "encryption": {k: v for k, v in enc.items() if k != "recovery_key"}}, True


def _fv_path(data_dir: Path) -> Path:
    return data_dir / "rmm_filevault_escrow.json"


def store_filevault_escrow(
    data_dir: Path,
    agent_id: str,
    recovery_key: str = "",
    mdm_vendor: str = "",
    actor: str = "agent",
    **flags: bool | None,
) -> dict[str, Any]:
    """flags: what is known of _FLAGS. What is left out keeps what was known before, or stays unknown (None)."""
    aid = str(agent_id or "").strip()
    endpoint(data_dir, aid)
    rk = str(recovery_key or "").strip()[:200]
    with _LOCK:
        db = _read_json(_fv_path(data_dir), {})
        if not isinstance(db, dict):
            db = {}
        prev = db.get(aid) if isinstance(db.get(aid), dict) else {}
        stored_key = encrypt_text(data_dir, rk, purpose=_FV_PURPOSE) if rk else (prev.get("recovery_key") or "")
        hint = ("****-" + rk[-4:] if len(rk) >= 16 else "****") if rk else str(prev.get("key_hint") or "")
        rec = {
            "agent_id": aid,
            "recovery_key": stored_key,
            "key_hint": hint,
            **{k: flags[k] if isinstance(flags.get(k), bool) else prev.get(k) for k in _FLAGS},
            "mdm_vendor": str(mdm_vendor or prev.get("mdm_vendor") or "").strip()[:120],
            "updated_at": _now_iso(),
        }
        if rec["mdm_enrolled"] is False:
            rec["mdm_vendor"] = ""
        if not rk and {**prev, "updated_at": ""} == {**rec, "updated_at": ""}:  # the daily scan found nothing new
            return {"ok": True, "posture": _shown(prev)}
        db[aid] = rec
        _write_json(_fv_path(data_dir), db)
    _audit(data_dir, "rmm_filevault_escrow", actor=actor, agent_id=aid, detail=" ".join(f"{k}={rec[k]}" for k in _FLAGS if rec[k] is not None))
    return {"ok": True, "posture": _shown(rec)}


def _shown(rec: dict[str, Any]) -> dict[str, Any]:
    """The record without the key: only its last characters, to tell two keys apart."""
    key = str(rec.get("recovery_key") or "")
    hint = str(rec.get("key_hint") or "")
    if not hint and key:
        hint = "****" if key.startswith("enc:v1:") else ("****-" + key[-4:] if len(key) >= 16 else "****")
    return {**{k: v for k, v in rec.items() if k != "recovery_key"}, "has_escrow_key": bool(key), "key_hint": hint}


def reveal_filevault_key(data_dir: Path, agent_id: str, actor: str = "admin", reason: str = "") -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    db = _read_json(_fv_path(data_dir), {})
    rec = db.get(aid) if isinstance(db, dict) else None
    if not isinstance(rec, dict) or not rec.get("recovery_key"):
        raise KeyedError("epErrNoFvKey", "No recovery key is stored for this endpoint.")
    plain = decrypt_text(data_dir, rec["recovery_key"], purpose=_FV_PURPOSE)
    if not plain:
        raise KeyedError("epErrNoFvKey", "No recovery key is stored for this endpoint.")
    _audit(data_dir, "rmm_filevault_reveal", actor=actor, agent_id=aid, detail=f"reason={reason or 'manual_reveal'}")
    return {"ok": True, "agent_id": aid, "recovery_key": plain, "updated_at": rec.get("updated_at")}


def get_macos_posture_summary(data_dir: Path) -> dict[str, Any]:
    """Every Mac: what was stored for it, and FileVault as its agent reported it at the last check-in."""
    db = _read_json(_fv_path(data_dir), {})
    recs = {aid: rec for aid, rec in db.items() if isinstance(rec, dict)} if isinstance(db, dict) else {}
    state = _load_agents(data_dir)
    agents = state.get("agents") or {}
    items = [{**_shown({"agent_id": aid, **dict.fromkeys(_FLAGS), **rec}), "hostname": str((agents.get(aid) or {}).get("hostname") or aid)} for aid, rec in recs.items()]
    by_id = {i["agent_id"]: i for i in items}
    for aid, ag in agents.items():
        if ag.get("revoked") or _agent_os_kind(ag) != "macos":
            continue
        row = by_id.get(aid)
        if row is None:
            row = {**_shown({"agent_id": aid, **dict.fromkeys(_FLAGS)}), "hostname": str(ag.get("hostname") or aid)}
            items.append(row)
        now = (ag.get("telemetry") or {}).get("bitlocker_active")
        if isinstance(now, bool):
            row["filevault_enabled"] = now
        row["plan"] = _plan_state(ag, state.get("commands") or {})
    return {"ok": True, "items": items, "count": len(items)}


# --- routes --------------------------------------------------------------------------------------------------------

def _route_posture(req: Any) -> None:
    if allowed(req, "rmm_view", [req.query("agent_id")]):
        res = get_macos_posture_summary(req.data_dir)
        items = visible(req, res["items"])
        req.send(200, {**res, "items": items, "count": len(items)})


def _route_escrow(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_agent_admin", [aid]):
        flags = {k: body.get(k) for k in _FLAGS}
        req.send_result(store_filevault_escrow(req.data_dir, aid, recovery_key=str(body.get("recovery_key") or ""),
                                               mdm_vendor=str(body.get("mdm_vendor") or ""), actor=req.actor(), **flags))


def _route_reveal(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_agent_admin", [aid]) and (who := confirmed_actor(req, body)):
        req.send_result(reveal_filevault_key(req.data_dir, aid, actor=who, reason=str(body.get("reason") or "")))


def _route_enable(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_agent_admin", [aid]) and (who := confirmed_actor(req, body)):
        req.send_result(plan_filevault(req.data_dir, aid, body.get("on") is not False, actor=who))


ROUTES = [
    ("GET", "/api/v59/macos/posture",          _route_posture, "rmm"),
    ("POST", "/api/v59/macos/filevault/escrow", _route_escrow, "rmm"),
    ("POST", "/api/v59/macos/filevault/enable", _route_enable, "rmm"),
    ("POST", "/api/v59/macos/filevault/reveal", _route_reveal, "rmm"),
]
