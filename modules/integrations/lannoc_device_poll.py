"""Saved vendor integrations & auto-polling (Proxmox, ZTE, Huawei, TP-Link, Netgear, Linksys, FortiGate)."""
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

from lannoc_common import number_between, now_iso as _now_iso, read_json as _read_json, write_json as _write_json
from lannoc_proxmox import fetch_proxmox_resources
from lannoc_router import error_answer
from lannoc_vendor_clients import dispatch_vendor_probe

# ---------------------------------------------------------------------------
# 1. Saved Vendor Integrations & Auto-Polling
# ---------------------------------------------------------------------------
def _mask_secret(val: str) -> str:
    s = str(val or "")
    if not s:
        return ""
    if len(s) <= 4:
        return "••••"
    return "••••" + s[-4:]


def get_vendor_configs(data_dir: Path, include_secrets: bool = False) -> list[dict[str, Any]]:
    rows = _read_json(data_dir / "vendor_configs.json", [])
    if not isinstance(rows, list):
        return []
    if include_secrets:
        return rows
    masked = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        item = dict(r)
        for sk in ("password", "apiToken", "tokenSecret"):
            if item.get(sk):
                item[f"{sk}Masked"] = _mask_secret(item[sk])
                item[sk] = ""
        masked.append(item)
    return masked


def save_vendor_configs(data_dir: Path, incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    existing = {str(x.get("id")): x for x in get_vendor_configs(data_dir, include_secrets=True) if isinstance(x, dict) and x.get("id")}
    cleaned: list[dict[str, Any]] = []
    for r in incoming or []:
        if not isinstance(r, dict):
            continue
        vid = str(r.get("id") or secrets.token_hex(4))
        prev = existing.get(vid, {})
        if any(str(prev.get(k) or "").strip().lower() != str(r.get(k) or "").strip().lower() for k in ("vendor", "host")):
            prev = {}  # the saved password belongs to the old address: it is not sent to another one
        entry = {
            "id": vid,
            "name": str(r.get("name") or r.get("vendor") or "Integration").strip(),
            "vendor": str(r.get("vendor") or "").strip().lower(),
            "host": str(r.get("host") or "").strip(),
            "port": int(number_between("port", r.get("port") or 0, 0, 65535)),
            "username": str(r.get("username") or "").strip(),
            "tokenId": str(r.get("tokenId") or "").strip(),
            "enabled": bool(r.get("enabled", True)),
            "verifyTls": r.get("verifyTls", prev.get("verifyTls")) is not False,
            "password": str(r.get("password") or "") or str(prev.get("password") or ""),
            "apiToken": str(r.get("apiToken") or "") or str(prev.get("apiToken") or ""),
            "tokenSecret": str(r.get("tokenSecret") or "") or str(prev.get("tokenSecret") or ""),
        }
        cleaned.append(entry)
    _write_json(data_dir / "vendor_configs.json", cleaned)
    return get_vendor_configs(data_dir, include_secrets=False)


_configs_lock = threading.Lock()


def add_vendor_config(data_dir: Path, config: dict[str, Any]) -> list[dict[str, Any]]:
    with _configs_lock:
        return save_vendor_configs(data_dir, [*get_vendor_configs(data_dir), {**config, "id": ""}])


def delete_vendor_config(data_dir: Path, config_id: str) -> list[dict[str, Any]]:
    with _configs_lock:
        return save_vendor_configs(data_dir, [c for c in get_vendor_configs(data_dir) if c.get("id") != config_id])


POLL_EVERY_SEC = 900
_poll_lock = threading.Lock()
_last_poll = 0.0


def _poll_one(cfg: dict[str, Any]) -> dict[str, Any]:
    vendor = cfg.get("vendor", "")
    row = {"id": cfg["id"], "name": cfg.get("name", vendor), "vendor": vendor, "host": cfg.get("host", ""), "polledAt": _now_iso()}
    try:
        if vendor == "proxmox":
            res = fetch_proxmox_resources(cfg.get("host", ""), cfg.get("tokenId", ""), cfg.get("tokenSecret", ""),
                                          cfg.get("port") or 8006, cfg.get("verifyTls") is not False)
        else:
            res = dispatch_vendor_probe(cfg)
        return {**row, **res}
    except Exception as exc:
        return {**row, **error_answer(exc, "vendor-poll")}


def _to_poll(data_dir: Path, saved: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The saved integrations, and the Proxmox connection of Settings unless the same host is among them."""
    rows = [c for c in get_vendor_configs(data_dir, include_secrets=True) if isinstance(c, dict) and c.get("id") and c.get("enabled", True)]
    pve = (saved or {}).get("proxmox")
    if isinstance(pve, dict) and pve.get("host") and pve.get("tokenSecret") and not any(c.get("vendor") == "proxmox" and c.get("host") == pve["host"] for c in rows):
        rows.append({**pve, "id": "settings-proxmox", "name": "Proxmox VE", "vendor": "proxmox", "verifyTls": pve.get("verifyTls", True)})
    return rows


def poll_all_vendor_configs(data_dir: Path, saved: dict[str, Any] | None = None) -> dict[str, Any]:
    global _last_poll
    with _poll_lock:  # the button and the timer never run side by side
        _last_poll = time.time()
        rows = _to_poll(data_dir, saved)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8, thread_name_prefix="vendor-poll") as pool:
            items = list(pool.map(_poll_one, rows))
        payload = {"updatedAt": _now_iso(), "items": items}
        _write_json(data_dir / "vendor_live.json", payload)
    return {"ok": True, **payload}


def poll_if_due(data_dir: Path, saved: dict[str, Any]) -> threading.Thread | None:
    """Called often: polls every 15 minutes, in its own thread so that a device that does not answer holds nothing up."""
    global _last_poll
    if time.time() - _last_poll < POLL_EVERY_SEC:
        return None
    if not _to_poll(data_dir, saved):
        if get_vendor_live_state(data_dir).get("items"):  # the last connection was removed: so is what it said
            _write_json(data_dir / "vendor_live.json", {"updatedAt": _now_iso(), "items": []})
        return None
    _last_poll = time.time()
    th = threading.Thread(target=poll_all_vendor_configs, args=(data_dir, saved), daemon=True, name="vendor-poll")
    th.start()
    return th


def get_vendor_live_state(data_dir: Path) -> dict[str, Any]:
    data = _read_json(data_dir / "vendor_live.json", {"updatedAt": None, "items": []})
    return {"ok": True, **(data if isinstance(data, dict) else {"items": []})}


# ── Routes (/api/noc: vendor API configs, live state, poll) ──

def _route_vendor_configs_get(req: Any) -> None:
    req.send(200, {"ok": True, "configs": get_vendor_configs(req.data_dir)})


def _route_vendor_configs_post(req: Any) -> None:
    body = req.body(allow_empty=True)
    if body.get("action") == "add":
        configs = add_vendor_config(req.data_dir, body.get("config") if isinstance(body.get("config"), dict) else {})
    elif body.get("action") == "delete":
        configs = delete_vendor_config(req.data_dir, str(body.get("id") or ""))
    else:
        with _configs_lock:
            configs = save_vendor_configs(req.data_dir, list(body.get("configs") or []))
    req.send(200, {"ok": True, "configs": configs})


def _route_vendor_live(req: Any) -> None:
    req.send(200, get_vendor_live_state(req.data_dir))


def _route_vendor_poll(req: Any) -> None:
    req.send(200, poll_all_vendor_configs(req.data_dir, req.settings()))


ROUTES = [
    ("GET",  "/api/noc/vendor-configs",  _route_vendor_configs_get,   None),
    ("GET",  "/api/noc/vendor-live",     _route_vendor_live,          None),
    ("POST", "/api/noc/vendor-configs",  _route_vendor_configs_post,  None),
    ("POST", "/api/noc/vendor-poll",     _route_vendor_poll,          None),
]
