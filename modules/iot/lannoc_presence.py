"""Who is at home (/api/v49/presence*), told by the devices they carry."""
from __future__ import annotations

import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from lannoc_common import node_ips, read_json, write_json


def _presence_log_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v49_presence_log.json"


def _load_presence_state(data_dir: Path) -> dict[str, Any]:
    j = read_json(_presence_log_path(data_dir), None)
    if isinstance(j, dict):
        return j
    return {"lastState": {}, "minutesToday": {}, "day": time.strftime("%Y-%m-%d"), "events": []}


def _save_presence_state(data_dir: Path, st: dict[str, Any]) -> None:
    st["events"] = (st.get("events") or [])[:120]
    write_json(_presence_log_path(data_dir), st)


def _fire_webhook_best_effort(url: str, payload: dict[str, Any]) -> None:
    u = str(url or "").strip()
    if not u.startswith(("http://", "https://")):
        return
    try:
        req = urllib.request.Request(u, data=json.dumps(payload).encode("utf-8"), method="POST")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=4):
            pass
    except Exception:
        pass


_PRESENCE_LOCK = threading.Lock()


def shown_member(m: dict[str, Any]) -> dict[str, Any]:
    """A member as the page gets it: whoever has the webhook address can start that automation in Home Assistant."""
    return {**{k: v for k, v in m.items() if k != "haWebhookUrl"}, "hasWebhook": bool(m.get("haWebhookUrl"))}


def get_presence_dashboard(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    """Who is at home. Counts the minutes and notes arrivals and departures since the last call; the background loop of
    serve_map calls it every half a minute, so nobody has to keep the page open."""
    with _PRESENCE_LOCK:
        return _presence_dashboard(saved, topology, data_dir)


def _presence_dashboard(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    members = (saved or {}).get("v49PresenceMembers")
    if not isinstance(members, list):
        members = []
    nodes = (topology or {}).get("nodes") or []
    online_ips = {ip.lower() for n in nodes if n.get("online") is True or str(n.get("status") or "").lower() == "online" for ip in node_ips(n)}
    online_macs = {m.lower().replace("-", ":") for n in nodes if n.get("online") is True or str(n.get("status") or "").lower() == "online"
                   for m in re.split(r"[/,;\s]+", " ".join(str(x) for x in (n.get("mac") or "", *(n.get("macs") or [])))) if m}

    st = _load_presence_state(data_dir)
    today = time.strftime("%Y-%m-%d")
    if st.get("day") != today:
        st["day"] = today
        st["minutesToday"] = {}

    now_ts = int(time.time())
    last_check = int(st.get("lastCheckTs") or now_ts)
    delta_min = max(0.0, min(15.0, (now_ts - last_check) / 60.0))
    st["lastCheckTs"] = now_ts

    result_members: list[dict[str, Any]] = []
    for m in members:
        mid = str(m.get("id") or "")
        ip = str(m.get("ip") or "").strip().lower()
        mac = str(m.get("mac") or "").strip().lower().replace("-", ":")
        is_home = bool((ip and ip in online_ips) or (mac and mac in online_macs))
        prev = st.get("lastState", {}).get(mid)
        if prev is not None and bool(prev) != is_home:
            ev = {
                "ts": time.strftime("%H:%M:%S"),
                "date": today,
                "memberId": mid,
                "name": str(m.get("name") or mid),
                "event": "arrived" if is_home else "departed",
            }
            st.setdefault("events", []).insert(0, ev)
            if m.get("haWebhookUrl"):
                threading.Thread(target=_fire_webhook_best_effort, args=(str(m.get("haWebhookUrl")), ev), daemon=True).start()
        st.setdefault("lastState", {})[mid] = is_home
        if is_home and not m.get("paused"):
            st.setdefault("minutesToday", {})[mid] = round(float(st.get("minutesToday", {}).get(mid, 0.0)) + delta_min, 3)
        result_members.append({
            **shown_member(m),
            "isHome": is_home,
            "minutesToday": round(float(st.get("minutesToday", {}).get(mid, 0.0))),
        })

    _save_presence_state(data_dir, st)
    return {
        "ok": True,
        "homeCount": sum(1 for x in result_members if x["isHome"]),
        "totalCount": len(result_members),
        "members": result_members,
        "events": (st.get("events") or [])[:25],
    }


def save_presence_member(saved: dict[str, Any], body: dict[str, Any]) -> list[dict[str, Any]]:
    members = list((saved or {}).get("v49PresenceMembers") or [])
    if body.get("deleteId"):
        members = [m for m in members if str(m.get("id")) != str(body.get("deleteId"))]
    else:
        mid = str(body.get("id") or ("mem_" + secrets.token_hex(4)))
        old = next((m for m in members if str(m.get("id")) == mid), {})
        hook = str(body.get("haWebhookUrl") if "haWebhookUrl" in body else old.get("haWebhookUrl") or "").strip()
        item = {
            "id": mid,
            "name": str(body.get("name") or "Member").strip()[:48],
            "device": str(body.get("device") or "Phone").strip()[:48],
            "ip": str(body.get("ip") or "").strip(),
            "mac": str(body.get("mac") or "").strip().lower(),
            "haWebhookUrl": hook,
            "paused": bool(body.get("paused", False)),
        }
        members = [m for m in members if str(m.get("id")) != mid]
        members.append(item)
    saved["v49PresenceMembers"] = members[:40]
    return members


def toggle_presence_pause(saved: dict[str, Any], member_id: str, paused: bool) -> dict[str, Any]:
    members = list((saved or {}).get("v49PresenceMembers") or [])
    target = None
    for m in members:
        if str(m.get("id")) == str(member_id):
            m["paused"] = bool(paused)
            target = m
            break
    if not target:
        raise ValueError("Member not found")
    saved["v49PresenceMembers"] = members
    return {"ok": True, "member": shown_member(target)}


def route_v49_presence_get(req: Any) -> None:
    req.send(200, get_presence_dashboard(req.settings(), req.topology(), req.data_dir))


def route_v49_presence_members(req: Any) -> None:
    body = req.body()
    members = req.update_settings(lambda cur: save_presence_member(cur, body))
    req.send(200, {"ok": True, "members": [shown_member(m) for m in members]})


def route_v49_presence_pause(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(
        lambda cur: toggle_presence_pause(cur, str(body.get("id") or ""), bool(body.get("paused", False)))
    ))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v49/presence", route_v49_presence_get, "iot"),
    ("POST", "/api/v49/presence/members", route_v49_presence_members, "iot"),
    ("POST", "/api/v49/presence/pause", route_v49_presence_pause, "iot"),
]
