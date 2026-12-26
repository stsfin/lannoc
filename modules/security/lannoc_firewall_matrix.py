"""The firewall matrix (/api/v45/fw-matrix*): which network may reach which, as noted by hand."""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, List

from lannoc_common import load_nodes, read_json as _read_json, write_json as _write_json


def _fw_file(data_dir: Path) -> Path:
    return data_dir / "v45_fw_matrix.json"


def _discover_vlans(topology_path: Path, rules: List[Dict[str, Any]]) -> List[str]:
    vlans = set()
    for n in load_nodes(topology_path):
        v = str(n.get("vlan") or "").strip()
        if v:
            vlans.add(v if v.upper().startswith("VLAN") else f"VLAN {v}")
    for r in rules:
        for k in ("srcVlan", "dstVlan"):
            v = str(r.get(k) or "").strip()
            if v and v.upper() != "ANY":
                vlans.add(v)
    return sorted(vlans)


def get_fw_matrix(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    rules = _read_json(_fw_file(data_dir), [])
    if not isinstance(rules, list):
        rules = []
    vlans = _discover_vlans(topology_path, rules)
    warnings = []
    for r in rules:
        src = str(r.get("srcVlan") or "").upper()
        dst = str(r.get("dstVlan") or "").upper()
        act = str(r.get("action") or "").lower()
        ports = str(r.get("ports") or "ANY").upper()
        if act == "allow" and (src == "ANY" or dst == "ANY") and ports in ("", "ANY", "*"):
            warnings.append({"src": r.get("srcVlan"), "dst": r.get("dstVlan")})
        elif act == "allow" and "GUEST" in src and ("LAN" in dst or "SERVER" in dst or "MGMT" in dst):
            warnings.append({"src": r.get("srcVlan"), "dst": r.get("dstVlan")})
    return {"ok": True, "vlans": vlans, "rules": rules, "warnings": warnings}


def save_fw_rule(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    src = str(payload.get("srcVlan") or "").strip()
    dst = str(payload.get("dstVlan") or "").strip()
    if not src or not dst:
        return {"ok": False, "error_key": "errFillFields", "error": "Source VLAN and Destination VLAN are required"}
    action = str(payload.get("action") or "allow").strip().lower()
    if action not in ("allow", "limited", "block"):
        action = "allow"
    rules = _read_json(_fw_file(data_dir), [])
    if not isinstance(rules, list):
        rules = []
    rid = str(payload.get("id") or "").strip() or f"fw-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": rid,
        "srcVlan": src[:48],
        "dstVlan": dst[:48],
        "action": action,
        "ports": str(payload.get("ports") or ("ANY" if action == "allow" else "")).strip()[:80],
        "source": str(payload.get("source") or "manual").strip()[:32],
        "note": str(payload.get("note") or "").strip()[:140],
    }
    rules = [r for r in rules if r.get("id") != rid]
    rules.append(entry)
    _write_json(_fw_file(data_dir), rules)
    return {"ok": True, "rule": entry}


def delete_fw_rule(data_dir: Path, rule_id: str) -> Dict[str, Any]:
    rules = _read_json(_fw_file(data_dir), [])
    if not isinstance(rules, list):
        rules = []
    before = len(rules)
    rules = [r for r in rules if r.get("id") != rule_id]
    _write_json(_fw_file(data_dir), rules)
    return {"ok": True, "deleted": before - len(rules)}


def route_v45_fw_get(req: Any) -> None:
    req.send(200, get_fw_matrix(req.data_dir, req.topology_path()))


def route_v45_fw_save(req: Any) -> None:
    req.send(200, save_fw_rule(req.data_dir, req.body()))


def route_v45_fw_delete(req: Any) -> None:
    req.send(200, delete_fw_rule(req.data_dir, str(req.body().get("id") or "")))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v45/fw-matrix", route_v45_fw_get, "audit"),
    ("POST", "/api/v45/fw-matrix", route_v45_fw_save, "audit"),
    ("POST", "/api/v45/fw-matrix/delete", route_v45_fw_delete, "audit"),
]
