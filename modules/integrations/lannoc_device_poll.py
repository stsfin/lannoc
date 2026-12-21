"""Saved vendor integrations & auto-polling (Proxmox, ZTE, Huawei, TP-Link, Netgear, Linksys, FortiGate).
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
from lannoc_proxmox import fetch_proxmox_resources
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
        entry = {
            "id": vid,
            "name": str(r.get("name") or r.get("vendor") or "Integration").strip(),
            "vendor": str(r.get("vendor") or "").strip().lower(),
            "host": str(r.get("host") or "").strip(),
            "port": int(r.get("port") or 0),
            "username": str(r.get("username") or "").strip(),
            "tokenId": str(r.get("tokenId") or "").strip(),
            "enabled": bool(r.get("enabled", True)),
            "password": str(r.get("password") or "") or str(prev.get("password") or ""),
            "apiToken": str(r.get("apiToken") or "") or str(prev.get("apiToken") or ""),
            "tokenSecret": str(r.get("tokenSecret") or "") or str(prev.get("tokenSecret") or ""),
        }
        cleaned.append(entry)
    _write_json(data_dir / "vendor_configs.json", cleaned)
    return get_vendor_configs(data_dir, include_secrets=False)


def poll_all_vendor_configs(data_dir: Path) -> dict[str, Any]:
    configs = get_vendor_configs(data_dir, include_secrets=True)
    results: dict[str, Any] = {}
    for cfg in configs:
        if not cfg.get("enabled", True):
            continue
        vid = cfg["id"]
        vendor = cfg.get("vendor", "")
        try:
            if vendor == "proxmox":
                res = fetch_proxmox_resources(
                    cfg.get("host", ""),
                    cfg.get("tokenId", ""),
                    cfg.get("tokenSecret", ""),
                    cfg.get("port") or 8006,
                )
            else:
                res = dispatch_vendor_probe(cfg)
            results[vid] = {
                "id": vid,
                "name": cfg.get("name", vendor),
                "vendor": vendor,
                "host": cfg.get("host", ""),
                "polledAt": _now_iso(),
                **res,
            }
        except Exception as exc:
            results[vid] = {"id": vid, "name": cfg.get("name", vendor), "vendor": vendor, "ok": False, "error": str(exc)}
    payload = {"updatedAt": _now_iso(), "items": list(results.values())}
    _write_json(data_dir / "vendor_live.json", payload)
    return {"ok": True, **payload}


def get_vendor_live_state(data_dir: Path) -> dict[str, Any]:
    data = _read_json(data_dir / "vendor_live.json", {"updatedAt": None, "items": []})
    return {"ok": True, **(data if isinstance(data, dict) else {"items": []})}


# ── Routes (/api/noc: vendor API configs, live state, poll) ──

def _route_vendor_configs_get(req: Any) -> None:
    req.send(200, {"ok": True, "configs": get_vendor_configs(req.data_dir)})


def _route_vendor_configs_post(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, {"ok": True, "configs": save_vendor_configs(req.data_dir, list(body.get("configs") or []))})


def _route_vendor_live(req: Any) -> None:
    req.send(200, get_vendor_live_state(req.data_dir))


def _route_vendor_poll(req: Any) -> None:
    req.send(200, poll_all_vendor_configs(req.data_dir))


ROUTES = [
    ("GET",  "/api/noc/vendor-configs",  _route_vendor_configs_get,   None),
    ("GET",  "/api/noc/vendor-live",     _route_vendor_live,          None),
    ("POST", "/api/noc/vendor-configs",  _route_vendor_configs_post,  None),
    ("POST", "/api/noc/vendor-poll",     _route_vendor_poll,          None),
]
