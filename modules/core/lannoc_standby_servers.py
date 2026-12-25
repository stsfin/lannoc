"""Standby servers (/api/v57/ha/*): their addresses, whether they answer, and which ones a new agent gets."""
from __future__ import annotations

import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from lannoc_enterprise_store import _default_state, _load_state, _now_iso_utc, _save_state, _STATE_LOCK

# Server addresses end up in install scripts that run as administrator: plain host, port and path only.
SERVER_URL_RE = re.compile(r"https?://(?:[A-Za-z0-9][A-Za-z0-9._-]{0,252}|\[[0-9A-Fa-f:.]{2,45}\])(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~/-]*)?")


def failover_urls(data_dir: Path | str) -> list[str]:
    """The standby servers a newly installed agent gets, when failover is on."""
    ha = get_ha_config(data_dir)["ha"]
    return [u for u in ha.get("standby_urls") or [] if SERVER_URL_RE.fullmatch(str(u))] if ha.get("enabled") else []


def get_ha_config(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        return {"ok": True, "ha": dict(st.get("ha_config") or _default_state()["ha_config"])}


def save_ha_config(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    standbys = []
    raw_sb = body.get("standby_urls")
    if isinstance(raw_sb, str):
        raw_sb = [x.strip() for x in re.split(r"[\r\n,]+", raw_sb) if x.strip()]
    if isinstance(raw_sb, list):
        standbys = [str(u).strip().rstrip("/") for u in raw_sb[:6] if str(u).strip()]
    primary = str(body.get("primary_url") or "").strip().rstrip("/")
    for u in [primary] * bool(primary) + standbys:
        if not SERVER_URL_RE.fullmatch(u):
            return {"ok": False, "error": f"This is no server address: {u[:120]}", "error_key": "haErrUrl", "error_params": {"url": u[:120]}}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ha = st.setdefault("ha_config", _default_state()["ha_config"])
        ha["enabled"] = bool(body.get("enabled", False))
        ha["primary_url"] = primary
        ha["standby_urls"] = standbys
        _save_state(data_dir, st)
        return {"ok": True, "ha": dict(ha)}


def probe_ha_peers(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ha = dict(st.get("ha_config") or _default_state()["ha_config"])
    urls = ([ha["primary_url"]] if ha.get("primary_url") else []) + list(ha.get("standby_urls") or [])
    results = {}
    for u in urls:
        t0 = time.monotonic()
        try:
            req = urllib.request.Request(u + "/api/health", method="GET")
            with urllib.request.urlopen(req, timeout=4) as resp:
                results[u] = {"online": resp.status == 200, "status": resp.status, "latency_ms": round((time.monotonic() - t0) * 1000, 1)}
        except Exception as exc:
            results[u] = {"online": False, "error": str(exc)[:120], "latency_ms": round((time.monotonic() - t0) * 1000, 1)}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        st["ha_config"]["last_check"] = _now_iso_utc()
        st["ha_config"]["standby_status"] = results
        _save_state(data_dir, st)
    return {"ok": True, "checked_at": _now_iso_utc(), "peers": results}


def route_v57_ha_config_get(req: Any) -> None:
    req.send(200, get_ha_config(req.data_dir))


def route_v57_ha_config_save(req: Any) -> None:
    req.send_result(save_ha_config(req.data_dir, req.body(allow_empty=False)))


def route_v57_ha_probe(req: Any) -> None:
    req.send(200, probe_ha_peers(req.data_dir))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v57/ha/config", route_v57_ha_config_get, None),
    ("POST", "/api/v57/ha/config", route_v57_ha_config_save, None),
    ("POST", "/api/v57/ha/probe", route_v57_ha_probe, None),
]
