"""Rack designer cabinets and Wake-on-LAN groups & schedules.
Extracted from modules/core/lannoc_core_features.py.
"""
from __future__ import annotations

import base64
import collections
import concurrent.futures
import datetime
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError, clean_mac, node_macs, now_iso as _now_iso, read_json as _read_json, to_float, write_json as _write_json

# ---------------------------------------------------------------------------
# 2. Visual 19" & 10" Homelab Rack Elevation Designer
# ---------------------------------------------------------------------------

def _rack_file(data_dir: Path) -> Path:
    return data_dir / "rack_cabinets.json"


def _default_cabinets() -> list[dict[str, Any]]:
    return [
        {
            "id": "rack-main",
            "name": "Main Homelab Rack",
            "width": "10in",   # "10in" (Homelab Mini-Rack) | "19in" (Standard)
            "totalU": 12,
            "kwhPrice": 0.15,
            "currency": "€",
            "slots": [],
        }
    ]


def load_rack_cabinets(data_dir: Path) -> list[dict[str, Any]]:
    raw = _read_json(_rack_file(data_dir), None)
    return raw if isinstance(raw, list) and raw else _default_cabinets()


def save_rack_cabinets(data_dir: Path, cabinets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean: list[dict[str, Any]] = []
    for idx, cab in enumerate(cabinets if isinstance(cabinets, list) else []):
        if not isinstance(cab, dict):
            continue
        width = "10in" if str(cab.get("width") or "").strip().lower() in ("10", "10in", "10\"") else "19in"
        try:
            total_u = max(4, min(48, int(cab.get("totalU") or 12)))
        except (TypeError, ValueError):
            total_u = 12
        slots_clean: list[dict[str, Any]] = []
        for s in (cab.get("slots") or []):
            if not isinstance(s, dict):
                continue
            try:
                start_u = max(1, min(total_u, int(s.get("startU") or 1)))
                height_u = max(1, min(total_u - start_u + 1, int(s.get("heightU") or 1)))
            except (TypeError, ValueError):
                continue
            watts = max(0.0, min(100000.0, to_float(s.get("watts")) or 0.0))
            slots_clean.append({
                "id": str(s.get("id") or f"slot-{start_u}"),
                "nodeId": str(s.get("nodeId") or ""),
                "label": str(s.get("label") or "Device")[:80],
                "startU": start_u,
                "heightU": height_u,
                "side": "rear" if str(s.get("side") or "").lower() == "rear" else "front",
                "watts": round(watts, 1),
                "color": str(s.get("color") or "#38bdf8")[:24],
                # Power feed (Rack designer): single PDU-A / PDU-B, or dual PSU on both.
                "dualPsu": bool(s.get("dualPsu")),
                "psuA": "pdu-b" if str(s.get("psuA") or "").lower() == "pdu-b" else "pdu-a",
                "psuB": (lambda v: v if v in ("pdu-a", "pdu-b") else "none")(str(s.get("psuB") or "").lower()),
            })
        price = to_float(cab.get("kwhPrice"))
        kwh_price = 0.15 if price is None else max(0.0, min(10000.0, price))  # a kWh costs tens of yen or forints
        currency = str(cab.get("currency") or "€").strip()[:6] or "€"
        clean.append({
            "id": str(cab.get("id") or f"rack-{idx + 1}")[:48],
            "name": str(cab.get("name") or f"Rack {idx + 1}")[:80],
            "width": width,
            "totalU": total_u,
            "kwhPrice": round(kwh_price, 4),
            "currency": currency,
            "slots": slots_clean,
        })
        # power budget used by the Rack Power / PDU card (was dropped on save, so it was always 230 V / 16 A)
        for key, lo, hi in (("voltage", 90, 480), ("circuitAmps", 1, 125)):
            try:
                if cab.get(key) not in (None, ""):
                    clean[-1][key] = max(lo, min(hi, float(cab.get(key))))
            except (TypeError, ValueError):
                pass
    if not clean:
        clean = _default_cabinets()
    _write_json(_rack_file(data_dir), clean)
    return clean


# ---------------------------------------------------------------------------
# 3. Scheduled Wake-on-LAN & Power Groups
# ---------------------------------------------------------------------------

def _wol_file(data_dir: Path) -> Path:
    return data_dir / "wol_schedules.json"


_WOL_LOCK = threading.Lock()  # the scheduler and a save from the page both read, change and write the file
_WOL_LATE = datetime.timedelta(minutes=10)  # the scheduler has other work too and can miss the minute itself


def load_wol_config(data_dir: Path) -> dict[str, Any]:
    raw = _read_json(_wol_file(data_dir), {})
    raw = raw if isinstance(raw, dict) else {}
    return {k: [x for x in raw.get(k) or [] if isinstance(x, dict)] if isinstance(raw.get(k), list) else [] for k in ("groups", "schedules")}


def _last_due(hhmm: Any, now: datetime.datetime) -> datetime.datetime | None:
    """When this time of day was last: today, or yesterday if it is still ahead."""
    m = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", str(hhmm or ""))
    if not m:
        return None
    due = now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
    return due if due <= now else due - datetime.timedelta(days=1)


def save_wol_config(data_dir: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    with _WOL_LOCK:
        old = load_wol_config(data_dir)
        old_by_id = {str(x.get("id")): x for x in old["groups"] + old["schedules"]}
        now = datetime.datetime.now().astimezone()

        def mac(value: Any, before: Any) -> str:
            text = str(value or "").strip()
            if not clean_mac(text) and text not in (before or []):  # one saved earlier must not keep the user from saving the rest
                raise KeyedError("errMac", f"{text} is not a MAC address.", {"mac": text[:40]})
            return clean_mac(text) or text

        out: dict[str, Any] = {"groups": [], "schedules": []}
        for g in cfg.get("groups") if isinstance(cfg.get("groups"), list) else []:
            if isinstance(g, dict):
                was = old_by_id.get(str(g.get("id"))) or {}
                out["groups"].append({
                    "id": str(g.get("id") or f"grp-{secrets.token_hex(4)}")[:48], "name": str(g.get("name") or "")[:80],
                    "macs": list(dict.fromkeys(mac(m, was.get("macs")) for m in g.get("macs") or [] if m)),
                    "nodeIds": [str(x) for x in g.get("nodeIds") or [] if x],
                })
        for s in cfg.get("schedules") if isinstance(cfg.get("schedules"), list) else []:
            if not isinstance(s, dict):
                continue
            was, due = old_by_id.get(str(s.get("id"))) or {}, _last_due(s.get("timeHHMM"), now)
            if due is None and s.get("timeHHMM") != was.get("timeHHMM"):
                raise KeyedError("errTime", "Enter the time as hours and minutes, for example 07:30.")
            days = [d for d in s.get("days") or [] if d in range(7) and not isinstance(d, bool)]
            if s.get("days") and not days:
                raise ValueError("days: numbers from 0 (Monday) to 6 (Sunday)")
            # A new time that has just passed starts tomorrow, not at once.
            same = was.get("timeHHMM") == s.get("timeHHMM")
            last = str(was.get("lastRunDate") or "") if same else due.strftime("%Y-%m-%d") if due and now - due >= datetime.timedelta(minutes=1) else ""
            out["schedules"].append({
                "id": str(s.get("id") or f"sch-{secrets.token_hex(4)}")[:48], "name": str(s.get("name") or "")[:80],
                "mac": mac(s["mac"], [was.get("mac")]) if s.get("mac") else "", "groupId": str(s.get("groupId") or ""),
                "timeHHMM": str(s.get("timeHHMM") or ""), "days": days, "enabled": bool(s.get("enabled", True)), "lastRunDate": last,
                **({k: was[k] for k in ("lastRunAt", "lastSent") if k in was}),
            })
        _write_json(_wol_file(data_dir), out)
        return out


def _wake(macs: list[str], send_wol_fn: Callable[[str, str], list[str]], subnet: str) -> tuple[int, list[str]]:
    """(how many got a packet, the addresses it could not be sent to)"""
    failed = []
    for m in macs:
        try:
            send_wol_fn(m, subnet)
        except (OSError, ValueError):
            failed.append(m)
    return len(macs) - len(failed), failed


def _group_macs(grp: dict[str, Any], topo: dict[str, Any]) -> list[str]:
    ids = {str(x) for x in grp.get("nodeIds") or []}
    of_nodes = [m for n in topo.get("nodes") or [] if isinstance(n, dict) and str(n.get("id")) in ids for m in node_macs(n)]
    return list(dict.fromkeys([clean_mac(m) or str(m) for m in grp.get("macs") or [] if m] + of_nodes))


def evaluate_due_wol_schedules(
    data_dir: Path,
    topo: dict[str, Any],
    send_wol_fn: Callable[[str, str], list[str]],
    subnet_str: str,
    now: datetime.datetime | None = None,
) -> list[dict[str, Any]]:
    now = now or datetime.datetime.now().astimezone()
    fired: list[dict[str, Any]] = []
    with _WOL_LOCK:
        cfg = load_wol_config(data_dir)
        groups = {str(g.get("id") or ""): g for g in cfg["groups"]}
        for sch in cfg["schedules"]:
            due = _last_due(sch.get("timeHHMM"), now) if sch.get("enabled") else None
            if due is None or now - due > _WOL_LATE or str(sch.get("lastRunDate") or "") >= due.strftime("%Y-%m-%d"):
                continue
            if sch.get("days") and due.weekday() not in sch["days"]:
                continue
            macs = [str(sch["mac"]).strip()] if sch.get("mac") else []
            macs = list(dict.fromkeys(macs + _group_macs(groups.get(str(sch.get("groupId") or "")) or {}, topo)))
            sent, failed = _wake(macs, send_wol_fn, subnet_str)
            sch.update(lastRunDate=due.strftime("%Y-%m-%d"), lastRunAt=now.isoformat(timespec="seconds"), lastSent=sent)
            fired.append({"id": sch.get("id"), "name": sch.get("name"), "sent": sent, "failed": failed, "at": sch["lastRunAt"]})
        if fired:
            _write_json(_wol_file(data_dir), cfg)
    return fired


# ── Routes (/api/v24: rack cabinets, Wake-on-LAN power groups) ──

def _route_racks_get(req: Any) -> None:
    req.send(200, {"ok": True, "cabinets": load_rack_cabinets(req.data_dir)})


def _route_racks_post(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, {"ok": True, "cabinets": save_rack_cabinets(req.data_dir, body.get("cabinets") or [])})


def _route_wol_get(req: Any) -> None:
    req.send(200, {"ok": True, **load_wol_config(req.data_dir)})


def _route_wol_post(req: Any) -> None:
    req.send(200, {"ok": True, **save_wol_config(req.data_dir, req.body(allow_empty=True))})


def _route_wake_group(req: Any) -> None:
    body = req.body(allow_empty=True)
    gid = str(body.get("groupId") or "").strip()
    cfg = load_wol_config(req.data_dir)
    grp = next((g for g in (cfg.get("groups") or []) if str(g.get("id") or "") == gid), None)
    if not grp:
        req.send(404, {"ok": False, "error": "Power group not found"})
        return
    topo = req.topology()
    macs = _group_macs(grp, topo)
    subnet = str(req.service("wol_subnet_override") or (topo.get("meta") or {}).get("subnet") or "192.168.0.0/24")
    sent, failed = _wake(macs, req.service("send_wol"), subnet)
    if not sent:
        name = str(grp.get("name") or gid)
        raise KeyedError("wolNoneSent", f"Nothing could be sent to {name}. Check its MAC addresses.", {"name": name})
    req.send(200, {"ok": True, "groupId": gid, "sent": sent, "failed": failed, "macs": macs})


ROUTES = [
    ("GET",  "/api/v24/racks",                       _route_racks_get,  None),
    ("POST", "/api/v24/racks",                       _route_racks_post, None),
    ("GET",  "/api/v24/wol-automation",              _route_wol_get,    None),
    ("POST", "/api/v24/wol-automation",              _route_wol_post,   None),
    ("POST", "/api/v24/wol-automation/wake-group",   _route_wake_group, None),
]
