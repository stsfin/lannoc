"""FileVault recovery keys and the security posture of macOS endpoints."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from lannoc_common import KeyedError
from lannoc_secret_box import decrypt_text, encrypt_text
from lannoc_rmm_endpoint_tools import (
    _LOCK, _agent_os_kind, _audit, _load_agents, _now_iso, _read_json, _write_json,
    allowed, confirmed_actor, endpoint, visible,
)

_FLAGS = ("filevault_enabled", "sip_enabled", "gatekeeper_enabled", "firewall_enabled", "mdm_enrolled")
_FV_PURPOSE = "filevault-recovery-v1"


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
    agents = _load_agents(data_dir).get("agents") or {}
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


ROUTES = [
    ("GET", "/api/v59/macos/posture",          _route_posture, "rmm"),
    ("POST", "/api/v59/macos/filevault/escrow", _route_escrow, "rmm"),
    ("POST", "/api/v59/macos/filevault/reveal", _route_reveal, "rmm"),
]
