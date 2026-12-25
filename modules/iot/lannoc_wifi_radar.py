"""The Wi-Fi channel radar (/api/v49/wifi-radar): networks heard by the server and the routers, and how busy each channel is."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from typing import Any

from lannoc_common import to_float
from lannoc_unifi import nearby_wifi, signal_dbm


def _popen_kwargs() -> dict[str, Any]:
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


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
    """The networks that the access points of the saved UniFi consoles hear."""
    aps: list[dict[str, Any]] = []
    for row in nearby_wifi(saved or {})[:120]:
        ch = int(to_float(row.get("channel")) or 0)
        if ch <= 0:
            continue
        six = str(row.get("band") or row.get("radio") or "") in ("6e", "6g") or ch > 177
        aps.append({
            "ssid": str(row.get("essid") or "(Hidden SSID)")[:48],
            "bssid": str(row.get("bssid") or "").lower(),
            "channel": ch,
            "band": "6 GHz" if six else "2.4 GHz" if ch <= 14 else "5 GHz",
            "signalPct": _rssi_to_pct(signal_dbm(row)),
            "security": str(row.get("security") or ""),
            "source": "unifi",
        })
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
        heard = {str(a.get("bssid") or "").lower() for a in aps} - {""}
        aps = aps + [a for a in uni_aps if a["bssid"] not in heard]  # this computer hears some of them too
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
        if ap.get("band") == "6 GHz":
            continue  # its channel numbers overlap with those of the other bands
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


def route_v49_wifi_radar(req: Any) -> None:
    req.send(200, scan_wifi_radar(req.settings(), topology=req.topology()))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v49/wifi-radar", route_v49_wifi_radar, "map"),
]
