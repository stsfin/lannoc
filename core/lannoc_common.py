"""LAN NOC Shared Backend Helpers (Phase 20.2 — Zero External Dependencies).

Centralizes common JSON persistence, UTC ISO timestamps, audit logging, and
topology node helpers so feature modules do not duplicate boilerplate.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(path: Path, default: Any) -> Any:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.replace(tmp_name, str(path))
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def append_audit(data_dir: Path, action: str, actor: str = "admin", agent_id: str = "", detail: str = "") -> None:
    try:
        p = data_dir / "rmm_audit.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        entry = {"ts": now_iso(), "action": action, "actor": actor, "detail": detail}
        if agent_id:
            entry["agent_id"] = agent_id
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def first_node_ip(node: dict[str, Any]) -> str:
    if not isinstance(node, dict):
        return ""
    ip = str(node.get("ip") or "").strip()
    if ip:
        return ip
    ips = node.get("ips")
    if isinstance(ips, list) and ips:
        return str(ips[0] or "").strip()
    return ""


def is_node_online(node: dict[str, Any]) -> bool:
    if not isinstance(node, dict):
        return False
    return bool(node.get("online")) or str(node.get("status") or "").lower() == "online"
