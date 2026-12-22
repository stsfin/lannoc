"""FileVault recovery keys and the security posture of macOS endpoints."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from lannoc_rmm_endpoint_tools import (
    _LOCK, _audit, _now_iso, _read_json, _write_json,
    allowed, confirmed_actor, visible,
)


def _fv_path(data_dir: Path) -> Path:
    return data_dir / "rmm_filevault_escrow.json"


def store_filevault_escrow(
    data_dir: Path,
    agent_id: str,
    recovery_key: str = "",
    filevault_enabled: bool = True,
    sip_enabled: bool = True,
    gatekeeper_enabled: bool = True,
    firewall_enabled: bool = True,
    mdm_enrolled: bool = False,
    mdm_vendor: str = "",
    actor: str = "agent",
) -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    if not aid:
        return {"ok": False, "error": "agent_id is required"}
    rk = str(recovery_key or "").strip()
    hint = (rk[:4] + "-****-" + rk[-4:]) if len(rk) >= 8 else ("****" if rk else "")
    with _LOCK:
        db = _read_json(_fv_path(data_dir), {})
        if not isinstance(db, dict):
            db = {}
        prev = db.get(aid) if isinstance(db.get(aid), dict) else {}
        rec = {
            "agent_id": aid,
            "filevault_enabled": bool(filevault_enabled),
            "recovery_key": rk or prev.get("recovery_key") or "",
            "key_hint": hint or prev.get("key_hint") or "",
            "sip_enabled": bool(sip_enabled),
            "gatekeeper_enabled": bool(gatekeeper_enabled),
            "firewall_enabled": bool(firewall_enabled),
            "mdm_enrolled": bool(mdm_enrolled),
            "mdm_vendor": str(mdm_vendor or "").strip(),
            "updated_at": _now_iso(),
        }
        db[aid] = rec
        _write_json(_fv_path(data_dir), db)
    _audit(data_dir, "rmm_filevault_escrow", actor=actor, agent_id=aid, detail=f"fv={filevault_enabled} sip={sip_enabled} mdm={mdm_enrolled}")
    safe = {k: v for k, v in rec.items() if k != "recovery_key"}
    safe["has_escrow_key"] = bool(rec["recovery_key"])
    return {"ok": True, "posture": safe}


def reveal_filevault_key(data_dir: Path, agent_id: str, actor: str = "admin", reason: str = "") -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    db = _read_json(_fv_path(data_dir), {})
    rec = db.get(aid) if isinstance(db, dict) else None
    if not isinstance(rec, dict) or not rec.get("recovery_key"):
        return {"ok": False, "error": f"No escrowed FileVault recovery key found for '{aid}'"}
    _audit(data_dir, "rmm_filevault_reveal", actor=actor, agent_id=aid, detail=f"reason={reason or 'manual_reveal'}")
    return {"ok": True, "agent_id": aid, "recovery_key": rec["recovery_key"], "updated_at": rec.get("updated_at")}


def get_macos_posture_summary(data_dir: Path) -> dict[str, Any]:
    db = _read_json(_fv_path(data_dir), {})
    items = []
    if isinstance(db, dict):
        for aid, rec in db.items():
            if not isinstance(rec, dict):
                continue
            safe = {k: v for k, v in rec.items() if k != "recovery_key"}
            safe["has_escrow_key"] = bool(rec.get("recovery_key"))
            items.append(safe)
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
        flags = {k: bool(body.get(k, k != "mdm_enrolled")) for k in ("filevault_enabled", "sip_enabled", "gatekeeper_enabled", "firewall_enabled", "mdm_enrolled")}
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
