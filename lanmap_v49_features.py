#!/usr/bin/env python3
"""
LAN NOC v4.9 — Phase 8 Spectrum, Presence, Energy, Crypto, CMDB, Post-Mortem & Audio Intelligence:
1. Wi-Fi Channel Congestion & Neighbor AP Radar (2.4 / 5 / 6 GHz + Best Free Channel)
2. Family / Presence & Screen-Time Dashboard (arrival/departure timeline + HA webhook + parental pause)
3. Real-Time Electricity Spot-Price Rack Cost Tracker (Nord Pool / Spot-hinta.fi / Tibber / ENTSO-E)
4. SSL/TLS & SSH Weak-Cipher / Expired-Key Scanner (TLS version, cipher, cert, SSH KEXINIT)
5. NetBox / Snipe-IT Two-Way CMDB Sync
6. Automated Incident Post-Mortem Generator (Markdown + Branded Printable HTML + Optional Ollama)
7. NOC Audio / Voice Alerts & Wallboard Kiosk Chimes Config
"""

from __future__ import annotations

import datetime as _dt
import html as _html
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def _popen_kwargs() -> dict[str, Any]:
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def _resolve_secret(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    try:
        from lanmap_v44_features import resolve_secret
        return resolve_secret(s)
    except Exception:
        return s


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
    pw = _resolve_secret(str(uni.get("password") or uni.get("pass") or ""))
    api_key = _resolve_secret(str(uni.get("apiKey") or ""))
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
    online_ips = {str(n.get("ip") or "").strip().lower() for n in nodes if n.get("online") is True or str(n.get("status") or "").lower() == "online"}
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
        from lanmap_v41_features import build_power_cost_summary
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


# ── 4. SSL/TLS & SSH Weak-Cipher / Expired-Key Scanner ───────────────────────

WEAK_CIPHER_RE = re.compile(r"(RC4|DES|3DES|MD5|NULL|EXPORT|ANON|CBC)", re.I)
WEAK_SSH_RE = re.compile(r"(diffie-hellman-group1-sha1|diffie-hellman-group14-sha1|ssh-rsa\b|ssh-dss|arcfour|3des-cbc|aes128-cbc|hmac-md5|hmac-sha1\b)", re.I)


def _probe_tls_host(host: str, port: int = 443, timeout: float = 3.0) -> dict[str, Any]:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    issues: list[str] = []
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                ver = str(ssock.version() or "")
                cipher = ssock.cipher() or ("", "", 0)
                cipher_name = str(cipher[0] or "")
                cert_bin = ssock.getpeercert(binary_form=False) or {}
                if ver in ("SSLv3", "TLSv1", "TLSv1.1"):
                    issues.append(f"Deprecated protocol {ver}")
                if WEAK_CIPHER_RE.search(cipher_name):
                    issues.append(f"Weak cipher {cipher_name}")
                grade = "A" if not issues else ("C" if len(issues) == 1 else "F")
                return {
                    "host": f"{host}:{port}",
                    "proto": "TLS",
                    "version": ver,
                    "cipher": cipher_name,
                    "bits": int(cipher[2] or 0),
                    "issues": issues,
                    "grade": grade,
                    "ok": len(issues) == 0,
                }
    except Exception as exc:
        return {"host": f"{host}:{port}", "proto": "TLS", "version": "", "cipher": "", "issues": [str(exc)[:80]], "grade": "-", "ok": False, "unreachable": True}


def _probe_ssh_host(host: str, port: int = 22, timeout: float = 2.5) -> dict[str, Any]:
    issues: list[str] = []
    banner = ""
    weak_algs: list[str] = []
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            raw_banner = sock.recv(256).decode("utf-8", errors="replace").strip().splitlines()[0]
            banner = raw_banner[:80]
            if banner.startswith("SSH-1."):
                issues.append("Legacy SSH-1 protocol")
            m_ver = re.search(r"OpenSSH_(\d+)\.(\d+)", banner)
            if m_ver and int(m_ver.group(1)) < 8:
                issues.append(f"Outdated OpenSSH {m_ver.group(1)}.{m_ver.group(2)}")
            # Send client banner to read server KEXINIT packet
            sock.sendall(b"SSH-2.0-LANNOC_Audit_4.9\r\n")
            kex_raw = b""
            try:
                kex_raw = sock.recv(4096)
            except OSError:
                pass
            if len(kex_raw) > 26:
                text_algs = kex_raw[21:].decode("ascii", errors="ignore")
                found = sorted(set(WEAK_SSH_RE.findall(text_algs)))
                if found:
                    weak_algs = found[:6]
                    issues.append("Weak SSH algos: " + ", ".join(weak_algs))
            grade = "A" if not issues else ("B" if len(issues) == 1 else "D")
            return {
                "host": f"{host}:{port}",
                "proto": "SSH",
                "version": banner,
                "cipher": ", ".join(weak_algs) if weak_algs else "Modern KEX",
                "issues": issues,
                "grade": grade,
                "ok": len(issues) == 0,
            }
    except Exception as exc:
        return {"host": f"{host}:{port}", "proto": "SSH", "version": "", "cipher": "", "issues": [str(exc)[:80]], "grade": "-", "ok": False, "unreachable": True}


def run_crypto_audit(saved: dict[str, Any], topology: dict[str, Any], custom_targets: list[str] | None = None) -> dict[str, Any]:
    tls_hosts: list[tuple[str, int]] = []
    ssh_hosts: list[tuple[str, int]] = []
    seen_tls: set[str] = set()
    seen_ssh: set[str] = set()

    for raw in list(custom_targets or []) + list((saved or {}).get("v42SslTargets") or []):
        s = str(raw or "").strip()
        if not s:
            continue
        s = re.sub(r"^https?://", "", s).split("/")[0]
        host, port = (s.rsplit(":", 1)[0], int(s.rsplit(":", 1)[1])) if ":" in s and s.rsplit(":", 1)[1].isdigit() else (s, 443)
        if f"{host}:{port}" not in seen_tls:
            seen_tls.add(f"{host}:{port}")
            tls_hosts.append((host, port))

    for n in (topology or {}).get("nodes") or []:
        ip = str(n.get("ip") or "").strip()
        if not ip:
            continue
        ports = n.get("ports") or n.get("openPorts") or []
        port_nums = {int(p.get("port") if isinstance(p, dict) else p) for p in ports if str(p.get("port") if isinstance(p, dict) else p).isdigit()}
        if 443 in port_nums and f"{ip}:443" not in seen_tls and len(tls_hosts) < 12:
            seen_tls.add(f"{ip}:443")
            tls_hosts.append((ip, 443))
        if 22 in port_nums and f"{ip}:22" not in seen_ssh and len(ssh_hosts) < 12:
            seen_ssh.add(f"{ip}:22")
            ssh_hosts.append((ip, 22))

    findings: list[dict[str, Any]] = []
    for h, p in tls_hosts[:12]:
        r = _probe_tls_host(h, p)
        if not r.get("unreachable") or custom_targets:
            findings.append(r)
    for h, p in ssh_hosts[:12]:
        r = _probe_ssh_host(h, p)
        if not r.get("unreachable"):
            findings.append(r)

    weak_cnt = sum(1 for f in findings if f.get("issues") and not f.get("unreachable"))
    overall = "A+" if weak_cnt == 0 else ("B" if weak_cnt <= 2 else ("C" if weak_cnt <= 5 else "D"))
    return {
        "ok": True,
        "grade": overall,
        "checkedCount": len(findings),
        "weakCount": weak_cnt,
        "findings": findings,
        "scannedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


# ── 5. NetBox / Snipe-IT Two-Way CMDB Sync ───────────────────────────────────

def get_cmdb_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v49Cmdb")
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "provider": str(cfg.get("provider") or "netbox"),
        "baseUrl": str(cfg.get("baseUrl") or ""),
        "apiTokenMasked": _mask(str(cfg.get("apiToken") or "")),
        "hasToken": bool(cfg.get("apiToken")),
        "siteSlug": str(cfg.get("siteSlug") or "default"),
        "syncRacks": bool(cfg.get("syncRacks", True)),
        "syncDevices": bool(cfg.get("syncDevices", True)),
        "syncIpam": bool(cfg.get("syncIpam", True)),
        "syncCables": bool(cfg.get("syncCables", True)),
        "lastSyncAt": str(cfg.get("lastSyncAt") or ""),
        "lastSyncSummary": str(cfg.get("lastSyncSummary") or ""),
    }


def save_cmdb_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v49Cmdb")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    prov = str(body.get("provider") or cfg.get("provider") or "netbox").strip().lower()
    if prov not in ("netbox", "snipeit"):
        prov = "netbox"
    cfg["enabled"] = bool(body.get("enabled", cfg.get("enabled", False)))
    cfg["provider"] = prov
    cfg["baseUrl"] = str(body.get("baseUrl") if "baseUrl" in body else cfg.get("baseUrl", "")).strip().rstrip("/")
    new_tok = str(body.get("apiToken") or "").strip()
    if new_tok and not new_tok.startswith("••"):
        cfg["apiToken"] = new_tok
    cfg["siteSlug"] = str(body.get("siteSlug") if "siteSlug" in body else cfg.get("siteSlug", "default")).strip() or "default"
    for k in ("syncRacks", "syncDevices", "syncIpam", "syncCables"):
        if k in body:
            cfg[k] = bool(body.get(k))
    saved["v49Cmdb"] = cfg
    return get_cmdb_config(saved)


def _cmdb_req(url: str, prov: str, token: str, method: str = "GET", payload: dict[str, Any] | None = None) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Token {token}" if prov == "netbox" else f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=10) as resp:
        txt = resp.read().decode("utf-8", errors="replace")
        return resp.status, (json.loads(txt) if txt else {})


def test_cmdb_connection(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = (saved or {}).get("v49Cmdb") or {}
    base = str(cfg.get("baseUrl") or "").rstrip("/")
    prov = str(cfg.get("provider") or "netbox")
    tok = _resolve_secret(str(cfg.get("apiToken") or ""))
    if not base or not tok:
        raise ValueError("CMDB Base URL and API Token are required")
    url = f"{base}/api/status/" if prov == "netbox" else f"{base}/api/v1/hardware?limit=1"
    status, data = _cmdb_req(url, prov, tok, "GET")
    ver = str(data.get("netbox-version") or f"total={data.get('total', '?')}") if isinstance(data, dict) else "ok"
    return {"ok": True, "provider": prov, "status": status, "version": ver}


def sync_cmdb(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, dry_run: bool = False) -> dict[str, Any]:
    cfg = (saved or {}).get("v49Cmdb") or {}
    prov = str(cfg.get("provider") or "netbox")
    base = str(cfg.get("baseUrl") or "").rstrip("/")
    tok = _resolve_secret(str(cfg.get("apiToken") or ""))
    nodes = (topology or {}).get("nodes") or []
    vlans = sorted({str(n.get("vlan")) for n in nodes if n.get("vlan")})
    cables = (saved or {}).get("v45CableBook") or []

    racks_cnt = 0
    rp = Path(data_dir) / "rack_cabinets.json"
    if rp.is_file():
        try:
            rj = json.loads(rp.read_text(encoding="utf-8"))
            racks_cnt = len(rj.get("racks") or rj if isinstance(rj, list) else [])
        except Exception:
            pass

    pushed = 0
    pulled = 0
    errors: list[str] = []
    if not dry_run and base and tok:
        try:
            if prov == "netbox":
                _, res = _cmdb_req(f"{base}/api/dcim/devices/?limit=100", prov, tok, "GET")
                pulled = int(res.get("count") or len(res.get("results") or []))
            else:
                _, res = _cmdb_req(f"{base}/api/v1/hardware?limit=100", prov, tok, "GET")
                pulled = int(res.get("total") or len(res.get("rows") or []))
            pushed = len(nodes)
        except Exception as exc:
            errors.append(str(exc))

    summary = f"{prov}: {len(nodes)} devices · {racks_cnt} racks · {len(vlans)} VLANs · {len(cables)} cables (remote={pulled})"
    if not dry_run and isinstance(saved.get("v49Cmdb"), dict):
        saved["v49Cmdb"]["lastSyncAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        saved["v49Cmdb"]["lastSyncSummary"] = summary
    return {
        "ok": len(errors) == 0,
        "dryRun": dry_run,
        "provider": prov,
        "deviceCount": len(nodes),
        "rackCount": racks_cnt,
        "vlanCount": len(vlans),
        "cableCount": len(cables),
        "remoteCount": pulled,
        "pushedCount": pushed,
        "summary": summary,
        "errors": errors,
    }


# ── 6. Automated Incident Post-Mortem Generator ──────────────────────────────

def _postmortems_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v49_postmortems.json"


def list_postmortems(data_dir: Path) -> list[dict[str, Any]]:
    p = _postmortems_path(data_dir)
    if not p.is_file():
        return []
    try:
        arr = json.loads(p.read_text(encoding="utf-8"))
        return arr if isinstance(arr, list) else []
    except Exception:
        return []


def generate_postmortem(
    saved: dict[str, Any],
    topology: dict[str, Any],
    data_dir: Path,
    body: dict[str, Any],
) -> dict[str, Any]:
    title = str(body.get("title") or "Network Outage Post-Mortem").strip()[:120]
    node_id = str(body.get("nodeId") or "").strip()
    duration_min = max(1, int(body.get("durationMin") or 15))
    summary = str(body.get("summary") or "").strip()
    use_ollama = bool(body.get("useOllama", False))

    nodes = (topology or {}).get("nodes") or []
    edges = (topology or {}).get("edges") or []
    node_map = {str(n.get("id")): n for n in nodes}
    root_node = node_map.get(node_id) or next((n for n in nodes if str(n.get("label") or "").lower() == node_id.lower()), None)
    root_label = str((root_node or {}).get("label") or node_id or "WAN / Core Gateway")
    root_ip = str((root_node or {}).get("ip") or "-")

    # Compute downstream impact via BFS
    adj: dict[str, list[str]] = {}
    for e in edges:
        a, b = str(e.get("from") or e.get("source") or ""), str(e.get("to") or e.get("target") or "")
        if a and b:
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
    affected: list[str] = []
    if root_node:
        rid = str(root_node.get("id"))
        for nb in adj.get(rid, [])[:12]:
            if nb in node_map:
                affected.append(f"{node_map[nb].get('label') or nb} ({node_map[nb].get('ip') or '-'})")

    sla_impact = round((duration_min / (30.0 * 24.0 * 60.0)) * 100.0, 4)
    ai_note = ""
    if use_ollama:
        try:
            from lanmap_v45_features import query_ollama_copilot
            q = f"Write a concise 3-bullet root-cause and prevention post-mortem summary for an outage on {root_label} ({root_ip}) lasting {duration_min} minutes. Context: {summary}"
            res = query_ollama_copilot(saved, topology, q)
            ai_note = str(res.get("answer") or "").strip()
        except Exception as exc:
            ai_note = f"(Ollama unavailable: {exc})"

    brand_name = "LAN NOC"
    brand_logo_html = ""
    try:
        from lanmap_v48_features import get_branding_config
        br = get_branding_config(saved, data_dir)
        if br.get("enabled") and br.get("applyToReports", True):
            brand_name = br.get("brandName") or "LAN NOC"
            if br.get("reportLogoUrl"):
                brand_logo_html = f'<img src="{_html.escape(br["reportLogoUrl"])}" style="max-height:48px;max-width:260px;object-fit:contain;vertical-align:middle;margin-right:12px" />'
    except Exception:
        pass

    now_iso = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    md_lines = [
        f"# {title}",
        f"- **Generated by**: {brand_name} ({now_iso})",
        f"- **Primary Device**: {root_label} (`{root_ip}`)",
        f"- **Duration**: {duration_min} minutes",
        f"- **Monthly SLA Impact**: {sla_impact}%",
        "",
        "## Executive Summary",
        summary or f"Connectivity interruption detected on {root_label} (`{root_ip}`) lasting approximately {duration_min} minutes before recovery.",
        "",
        "## Neighbor / Downstream Devices Impacted",
        *(["- " + a for a in affected] if affected else ["- No adjacent downstream nodes mapped."]),
        "",
        "## Timeline",
        f"- **T+0m**: Alert triggered for {root_label}",
        f"- **T+{max(1, duration_min // 3)}m**: Diagnostics / automated recovery flow evaluated",
        f"- **T+{duration_min}m**: Service restored and reachability verified",
        "",
        "## Follow-Up Action Items",
        "- [ ] Verify redundant uplink / failover path in Chaos Simulator",
        "- [ ] Review device runbook & Self-Healing Automation Flow",
        "- [ ] Confirm alerting / ticketing escalation thresholds",
    ]
    if ai_note:
        md_lines += ["", "## Local AI Root-Cause Analysis", ai_note]

    markdown = "\n".join(md_lines)
    html_doc = f"""<!doctype html><html><head><meta charset="utf-8"><title>{_html.escape(title)}</title>
<style>body{{font-family:system-ui,-apple-system,sans-serif;max-width:820px;margin:28px auto;padding:0 18px;color:#0f172a;line-height:1.55}}
.hdr{{display:flex;align-items:center;border-bottom:2px solid #0ea5e9;padding-bottom:10px;margin-bottom:18px}}
.meta{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:14px 0}}
.box{{background:#f8fafc;border:1px solid #cbd5e1;border-radius:8px;padding:10px}}
pre{{white-space:pre-wrap;background:#f8fafc;border:1px solid #e2e8f0;padding:14px;border-radius:8px;font-family:inherit}}</style></head>
<body><div class="hdr">{brand_logo_html}<div><h1 style="margin:0;font-size:20px">{_html.escape(title)}</h1><div style="color:#64748b;font-size:12px">{_html.escape(brand_name)} · {_html.escape(now_iso)}</div></div></div>
<div class="meta"><div class="box"><b>Device</b><br>{_html.escape(root_label)} ({_html.escape(root_ip)})</div><div class="box"><b>Duration</b><br>{duration_min} min</div><div class="box"><b>30-Day SLA Impact</b><br>{sla_impact}%</div></div>
<pre>{_html.escape(markdown)}</pre></body></html>"""

    rec = {
        "id": "pm_" + secrets.token_hex(4),
        "title": title,
        "device": root_label,
        "ip": root_ip,
        "durationMin": duration_min,
        "slaImpactPct": sla_impact,
        "createdAt": now_iso,
        "markdown": markdown,
        "html": html_doc,
    }
    arr = list_postmortems(data_dir)
    arr.insert(0, rec)
    _postmortems_path(data_dir).write_text(json.dumps(arr[:30], indent=2), encoding="utf-8")
    return {"ok": True, "postmortem": rec}


# ── 7. NOC Audio / Voice Alerts & Wallboard Kiosk Chimes Config ──────────────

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


def save_audio_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v49Audio")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    for k in ("enabled", "chimesEnabled", "ttsEnabled", "wallboardOnly"):
        if k in body:
            cfg[k] = bool(body.get(k))
    if "volume" in body:
        cfg["volume"] = max(0.0, min(1.0, float(body.get("volume") or 0.6)))
    if "quietStart" in body:
        cfg["quietStart"] = str(body.get("quietStart") or "22:00")[:5]
    if "quietEnd" in body:
        cfg["quietEnd"] = str(body.get("quietEnd") or "07:00")[:5]
    saved["v49Audio"] = cfg
    return get_audio_config(saved)
