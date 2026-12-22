"""Wi-Fi spectrum radar, presence dashboard, and electricity spot price tracker.
Extracted from modules/map/lannoc_visibility.py.
"""
from __future__ import annotations

import datetime
import datetime as _dt
import hashlib
import html
import html as _html
import html as html_lib
import io
import json
import os
import platform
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
import uuid
import zipfile
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Optional

from lannoc_common import node_ips


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _resolve_secret(val: str) -> str:
    # One resolver for every provider and the Settings -> Secrets rules (lannoc_automation).
    from lannoc_automation import resolve_secret
    return resolve_secret(val)


def _mask_secret(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if s.startswith("${") and s.endswith("}"):  # a reference names a secret, it is not one
        return s
    if len(s) <= 6:
        return "••••••"
    return s[:3] + "••••" + s[-3:]


def _load_topology_nodes(topology_path: Path) -> List[Dict[str, Any]]:
    topo = _read_json(topology_path, {})
    return topo.get("nodes", []) if isinstance(topo, dict) else []




def _load_nodes(topology_path: Path) -> List[Dict[str, Any]]:
    topo = _read_json(topology_path, {})
    return topo.get("nodes", []) if isinstance(topo, dict) else []




def _popen_kwargs() -> dict[str, Any]:
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def _resolve_secret_cfg(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    from lannoc_automation import resolve_secret
    return resolve_secret(s)


def _mask(val: str) -> str:
    s = str(val or "")
    if not s:
        return ""
    if s.startswith("${"):
        return s
    return "••••••••" + s[-4:] if len(s) > 6 else "••••••"



# ── 1. Wi-Fi Channel Congestion & Neighbor AP Radar ──────────────────────────

def _scan_windows_wifi() -> list[dict[str, Any]]:
    netsh = shutil.which("netsh")
    if not netsh:
        return []
    try:
        cp = subprocess.run(
            [netsh, "wlan", "show", "networks", "mode=bssid"],
            capture_output=True, text=True, timeout=8, **_popen_kwargs(),
        )
        if cp.returncode != 0 or not cp.stdout:
            return []
    except Exception:
        return []
    aps: list[dict[str, Any]] = []
    cur_ssid = ""
    cur_auth = ""
    cur_bssid = ""
    cur_sig = 0
    cur_ch = 0
    cur_band = "2.4 GHz"
    for raw_line in cp.stdout.splitlines():
        line = raw_line.strip()
        m_ssid = re.match(r"^SSID\s+\d+\s*:\s*(.*)$", line, re.I)
        if m_ssid:
            cur_ssid = m_ssid.group(1).strip() or "(Hidden SSID)"
            cur_bssid = ""
            continue
        m_auth = re.match(r"^(?:Authentication|Todennus)\s*:\s*(.+)$", line, re.I)
        if m_auth:
            cur_auth = m_auth.group(1).strip()
            continue
        m_bssid = re.match(r"^BSSID\s+\d+\s*:\s*([0-9a-f:]{17})$", line, re.I)
        if m_bssid:
            if cur_bssid and cur_ch:
                aps.append({"ssid": cur_ssid, "bssid": cur_bssid, "channel": cur_ch, "band": cur_band, "signalPct": cur_sig, "security": cur_auth})
            cur_bssid = m_bssid.group(1).lower()
            cur_sig = 0
            cur_ch = 0
            cur_band = "2.4 GHz"
            continue
        m_sig = re.match(r"^(?:Signal|Signaali)\s*:\s*(\d+)%", line, re.I)
        if m_sig:
            cur_sig = int(m_sig.group(1))
            continue
        m_ch = re.match(r"^(?:Channel|Kanava)\s*:\s*(\d+)", line, re.I)
        if m_ch:
            cur_ch = int(m_ch.group(1))
            cur_band = "2.4 GHz" if cur_ch <= 14 else ("6 GHz" if cur_ch > 177 else "5 GHz")
            continue
        m_band = re.match(r"^(?:Band|Kaista)\s*:\s*(.+)$", line, re.I)
        if m_band:
            btxt = m_band.group(1)
            if "6" in btxt:
                cur_band = "6 GHz"
            elif "5" in btxt:
                cur_band = "5 GHz"
            else:
                cur_band = "2.4 GHz"
    if cur_bssid and cur_ch:
        aps.append({"ssid": cur_ssid, "bssid": cur_bssid, "channel": cur_ch, "band": cur_band, "signalPct": cur_sig, "security": cur_auth})
    return aps


def _scan_linux_wifi() -> list[dict[str, Any]]:
    nmcli = shutil.which("nmcli")
    if not nmcli:
        return []
    try:
        cp = subprocess.run(
            [nmcli, "-t", "-f", "SSID,BSSID,CHAN,SIGNAL,SECURITY", "dev", "wifi", "list"],
            capture_output=True, text=True, timeout=8,
        )
        if cp.returncode != 0 or not cp.stdout:
            return []
    except Exception:
        return []
    aps: list[dict[str, Any]] = []
    for line in cp.stdout.splitlines():
        parts = re.split(r"(?<!\\):", line)
        if len(parts) < 5:
            continue
        ssid = parts[0].replace("\\:", ":") or "(Hidden SSID)"
        bssid = parts[1].replace("\\:", ":").lower()
        ch = int(parts[2] or 0) if parts[2].isdigit() else 0
        sig = int(parts[3] or 0) if parts[3].isdigit() else 0
        sec = parts[4]
        if ch:
            band = "2.4 GHz" if ch <= 14 else ("6 GHz" if ch > 177 else "5 GHz")
            aps.append({"ssid": ssid, "bssid": bssid, "channel": ch, "band": band, "signalPct": sig, "security": sec})
    return aps


def _rssi_to_pct(rssi: Any) -> int:
    try:
        v = float(rssi)
    except Exception:
        return 60
    if 0 <= v <= 100:
        return int(round(v))
    return max(5, min(100, int(round((v + 100.0) * 100.0 / 65.0))))


def _scan_unifi_wifi(saved: dict[str, Any]) -> list[dict[str, Any]]:
    """Pull neighboring & managed AP channels from Ubiquiti UniFi Controller (stat/rogueap)."""
    uni = (saved or {}).get("unifi") or (saved or {}).get("router") or {}
    if not isinstance(uni, dict):
        return []
    rtype = str(uni.get("type") or uni.get("provider") or "").lower()
    host = str(uni.get("host") or uni.get("url") or "").strip().rstrip("/")
    if not host or ("unifi" not in rtype and not (saved or {}).get("unifi")):
        return []
    if not host.startswith(("http://", "https://")):
        host = f"https://{host}"
    site = str(uni.get("site") or "default").strip() or "default"
    user = str(uni.get("user") or uni.get("username") or "").strip()
    pw = _resolve_secret_cfg(str(uni.get("password") or uni.get("pass") or ""))
    api_key = _resolve_secret_cfg(str(uni.get("apiKey") or ""))
    ctx = ssl._create_unverified_context()
    aps: list[dict[str, Any]] = []
    try:
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(),
            urllib.request.HTTPSHandler(context=ctx),
        )
        headers: dict[str, str] = {"Accept": "application/json"}
        if api_key:
            headers["X-API-KEY"] = api_key
        elif user and pw:
            login_body = json.dumps({"username": user, "password": pw}).encode("utf-8")
            for lp in (f"{host}/api/auth/login", f"{host}/api/login"):
                try:
                    req = urllib.request.Request(lp, data=login_body, headers={"Content-Type": "application/json"}, method="POST")
                    with opener.open(req, timeout=5) as r:
                        if r.status < 300:
                            break
                except Exception:
                    continue
        for prefix in (f"{host}/proxy/network/api/s/{site}", f"{host}/api/s/{site}"):
            try:
                req = urllib.request.Request(f"{prefix}/stat/rogueap", headers=headers)
                with opener.open(req, timeout=6) as r:
                    jd = json.loads(r.read().decode("utf-8", "ignore"))
                for row in (jd.get("data") or [])[:60]:
                    ch = int(row.get("channel") or 0)
                    if ch <= 0:
                        continue
                    band = "2.4 GHz" if ch <= 14 else ("6 GHz" if ch > 177 else "5 GHz")
                    aps.append({
                        "ssid": str(row.get("essid") or "(Hidden SSID)")[:48],
                        "bssid": str(row.get("bssid") or "").lower(),
                        "channel": ch,
                        "band": band,
                        "signalPct": _rssi_to_pct(row.get("rssi") or row.get("signal") or -65),
                        "security": str(row.get("security") or "WPA2"),
                        "source": "unifi",
                    })
                if aps:
                    break
            except Exception:
                continue
    except Exception:
        return []
    return aps


def _scan_topology_router_wifi(topology: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Extract live Wi-Fi AP/router radio channels from polled ASUSWRT/AiMesh, UniFi, Nebula, Aruba, Omada telemetry."""
    if not isinstance(topology, dict):
        return []
    aps: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()

    def _add(ssid: str, bssid: str, ch: Any, sig: Any = 78, sec: str = "WPA2/3") -> None:
        try:
            chn = int(re.match(r"(\d+)", str(ch).strip()).group(1))
        except Exception:
            return
        if chn <= 0 or chn > 233:
            return
        key = (bssid.lower() or ssid.lower(), chn)
        if key in seen:
            return
        seen.add(key)
        band = "2.4 GHz" if chn <= 14 else ("6 GHz" if chn > 177 else "5 GHz")
        aps.append({
            "ssid": ssid[:48],
            "bssid": bssid.lower(),
            "channel": chn,
            "band": band,
            "signalPct": _rssi_to_pct(sig),
            "security": sec,
            "source": "router_ap",
        })

    for n in (topology.get("nodes") or []):
        if not isinstance(n, dict):
            continue
        lbl = str(n.get("label") or n.get("id") or "AP")
        mac = str(n.get("mac") or (n.get("macs") or [""])[0] or "")
        m = n.get("metrics") if isinstance(n.get("metrics"), dict) else {}
        for ck in ("channel", "wifiChannel", "ch24", "ch5", "ch6", "channel24", "channel5", "channel6", "radio_2g_ch", "radio_5g_ch", "radio_6g_ch"):
            if m.get(ck):
                _add(str(m.get("ssid") or lbl), mac, m.get(ck), m.get("rssi") or m.get("signal") or 80)
            if n.get(ck):
                _add(str(n.get("ssid") or lbl), mac, n.get(ck), n.get("rssi") or 80)
        radios = m.get("radios") or m.get("wifiRadios") or n.get("radios") or []
        if isinstance(radios, list):
            for rd in radios:
                if isinstance(rd, dict) and rd.get("channel"):
                    _add(str(rd.get("ssid") or lbl), str(rd.get("bssid") or mac), rd.get("channel"), rd.get("rssi") or rd.get("signal") or 82)
        elif isinstance(radios, dict):
            for bname, rd in radios.items():
                if isinstance(rd, dict) and rd.get("channel"):
                    _add(str(rd.get("ssid") or f"{lbl} ({bname})"), str(rd.get("bssid") or mac), rd.get("channel"), rd.get("rssi") or 82)
        w = m.get("wifi") or n.get("wifi")
        if isinstance(w, dict):
            for bname, rd in w.items():
                if isinstance(rd, dict) and rd.get("channel"):
                    _add(str(rd.get("ssid") or f"{lbl} ({bname})"), str(rd.get("bssid") or mac), rd.get("channel"), rd.get("rssi") or 82)

    top_radio = topology.get("radio") or topology.get("wifi") or {}
    if isinstance(top_radio, dict):
        for k, v in top_radio.items():
            if isinstance(v, dict) and v.get("channel"):
                _add(str(v.get("ssid") or k), str(v.get("bssid") or ""), v.get("channel"), v.get("rssi") or 85)
    return aps


def scan_wifi_radar(saved: dict[str, Any], topology: dict[str, Any] | None = None) -> dict[str, Any]:
    sources: list[str] = []
    aps = _scan_windows_wifi() if os.name == "nt" else _scan_linux_wifi()
    if aps:
        sources.append("host_nic")

    uni_aps = _scan_unifi_wifi(saved or {})
    if uni_aps:
        aps = aps + uni_aps
        sources.append("unifi")

    topo_aps = _scan_topology_router_wifi(topology)
    if topo_aps:
        existing_keys = {(str(a.get("bssid") or a.get("ssid") or "").lower(), int(a.get("channel") or 0)) for a in aps}
        added_topo = [a for a in topo_aps if (str(a.get("bssid") or a.get("ssid") or "").lower(), int(a.get("channel") or 0)) not in existing_keys]
        if added_topo:
            aps = aps + added_topo
            sources.append("router_ap")

    manual = (saved or {}).get("v49WifiManual")
    if isinstance(manual, list) and manual:
        aps = aps + manual
        sources.append("manual")

    source = "+".join(sources) if sources else "no_wifi_nic"

    # Congestion calculation for 2.4 GHz (channels 1-13, overlap radius ±2)
    ch24_scores: dict[int, float] = {ch: 0.0 for ch in range(1, 14)}
    ch5_scores: dict[int, float] = {ch: 0.0 for ch in (36, 40, 44, 48, 52, 56, 60, 64, 100, 104, 108, 112, 116, 120, 124, 128, 132, 136, 140, 149, 153, 157, 161, 165)}
    for ap in aps:
        ch = int(ap.get("channel") or 0)
        weight = max(0.15, float(ap.get("signalPct") or 50) / 100.0)
        if 1 <= ch <= 13:
            for c in range(max(1, ch - 2), min(13, ch + 2) + 1):
                decay = 1.0 if c == ch else (0.6 if abs(c - ch) == 1 else 0.3)
                ch24_scores[c] = round(ch24_scores[c] + weight * decay * 100.0, 1)
        elif ch in ch5_scores:
            ch5_scores[ch] = round(ch5_scores[ch] + weight * 100.0, 1)

    best24 = min((1, 6, 11), key=lambda c: ch24_scores.get(c, 0.0))
    best5 = min((36, 40, 44, 48, 149, 153, 157, 161), key=lambda c: ch5_scores.get(c, 0.0))

    return {
        "ok": True,
        "source": source,
        "apCount": len(aps),
        "aps": sorted(aps, key=lambda x: -int(x.get("signalPct") or 0))[:60],
        "channels24": [{"ch": c, "score": ch24_scores[c]} for c in range(1, 14)],
        "channels5": [{"ch": c, "score": ch5_scores[c]} for c in sorted(ch5_scores)],
        "bestChannel24": best24,
        "bestChannel5": best5,
        "scannedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


# ── 2. Family / Presence & Screen-Time Dashboard ─────────────────────────────

def _presence_log_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v49_presence_log.json"


def _load_presence_state(data_dir: Path) -> dict[str, Any]:
    p = _presence_log_path(data_dir)
    if not p.is_file():
        return {"lastState": {}, "minutesToday": {}, "day": time.strftime("%Y-%m-%d"), "events": []}
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(j, dict):
            return j
    except Exception:
        pass
    return {"lastState": {}, "minutesToday": {}, "day": time.strftime("%Y-%m-%d"), "events": []}


def _save_presence_state(data_dir: Path, st: dict[str, Any]) -> None:
    st["events"] = (st.get("events") or [])[:120]
    _presence_log_path(data_dir).write_text(json.dumps(st, indent=2), encoding="utf-8")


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


def get_presence_dashboard(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    members = (saved or {}).get("v49PresenceMembers")
    if not isinstance(members, list):
        members = []
    nodes = (topology or {}).get("nodes") or []
    online_ips = {ip.lower() for n in nodes if n.get("online") is True or str(n.get("status") or "").lower() == "online" for ip in node_ips(n)}
    online_macs = {str(n.get("mac") or "").strip().lower() for n in nodes if n.get("online") is True or str(n.get("status") or "").lower() == "online"}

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
        mac = str(m.get("mac") or "").strip().lower()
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
                _fire_webhook_best_effort(str(m.get("haWebhookUrl")), ev)
        st.setdefault("lastState", {})[mid] = is_home
        if is_home and not m.get("paused"):
            st.setdefault("minutesToday", {})[mid] = round(float(st.get("minutesToday", {}).get(mid, 0.0)) + delta_min, 1)
        result_members.append({
            **m,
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
        item = {
            "id": mid,
            "name": str(body.get("name") or "Member").strip()[:48],
            "device": str(body.get("device") or "Phone").strip()[:48],
            "ip": str(body.get("ip") or "").strip(),
            "mac": str(body.get("mac") or "").strip().lower(),
            "haWebhookUrl": str(body.get("haWebhookUrl") or "").strip(),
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
    return {"ok": True, "member": target}


# ── 3. Real-Time Electricity Spot-Price Rack Cost Tracker ────────────────────

_SPOT_CACHE: dict[str, Any] = {"ts": 0.0, "region": "", "hours": []}


def get_spot_price_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v49SpotPrice")
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "provider": str(cfg.get("provider") or "spot_hinta"),
        "region": str(cfg.get("region") or "FI"),
        "marginCents": float(cfg.get("marginCents") if cfg.get("marginCents") is not None else 0.5),
        "transferCents": float(cfg.get("transferCents") if cfg.get("transferCents") is not None else 6.5),
        "spikeThresholdCents": float(cfg.get("spikeThresholdCents") if cfg.get("spikeThresholdCents") is not None else 25.0),
        "spikeFlowId": str(cfg.get("spikeFlowId") or ""),
        "apiTokenMasked": _mask(str(cfg.get("apiToken") or "")),
    }


def save_spot_price_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v49SpotPrice")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    cfg["enabled"] = bool(body.get("enabled", cfg.get("enabled", True)))
    cfg["provider"] = str(body.get("provider") or cfg.get("provider") or "spot_hinta")
    cfg["region"] = str(body.get("region") or cfg.get("region") or "FI").upper()[:6]
    if "marginCents" in body:
        cfg["marginCents"] = float(body.get("marginCents") or 0.0)
    if "transferCents" in body:
        cfg["transferCents"] = float(body.get("transferCents") or 0.0)
    if "spikeThresholdCents" in body:
        cfg["spikeThresholdCents"] = float(body.get("spikeThresholdCents") or 25.0)
    if "spikeFlowId" in body:
        cfg["spikeFlowId"] = str(body.get("spikeFlowId") or "").strip()
    new_tok = str(body.get("apiToken") or "").strip()
    if new_tok and not new_tok.startswith("••"):
        cfg["apiToken"] = new_tok
    saved["v49SpotPrice"] = cfg
    _SPOT_CACHE["ts"] = 0.0
    return get_spot_price_config(saved)


def _fetch_spot_hinta_hours(region: str) -> list[dict[str, Any]]:
    now = time.time()
    if _SPOT_CACHE["hours"] and _SPOT_CACHE["region"] == region and (now - _SPOT_CACHE["ts"]) < 1800:
        return _SPOT_CACHE["hours"]
    url = f"https://api.spot-hinta.fi/Today?region={region}"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "LAN-NOC/4.9"})
    with urllib.request.urlopen(req, timeout=6) as resp:
        raw = json.loads(resp.read().decode("utf-8", errors="replace"))
    hours: list[dict[str, Any]] = []
    if isinstance(raw, list):
        for item in raw:
            dt_str = str(item.get("DateTime") or "")
            m = re.search(r"T(\d{2}):", dt_str)
            hr = int(m.group(1)) if m else len(hours)
            eur_kwh = float(item.get("PriceWithTax") or item.get("PriceNoTax") or 0.0)
            hours.append({"hour": hr, "centsKwh": round(eur_kwh * 100.0, 2)})
    if hours:
        _SPOT_CACHE.update({"ts": now, "region": region, "hours": hours})
    return hours


def get_spot_price_summary(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    cfg = get_spot_price_config(saved)
    extra_cents = cfg["marginCents"] + cfg["transferCents"]
    hours: list[dict[str, Any]] = []
    source = "spot-hinta.fi"
    try:
        hours = _fetch_spot_hinta_hours(cfg["region"])
    except Exception:
        source = "offline_fallback"
        base_rate = float(((saved or {}).get("v41PowerCfg") or {}).get("rateEurKwh") or 0.15) * 100.0
        hours = [{"hour": h, "centsKwh": round(base_rate, 2)} for h in range(24)]

    cur_hour = _dt.datetime.now().hour
    cur_item = next((x for x in hours if x["hour"] == cur_hour), hours[0] if hours else {"hour": cur_hour, "centsKwh": 15.0})
    cur_spot = float(cur_item["centsKwh"])
    cur_total_cents = round(cur_spot + extra_cents, 2)
    avg_total_cents = round((sum(x["centsKwh"] for x in hours) / max(1, len(hours))) + extra_cents, 2)

    total_watts = 0.0
    try:
        from lannoc_automation import build_power_cost_summary
        cabs = None
        rp = Path(data_dir) / "rack_cabinets.json"
        if rp.is_file():
            rj = json.loads(rp.read_text(encoding="utf-8"))
            cabs = rj.get("cabinets") if isinstance(rj, dict) else (rj if isinstance(rj, list) else None)
        pc = build_power_cost_summary(saved, topology, cabinets=cabs)
        total_watts = float(pc.get("totalWatts") or 0.0)
    except Exception:
        pass

    kw = total_watts / 1000.0
    eur_per_hour = round(kw * (cur_total_cents / 100.0), 4)
    eur_today = round(kw * sum((x["centsKwh"] + extra_cents) / 100.0 for x in hours), 2)
    eur_month_est = round(kw * 24.0 * 30.0 * (avg_total_cents / 100.0), 2)
    is_spike = cur_total_cents >= cfg["spikeThresholdCents"]

    return {
        "ok": True,
        "source": source,
        "config": cfg,
        "currentHour": cur_hour,
        "currentSpotCents": cur_spot,
        "currentTotalCents": cur_total_cents,
        "avgTotalCents": avg_total_cents,
        "isSpike": is_spike,
        "totalWatts": round(total_watts, 1),
        "eurPerHour": eur_per_hour,
        "eurToday": eur_today,
        "eurMonthEst": eur_month_est,
        "hours": [{"hour": x["hour"], "spotCents": x["centsKwh"], "totalCents": round(x["centsKwh"] + extra_cents, 2)} for x in hours],
    }


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v49_wifi_radar(req: Any) -> None:
    req.send(200, scan_wifi_radar(req.settings(), topology=req.topology()))


def route_v49_presence_get(req: Any) -> None:
    req.send(200, get_presence_dashboard(req.settings(), req.topology(), req.data_dir))


def route_v49_presence_members(req: Any) -> None:
    body = req.body()
    members = req.update_settings(lambda cur: save_presence_member(cur, body))
    req.send(200, {"ok": True, "members": members})


def route_v49_presence_pause(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(
        lambda cur: toggle_presence_pause(cur, str(body.get("id") or ""), bool(body.get("paused", False)))
    ))


def route_v49_spot_price(req: Any) -> None:
    req.send(200, get_spot_price_summary(req.settings(), req.topology(), req.data_dir))


def route_v49_spot_config_get(req: Any) -> None:
    req.send(200, get_spot_price_config(req.settings()))


def route_v49_spot_config_save(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(lambda cur: save_spot_price_config(cur, body)))


ROUTES = [
    ("GET", "/api/v49/wifi-radar", route_v49_wifi_radar, "map"),
    ("GET", "/api/v49/presence", route_v49_presence_get, "iot"),
    ("POST", "/api/v49/presence/members", route_v49_presence_members, "iot"),
    ("POST", "/api/v49/presence/pause", route_v49_presence_pause, "iot"),
    ("GET", "/api/v49/spot-price", route_v49_spot_price, "iot"),
    ("GET", "/api/v49/spot-price/config", route_v49_spot_config_get, "iot"),
    ("POST", "/api/v49/spot-price/config", route_v49_spot_config_save, "iot"),
]

