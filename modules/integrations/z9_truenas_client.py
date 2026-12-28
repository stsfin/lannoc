"""A TrueNAS: its JSON-RPC interface over a WebSocket, and its pools, load and temperature."""
from __future__ import annotations

import datetime
import json
import math
from typing import Any

from z9_common import add_reason as _note, http_get_text as _http_get_text
from z9_ws import WebSocketClient, connect_ws


def signed_in(base_url: str, api_key: str, timeout: float) -> WebSocketClient:
    """A connection to TrueNAS 25.04+ (`/api/current`), signed in with the API key."""
    ws = connect_ws(base_url, "/api/current", timeout=timeout)
    if api_key:
        try:
            said = ws.ask(1, "auth.login_with_api_key", [api_key], timeout)
            if said.get("error"):
                raise RuntimeError(f"Auth error: {said['error'].get('message') or said['error']}")
            if said.get("result") is False:
                raise RuntimeError("TrueNAS API key rejected")
        except Exception:
            ws.close()
            raise
    return ws


def _truenas_ws_call(base_url: str, api_key: str, method: str = "pool.query", params: list[Any] | None = None) -> Any:
    """Call a TrueNAS 25.04+ JSON-RPC 2.0 method over WebSocket (`/api/current`)."""
    ws = signed_in(base_url, api_key, 3.0)
    try:
        said = ws.ask(2, method, params if params is not None else [], 3.0)
        if said.get("error"):
            raise RuntimeError(f"{method} error: {said['error'].get('message') or said['error']}")
        return said.get("result")
    finally:
        ws.close()


def _truenas_ws_pool_query(base_url: str, api_key: str) -> list[dict[str, Any]]:
    res = _truenas_ws_call(base_url, api_key, "pool.query", [])
    return res if isinstance(res, list) else []


def _probe_truenas(base_url: str, api_key: str, why: list[Exception] | None = None) -> dict[str, Any] | None:
    headers: dict[str, str] = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    data: Any = None
    sys_info: dict[str, Any] = {}
    rep_temp: float | None = None
    try:
        raw = _http_get_text(
            f"{base_url}/api/v2.0/pool",
            headers=headers,
            timeout_sec=2.5,
            insecure_ssl=True,
            secret_to_redact=api_key,
        )
        data = json.loads(raw)
        try:
            si_raw = _http_get_text(
                f"{base_url}/api/v2.0/system/info",
                headers=headers,
                timeout_sec=2.0,
                insecure_ssl=True,
                secret_to_redact=api_key,
            )
            si = json.loads(si_raw)
            if isinstance(si, dict):
                sys_info = si
        except Exception:
            pass
    except Exception:
        data = None
    if not isinstance(data, list):
        try:
            data = _truenas_ws_pool_query(base_url, api_key)
        except Exception as exc:
            _note(why, exc)
            return None
        try:
            si = _truenas_ws_call(base_url, api_key, "system.info", [])
            if isinstance(si, dict):
                sys_info = si
        except Exception:
            pass
        try:
            now_epoch = int(datetime.datetime.now().timestamp())
            rep = _truenas_ws_call(
                base_url,
                api_key,
                "reporting.netdata_get_data",
                [[{"name": "cputemp"}], {"start": now_epoch - 180, "end": now_epoch, "aggregate": True}],
            )
            if isinstance(rep, list) and rep:
                r0 = rep[0] if isinstance(rep[0], dict) else {}
                rows = r0.get("data") if isinstance(r0.get("data"), list) else []
                for row in reversed(rows):
                    if isinstance(row, list) and len(row) > 1:
                        vals = [float(v) for v in row[1:] if isinstance(v, (int, float)) and math.isfinite(float(v))]
                        if vals:
                            rep_temp = round(sum(vals) / len(vals), 1)
                            break
        except Exception:
            pass

    pools: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        sz = item.get("size")
        alloc = item.get("allocated")
        free = item.get("free")
        scan = item.get("scan") if isinstance(item.get("scan"), dict) else {}
        pools.append({
            "name": str(item.get("name") or ""),
            "status": str(item.get("status") or ""),
            "healthy": bool(item.get("healthy")),
            "sizeBytes": int(sz) if isinstance(sz, (int, float)) else None,
            "allocatedBytes": int(alloc) if isinstance(alloc, (int, float)) else None,
            "freeBytes": int(free) if isinstance(free, (int, float)) else None,
            "scanState": str(scan.get("state") or ""),
            "scanErrors": int(scan.get("errors") or 0) if scan.get("errors") is not None else 0,
        })
    out: dict[str, Any] = {"osKind": "truenas", "pools": pools}
    try:
        disks_raw = _truenas_ws_call(base_url, api_key, "disk.query", [])
        if isinstance(disks_raw, list):
            out["diskCount"] = len(disks_raw)
    except Exception:
        pass
    loadavg = sys_info.get("loadavg") if isinstance(sys_info.get("loadavg"), list) else []
    if loadavg and isinstance(loadavg[0], (int, float)):
        out["cpuLoad1"] = round(float(loadavg[0]), 2)
    if rep_temp is not None:
        out["tempC"] = rep_temp
    return out
