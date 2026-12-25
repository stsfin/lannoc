"""Alerts by sound and voice (/api/v49/audio*): the settings, and the events that the page reads out."""
from __future__ import annotations

from typing import Any

from lannoc_common import number_between


def get_audio_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v49Audio")
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "chimesEnabled": bool(cfg.get("chimesEnabled", True)),
        "ttsEnabled": bool(cfg.get("ttsEnabled", False)),
        "volume": float(cfg.get("volume") if cfg.get("volume") is not None else 0.6),
        "quietStart": str(cfg.get("quietStart") or "22:00"),
        "quietEnd": str(cfg.get("quietEnd") or "07:00"),
        "wallboardOnly": bool(cfg.get("wallboardOnly", False)),
    }


def audio_events(events: list[dict[str, Any]], topology: dict[str, Any]) -> list[dict[str, Any]]:
    """The newest outages and recoveries worth a sound: the internet connection, devices marked critical, and services."""
    loud = {str(n.get("id")) for n in ((topology or {}).get("nodes") or [])
            if isinstance(n, dict) and (n.get("critical") is True or str(n.get("category") or "").lower() == "wan")}
    out = []
    for e in events:  # newest first
        kind = str(e.get("kind") or "")
        if kind == "service_down" or (kind in ("offline", "online") and str(e.get("nodeId") or "") in loud):
            out.append({"ts": str(e.get("ts") or ""), "nodeId": str(e.get("nodeId") or ""), "label": str(e.get("label") or ""), "kind": kind,
                        "detail": str(e.get("detail") or "") if kind == "service_down" else ""})
            if len(out) >= 20:
                break
    return out


def save_audio_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v49Audio")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    for k in ("enabled", "chimesEnabled", "ttsEnabled", "wallboardOnly"):
        if k in body:
            cfg[k] = bool(body.get(k))
    if "volume" in body:
        cfg["volume"] = number_between("volume", body.get("volume"), 0, 1)
    if "quietStart" in body:
        cfg["quietStart"] = str(body.get("quietStart") or "22:00")[:5]
    if "quietEnd" in body:
        cfg["quietEnd"] = str(body.get("quietEnd") or "07:00")[:5]
    saved["v49Audio"] = cfg
    return get_audio_config(saved)


def route_v49_audio_get(req: Any) -> None:
    req.send(200, get_audio_config(req.settings()))


def route_v49_audio_events(req: Any) -> None:
    from lannoc_flow_blocks import recent_flow_sounds
    events = audio_events(req.service("history").get_payload().get("events") or [], req.topology())
    req.send(200, {"ok": True, "events": [*recent_flow_sounds(), *events]})


def route_v49_audio_save(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(lambda cur: save_audio_config(cur, body)))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v49/audio/config", route_v49_audio_get, None),
    ("GET", "/api/v49/audio/events", route_v49_audio_events, None),
    ("POST", "/api/v49/audio/config", route_v49_audio_save, None),
]
