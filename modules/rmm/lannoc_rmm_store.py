"""The RMM file (rmm_agents.json) with its one lock, its daily spare copy and what an empty one holds, and the audit log (rmm_audit.jsonl). Everything in RMM that reads or saves goes through here."""
from __future__ import annotations

import datetime
import hashlib
import json
import math
import pickle
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import load_json, write_json


_STATE_LOCK = threading.RLock()


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _sha256_hex(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()


def _state_path(data_dir: Path) -> Path:
    return Path(data_dir) / "rmm_agents.json"


def _audit_path(data_dir: Path) -> Path:
    return Path(data_dir) / "rmm_audit.jsonl"


_TRAY_PALETTES: dict[str, dict[str, str]] = {
    "midnight": {"bg_color": "#0f172a", "card_color": "#1e293b", "accent_color": "#38bdf8", "text_color": "#f8fafc"},
    "arctic": {"bg_color": "#f8fafc", "card_color": "#ffffff", "accent_color": "#2563eb", "text_color": "#0f172a"},
    "emerald": {"bg_color": "#06201a", "card_color": "#0b3329", "accent_color": "#10b981", "text_color": "#ecfdf5"},
    "amber": {"bg_color": "#1c1409", "card_color": "#2e2110", "accent_color": "#f59e0b", "text_color": "#fffbeb"},
}


def _default_tray_theme() -> dict[str, Any]:
    return {
        "brand_name": "Z9 Control Center",
        "subtitle": "Managed Endpoint & Helpdesk",
        "palette": "midnight",
        "bg_color": "#0f172a",
        "card_color": "#1e293b",
        "accent_color": "#38bdf8",
        "text_color": "#f8fafc",
        "logo_url": "",
        "show_copy_ip": True,
        "show_support": True,
        "show_netcheck": True,
        "show_reboot_banner": True,
        "custom_links": [],
    }


def _default_update_policy() -> dict[str, Any]:
    return {
        "enabled": True,
        "target_version": "",
        "repo": "stsfin/lannoc",
        "last_checked_at": "",
        "win_show_tray_icon": True,
        "win_tray_icon_path": r"C:\Program Files\LAN-NOC-Agent\lannoc-agent.ico",
        "win_tray_theme": _default_tray_theme(),
        "win_uninstall_pin_hash": "",
        "win_uninstall_pin_set": False,
        "binaries": {
            "linux-x86_64": {"url": "", "sha256": ""},
            "linux-aarch64": {"url": "", "sha256": ""},
            "windows-x86_64": {"url": "", "sha256": ""},
            "windows-aarch64": {"url": "", "sha256": ""},
        },
    }


_STATE_CACHE: dict[str, tuple[int, int, dict[str, Any]]] = {}


def _base_state() -> dict[str, Any]:
    return {
        "enroll_tokens": [],
        "agents": {},
        "commands": {},
        "custom_scripts": [],
        "asset_groups": [],
        "schedules": [],
        "auto_update": _default_update_policy(),
    }


def _load_state_ro(data_dir: Path) -> dict[str, Any]:
    """Read-only cached loader for rmm_agents.json (must be called under _STATE_LOCK).

    Keyed by (path, mtime_ns, size) so any write — internal or external — invalidates it.
    Callers MUST NOT mutate the returned dict; use _load_state() for write paths. What a caller hands out goes
    through _private_copy(), so nobody outside can change what later reads see.
    """
    p = _state_path(data_dir)
    key = str(p)
    try:
        st_stat = p.stat()
        sig = (st_stat.st_mtime_ns, st_stat.st_size)
    except FileNotFoundError:
        _STATE_CACHE.pop(key, None)
        return _base_state()
    cached = _STATE_CACHE.get(key)
    if cached is not None and cached[0] == sig[0] and cached[1] == sig[1]:
        return cached[2]
    base = _base_state()
    base.update(load_json(p, {}, dict))
    if not isinstance(base.get("auto_update"), dict):
        base["auto_update"] = _default_update_policy()
    _STATE_CACHE[key] = (sig[0], sig[1], base)
    return base


def _private_copy(value: Any) -> Any:
    """A deep copy of plain JSON-like data from the cached state (pickle: several times faster than copy.deepcopy)."""
    return pickle.loads(pickle.dumps(value, pickle.HIGHEST_PROTOCOL))


def _load_state(data_dir: Path) -> dict[str, Any]:
    """The RMM data, to change and save. Raises a KeyedError while the file cannot be opened: without its endpoints every agent
    would count as revoked."""
    base = _base_state()
    base.update(load_json(_state_path(data_dir), {}, dict))
    if not isinstance(base.get("auto_update"), dict):
        base["auto_update"] = _default_update_policy()
    return base


def _save_state(data_dir: Path, state: dict[str, Any]) -> None:
    p = _state_path(data_dir)
    write_json(p, state, compact=True)
    # Not cached here: the caller goes on using its dict, and agents save far more often than anyone reads.
    # The next read parses the file once and caches exactly what is on disk.
    _STATE_CACHE.pop(str(p), None)


def keep_spare_copy(data_dir: Path) -> bool:
    """Once a day a copy of the RMM file, rmm_agents.spare.json, to go back to by hand. Never of an empty one: that may be
    what is left after the file was damaged."""
    spare = Path(data_dir) / "rmm_agents.spare.json"
    if spare.exists() and time.time() - spare.stat().st_mtime < 86400:
        return False
    with _STATE_LOCK:
        state = _load_state_ro(data_dir)
        if not state.get("agents"):
            return False
        write_json(spare, state, compact=True)
    return True


def _append_audit(data_dir: Path, event: dict[str, Any]) -> None:
    ap = _audit_path(data_dir)
    ap.parent.mkdir(parents=True, exist_ok=True)
    rec = {"ts": _now_iso(), **event}
    with ap.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _alert_i18n(title_key: str, title_params: dict[str, Any], message_key: str = "", message_params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Translation keys for an alert. `title` / `message` stay English for e-mail, webhooks and the API;
    the console shows ui.<key> from the viewer's language pack with {name} placeholders filled from the params."""
    out: dict[str, Any] = {"title_key": title_key, "title_params": dict(title_params or {})}
    if message_key:
        out["message_key"] = message_key
        out["message_params"] = dict(message_params or {})
    return out


def read_rmm_audit(data_dir: Path, limit: int = 80) -> list[dict[str, Any]]:
    ap = _audit_path(data_dir)
    if not ap.exists():
        return []
    lines = ap.read_text(encoding="utf-8", errors="replace").splitlines()
    out: list[dict[str, Any]] = []
    for ln in reversed(lines[-max(1, min(limit, 500)):]):
        try:
            out.append(json.loads(ln))
        except Exception:
            pass
    return out


def _age_sec(iso: Any, now: float) -> float:
    """Seconds since an ISO time; very old when it cannot be read."""
    try:
        return now - datetime.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return math.inf


def os_kind(os_name: Any) -> str:
    """windows / macos / linux. The Rust agent reports "macos", the Python agent sys.platform ("darwin")."""
    o = str(os_name or "").strip().lower()
    if "mac" in o or "darwin" in o:
        return "macos"
    if o.startswith("win"):
        return "windows"
    return "linux" if o else ""


ONLINE_GRACE_SEC = 180


def is_agent_online(ag: dict[str, Any], now: float | None = None) -> bool:
    return not ag.get("revoked") and (time.time() if now is None else now) - float(ag.get("last_seen_ts") or 0) <= ONLINE_GRACE_SEC
