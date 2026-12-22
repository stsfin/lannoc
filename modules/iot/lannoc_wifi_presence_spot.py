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

from lannoc_common import node_ips, number_between, read_json, to_float, write_json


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


def _rssi_to_pct(rssi: Any) -> int | None:
    """Signal in percent, or None when nobody measured it."""
    v = to_float(rssi)
    if v is None:
        return None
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
                        "signalPct": _rssi_to_pct(row.get("rssi") or row.get("signal")),
                        "security": str(row.get("security") or ""),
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

    def _add(ssid: str, bssid: str, ch: Any, sig: Any = None, sec: str = "") -> None:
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
                _add(str(m.get("ssid") or lbl), mac, m.get(ck), m.get("rssi") or m.get("signal"))
            if n.get(ck):
                _add(str(n.get("ssid") or lbl), mac, n.get(ck), n.get("rssi"))
        radios = m.get("radios") or m.get("wifiRadios") or n.get("radios") or []
        if isinstance(radios, list):
            for rd in radios:
                if isinstance(rd, dict) and rd.get("channel"):
                    _add(str(rd.get("ssid") or lbl), str(rd.get("bssid") or mac), rd.get("channel"), rd.get("rssi") or rd.get("signal"))
        elif isinstance(radios, dict):
            for bname, rd in radios.items():
                if isinstance(rd, dict) and rd.get("channel"):
                    _add(str(rd.get("ssid") or f"{lbl} ({bname})"), str(rd.get("bssid") or mac), rd.get("channel"), rd.get("rssi"))
        w = m.get("wifi") or n.get("wifi")
        if isinstance(w, dict):
            for bname, rd in w.items():
                if isinstance(rd, dict) and rd.get("channel"):
                    _add(str(rd.get("ssid") or f"{lbl} ({bname})"), str(rd.get("bssid") or mac), rd.get("channel"), rd.get("rssi"))

    top_radio = topology.get("radio") or topology.get("wifi") or {}
    if isinstance(top_radio, dict):
        for k, v in top_radio.items():
            if isinstance(v, dict) and v.get("channel"):
                _add(str(v.get("ssid") or k), str(v.get("bssid") or ""), v.get("channel"), v.get("rssi"))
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

    # 2.4 GHz channels are 5 MHz apart and a network is 20 MHz wide, so one is heard up to four channels away
    ch24_scores: dict[int, float] = {ch: 0.0 for ch in range(1, 14)}
    ch5_scores: dict[int, float] = {ch: 0.0 for ch in (36, 40, 44, 48, 52, 56, 60, 64, 100, 104, 108, 112, 116, 120, 124, 128, 132, 136, 140, 149, 153, 157, 161, 165)}
    for ap in aps:
        ch = int(ap.get("channel") or 0)
        weight = max(0.15, float(ap["signalPct"] if ap.get("signalPct") is not None else 50) / 100.0)
        if 1 <= ch <= 13:
            for c in range(max(1, ch - 4), min(13, ch + 4) + 1):
                decay = (1.0, 0.75, 0.5, 0.25, 0.1)[abs(c - ch)]
                ch24_scores[c] = round(ch24_scores[c] + weight * decay * 100.0, 1)
        elif ch in ch5_scores:
            ch5_scores[ch] = round(ch5_scores[ch] + weight * 100.0, 1)

    # No advice about a band that nothing was heard on
    best24 = min((1, 6, 11), key=lambda c: ch24_scores.get(c, 0.0)) if any(ch24_scores.values()) else None
    best5 = min((36, 40, 44, 48, 149, 153, 157, 161), key=lambda c: ch5_scores.get(c, 0.0)) if any(ch5_scores.values()) else None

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


# ── 3. Real-Time Electricity Spot-Price Rack Cost Tracker ────────────────────

_SPOT_CACHE: dict[str, Any] = {"ts": 0.0, "region": "", "hours": []}


def get_spot_price_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v49SpotPrice")
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "region": str(cfg.get("region") or "FI"),
        "marginCents": float(cfg.get("marginCents") if cfg.get("marginCents") is not None else 0.5),
        "transferCents": float(cfg.get("transferCents") if cfg.get("transferCents") is not None else 6.5),
        "spikeThresholdCents": float(cfg.get("spikeThresholdCents") if cfg.get("spikeThresholdCents") is not None else 25.0),
    }


def save_spot_price_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v49SpotPrice")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    cfg["enabled"] = bool(body.get("enabled", cfg.get("enabled", True)))
    cfg["region"] = str(body.get("region") or cfg.get("region") or "FI").upper()[:6]
    for k in ("marginCents", "transferCents", "spikeThresholdCents"):
        if k in body:
            cfg[k] = number_between(k, body[k], 0, 1000)
    saved["v49SpotPrice"] = cfg
    _SPOT_CACHE["ts"] = 0.0
    return get_spot_price_config(saved)


def _fetch_spot_hinta_hours(region: str) -> list[dict[str, Any]]:
    now = time.time()
    today = time.strftime("%Y-%m-%d")
    if _SPOT_CACHE["hours"] and _SPOT_CACHE["region"] == region and _SPOT_CACHE.get("day") == today and (now - _SPOT_CACHE["ts"]) < 1800:
        return _SPOT_CACHE["hours"]
    url = f"https://api.spot-hinta.fi/Today?region={region}"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Z9-Control-Center"})
    with urllib.request.urlopen(req, timeout=6) as resp:
        raw = json.loads(resp.read().decode("utf-8", errors="replace"))
    by_hour: dict[int, list[float]] = {}  # the market sells quarter hours: an hour's price is the mean of its parts
    for item in raw if isinstance(raw, list) else []:
        try:
            hr = _dt.datetime.fromisoformat(str(item.get("DateTime") or "").replace("Z", "+00:00")).astimezone().hour
        except ValueError:
            continue
        eur = to_float(item.get("PriceWithTax") if item.get("PriceWithTax") is not None else item.get("PriceNoTax"))
        if eur is not None:
            by_hour.setdefault(hr, []).append(eur * 100.0)
    hours = [{"hour": h, "centsKwh": round(sum(v) / len(v), 2)} for h, v in sorted(by_hour.items())]
    if not hours:
        raise ValueError("No prices in the answer")
    _SPOT_CACHE.update({"ts": now, "region": region, "hours": hours, "day": today})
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
        extra_cents = 0.0  # the fixed rate of the power cost card is the whole price, margin and transfer included
        base_rate = (to_float((saved or {}).get("v41PowerRateEur")) or 0.15) * 100.0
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
    is_spike = source != "offline_fallback" and cur_total_cents >= cfg["spikeThresholdCents"]  # a fixed rate never spikes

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
    req.send(200, {"ok": True, "members": [shown_member(m) for m in members]})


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

