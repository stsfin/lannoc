"""The endpoints' maintenance windows of the API, kept in the one store (lannoc_maintenance.py).

The API keeps its old shape (days / start_hour / end_hour / customer_id). No screen calls it.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from lannoc_rmm_store import _append_audit, _load_state, _save_state, _STATE_LOCK


def list_maintenance_windows(data_dir: Path) -> dict[str, Any]:
    import lannoc_maintenance as _mw
    return {"ok": True, "windows": _mw.agent_view(data_dir)}


def save_maintenance_window(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    import lannoc_maintenance as _mw
    res = _mw.save_agent_window(data_dir, body)
    if res.get("ok"):
        _append_audit(data_dir, {"action": "maintenance_window_saved", "window_id": (res.get("window") or {}).get("id"), "actor": actor})
    return res


def delete_maintenance_window(data_dir: Path, win_id: str, actor: str = "admin") -> dict[str, Any]:
    import lannoc_maintenance as _mw
    gone = bool(_mw.delete_window(data_dir, str(win_id or "")).get("ok"))
    if gone:
        _append_audit(data_dir, {"action": "maintenance_window_deleted", "window_id": str(win_id), "actor": actor})
    return {"ok": True, "deleted": gone}


def migrate_agent_maintenance_windows(data_dir: Path) -> int | None:
    """Move RMM state "maintenance_windows" into the one store once. None when there is nothing to move."""
    import lannoc_maintenance as _mw
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if "maintenance_windows" not in st:
            return None
        rows = st.pop("maintenance_windows")
        n = _mw.migrate_agent_windows(data_dir, rows if isinstance(rows, list) else [])
        _save_state(data_dir, st)
        return n
