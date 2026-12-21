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

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json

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
    fp = _rack_file(data_dir)
    if fp.is_file():
        try:
            raw = json.loads(fp.read_text(encoding="utf-8-sig"))
            if isinstance(raw, list) and raw:
                return raw
        except Exception:
            pass
    return _default_cabinets()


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
            try:
                watts = max(0.0, float(s.get("watts") or 0))
            except (TypeError, ValueError):
                watts = 0.0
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
        try:
            kwh_price = max(0.0, min(10.0, float(cab.get("kwhPrice") if cab.get("kwhPrice") is not None else 0.15)))
        except (TypeError, ValueError):
            kwh_price = 0.15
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
    _rack_file(data_dir).write_text(json.dumps(clean, indent=2), encoding="utf-8")
    return clean


# ---------------------------------------------------------------------------
# 3. Scheduled Wake-on-LAN & Power Groups
# ---------------------------------------------------------------------------

def _wol_file(data_dir: Path) -> Path:
    return data_dir / "wol_schedules.json"


def load_wol_config(data_dir: Path) -> dict[str, Any]:
    fp = _wol_file(data_dir)
    if fp.is_file():
        try:
            raw = json.loads(fp.read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict):
                return {
                    "groups": raw.get("groups") if isinstance(raw.get("groups"), list) else [],
                    "schedules": raw.get("schedules") if isinstance(raw.get("schedules"), list) else [],
                }
        except Exception:
            pass
    return {"groups": [], "schedules": []}


def save_wol_config(data_dir: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    out = {
        "groups": cfg.get("groups") if isinstance(cfg.get("groups"), list) else [],
        "schedules": cfg.get("schedules") if isinstance(cfg.get("schedules"), list) else [],
    }
    _wol_file(data_dir).write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def evaluate_due_wol_schedules(
    data_dir: Path,
    topo: dict[str, Any],
    send_wol_fn: Callable[[str, str], list[str]],
    subnet_str: str,
) -> list[dict[str, Any]]:
    cfg = load_wol_config(data_dir)
    schedules = cfg.get("schedules") or []
    if not schedules:
        return []
    now = datetime.datetime.now().astimezone()
    hhmm = now.strftime("%H:%M")
    today = now.strftime("%Y-%m-%d")
    weekday = now.weekday()  # 0=Mon .. 6=Sun
    groups_by_id = {str(g.get("id") or ""): g for g in (cfg.get("groups") or [])}
    nodes_by_id = {str(n.get("id") or ""): n for n in (topo.get("nodes") or [])}
    fired: list[dict[str, Any]] = []
    changed = False

    for sch in schedules:
        if not sch.get("enabled"):
            continue
        if str(sch.get("timeHHMM") or "") != hhmm:
            continue
        if str(sch.get("lastRunDate") or "") == today:
            continue
        days = sch.get("days")
        if isinstance(days, list) and days and weekday not in [int(d) for d in days]:
            continue
        macs: list[str] = []
        if sch.get("mac"):
            macs.append(str(sch["mac"]).strip())
        grp = groups_by_id.get(str(sch.get("groupId") or ""))
        if grp:
            for m in (grp.get("macs") or []):
                if m and str(m) not in macs:
                    macs.append(str(m))
            for nid in (grp.get("nodeIds") or []):
                nd = nodes_by_id.get(str(nid))
                if nd:
                    for m in (nd.get("macs") or ([nd.get("mac")] if nd.get("mac") else [])):
                        if m and str(m) not in macs:
                            macs.append(str(m))
        sent = 0
        for m in macs:
            try:
                send_wol_fn(m, subnet_str)
                sent += 1
            except Exception:
                pass
        sch["lastRunDate"] = today
        changed = True
        fired.append({"id": sch.get("id"), "name": sch.get("name"), "sent": sent, "at": now.isoformat(timespec="seconds")})

    if changed:
        save_wol_config(data_dir, cfg)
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
    subnet_str = str((topo.get("meta") or {}).get("subnet") or req.service("wol_subnet_override") or "192.168.0.0/24")
    nodes_by_id = {str(n.get("id") or ""): n for n in (topo.get("nodes") or [])}
    macs: list[str] = []
    for m in (grp.get("macs") or []):
        if m and str(m) not in macs:
            macs.append(str(m))
    for nid in (grp.get("nodeIds") or []):
        nd = nodes_by_id.get(str(nid))
        if nd:
            for m in (nd.get("macs") or ([nd.get("mac")] if nd.get("mac") else [])):
                if m and str(m) not in macs:
                    macs.append(str(m))
    send_wol = req.service("send_wol")
    sent = 0
    for m in macs:
        try:
            send_wol(m, subnet_str)
            sent += 1
        except Exception:
            pass
    req.send(200, {"ok": True, "groupId": gid, "sent": sent, "macs": macs})


ROUTES = [
    ("GET",  "/api/v24/racks",                       _route_racks_get,  None),
    ("POST", "/api/v24/racks",                       _route_racks_post, None),
    ("GET",  "/api/v24/wol-automation",              _route_wol_get,    None),
    ("POST", "/api/v24/wol-automation",              _route_wol_post,   None),
    ("POST", "/api/v24/wol-automation/wake-group",   _route_wake_group, None),
]
