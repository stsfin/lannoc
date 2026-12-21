"""ISP outage & SLA evidence pack, multi-WAN probes, WAN traceroute, and bufferbloat grading.
Extracted from modules/map/lannoc_telemetry.py.
"""
from __future__ import annotations

import base64
import csv
import datetime
import hashlib
import html
import html as html_lib
import io
import ipaddress
import json
import os
import platform
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lannoc_common import now_iso, read_json, write_json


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

# 4. ISP Outage & SLA Dispute Evidence Pack
# ══════════════════════════════════════════════════════════════════════════════

def _isp_sla_file(data_dir: Path) -> Path:
    return data_dir / "v52_isp_sla.json"


_DEFAULT_ISP_SLA = {
    "ispName": "Primary Fiber / Cable ISP",
    "circuitId": "",
    "contractDownMbps": 1000,
    "contractUpMbps": 500,
    "slaTargetPct": 99.9,
    "opticalDbm": "",
    "docsisSnrDb": "",
    "wanGateway": "1.1.1.1",
    "probes": [],
}


def get_isp_sla_config(data_dir: Path) -> Dict[str, Any]:
    raw = _read_json(_isp_sla_file(data_dir), {})
    cfg = dict(_DEFAULT_ISP_SLA)
    if isinstance(raw, dict):
        cfg.update(raw)
    probes = list(cfg.get("probes") or [])
    ok_cnt = sum(1 for p in probes if p.get("ok"))
    uptime_pct = round((ok_cnt / len(probes)) * 100.0, 3) if probes else 100.0
    avg_ms = round(sum(float(p.get("latencyMs") or 0) for p in probes if p.get("ok")) / max(1, ok_cnt), 1) if ok_cnt else 0.0
    return {
        "ok": True,
        "config": cfg,
        "summary": {
            "sampleCount": len(probes),
            "uptimePct": uptime_pct,
            "slaMet": uptime_pct >= float(cfg.get("slaTargetPct") or 99.9),
            "avgLatencyMs": avg_ms,
            "outageSamples": len(probes) - ok_cnt,
        },
    }


def save_isp_sla_config(data_dir: Path, body: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_isp_sla_config(data_dir)["config"]
    for k in ("ispName", "circuitId", "contractDownMbps", "contractUpMbps", "slaTargetPct", "opticalDbm", "docsisSnrDb", "wanGateway"):
        if k in body:
            cur[k] = body[k]
    _write_json(_isp_sla_file(data_dir), cur)
    return get_isp_sla_config(data_dir)


def capture_isp_evidence_probe(data_dir: Path) -> Dict[str, Any]:
    cur = get_isp_sla_config(data_dir)["config"]
    target = re.sub(r"[^A-Za-z0-9.:-]", "", str(cur.get("wanGateway") or "1.1.1.1")) or "1.1.1.1"
    t0 = time.monotonic()
    ok = False
    loss_pct = 100.0
    lat_ms = 0.0
    try:
        is_win = platform.system().lower() == "windows"
        cmd = ["ping", "-n", "2", "-w", "1200", target] if is_win else ["ping", "-c", "2", "-W", "2", target]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=6)
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        ok = proc.returncode == 0
        m_loss = re.search(r"(\d+)%\s*(?:loss|packet loss)", out, re.I)
        if m_loss:
            loss_pct = float(m_loss.group(1))
        elif ok:
            loss_pct = 0.0
        m_avg = re.search(r"Average\s*=\s*(\d+(?:\.\d+)?)ms", out, re.I) or re.search(r"=\s*[\d.]+/([\d.]+)/", out)
        lat_ms = float(m_avg.group(1)) if m_avg else round((time.monotonic() - t0) * 1000.0 / 2.0, 1)
    except Exception:
        ok = False
    probe = {
        "ts": _now_iso(),
        "target": target,
        "ok": ok,
        "lossPct": loss_pct,
        "latencyMs": round(lat_ms, 1),
        "opticalDbm": str(cur.get("opticalDbm") or ""),
        "docsisSnrDb": str(cur.get("docsisSnrDb") or ""),
    }
    probes = list(cur.get("probes") or [])
    probes.insert(0, probe)
    cur["probes"] = probes[:200]
    _write_json(_isp_sla_file(data_dir), cur)
    res = get_isp_sla_config(data_dir)
    res["probe"] = probe
    return res


def build_isp_evidence_pack_html(data_dir: Path, saved: Optional[Dict[str, Any]] = None) -> str:
    data = get_isp_sla_config(data_dir)
    cfg = data["config"]
    summ = data["summary"]
    brand = "LAN NOC"
    try:
        from lannoc_msp import get_branding_config
        br = get_branding_config(saved or {}, data_dir)
        if br.get("enabled") and br.get("brandName"):
            brand = str(br["brandName"])
    except Exception:
        pass
    rows = "".join(
        f"<tr><td>{html_lib.escape(str(p.get('ts',''))[:19].replace('T',' '))}</td>"
        f"<td>{html_lib.escape(str(p.get('target','')))}</td>"
        f"<td style='color:{'#16a34a' if p.get('ok') else '#dc2626'};font-weight:700'>{'OK' if p.get('ok') else 'OUTAGE'}</td>"
        f"<td>{p.get('lossPct', 0)}%</td><td>{p.get('latencyMs', 0)} ms</td></tr>"
        for p in (cfg.get("probes") or [])[:50]
    ) or "<tr><td colspan='5'>No probe samples captured yet.</td></tr>"
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>ISP SLA Evidence Pack — {html_lib.escape(str(cfg.get('ispName','ISP')))}</title>
<style>body{{font-family:system-ui,Segoe UI,sans-serif;max-width:920px;margin:28px auto;color:#0f172a;padding:0 16px}}
.hdr{{display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #0284c7;padding-bottom:12px;margin-bottom:18px}}
.grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:18px}}
.box{{border:1px solid #cbd5e1;border-radius:10px;padding:10px;background:#f8fafc}}
table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{border:1px solid #e2e8f0;padding:7px 9px;text-align:left}}th{{background:#f1f5f9}}
@media print{{.no-print{{display:none}}}}</style></head><body>
<div class="hdr"><div><h1 style="margin:0;font-size:22px">ISP Outage &amp; SLA Dispute Evidence Pack</h1>
<div style="color:#475569;font-size:13px">{html_lib.escape(str(cfg.get('ispName')))} · Circuit: {html_lib.escape(str(cfg.get('circuitId') or 'N/A'))} · Generated {_now_iso()[:16]} by {html_lib.escape(brand)}</div></div>
<button class="no-print" onclick="window.print()" style="padding:8px 14px;border-radius:8px;background:#0284c7;color:#fff;border:none;font-weight:700;cursor:pointer">🖨️ Print / Save PDF</button></div>
<div class="grid">
  <div class="box"><div style="font-size:11px;color:#64748b">Observed Uptime</div><div style="font-size:22px;font-weight:800">{summ['uptimePct']}%</div><div style="font-size:11px">SLA Target: {cfg.get('slaTargetPct')}%</div></div>
  <div class="box"><div style="font-size:11px;color:#64748b">Contracted Speed</div><div style="font-size:20px;font-weight:800">{cfg.get('contractDownMbps')}/{cfg.get('contractUpMbps')} Mbps</div><div style="font-size:11px">Down / Up</div></div>
  <div class="box"><div style="font-size:11px;color:#64748b">Avg WAN Latency</div><div style="font-size:22px;font-weight:800">{summ['avgLatencyMs']} ms</div><div style="font-size:11px">Outage samples: {summ['outageSamples']}</div></div>
  <div class="box"><div style="font-size:11px;color:#64748b">Optical / DOCSIS</div><div style="font-size:16px;font-weight:800">{html_lib.escape(str(cfg.get('opticalDbm') or '—'))} dBm</div><div style="font-size:11px">SNR: {html_lib.escape(str(cfg.get('docsisSnrDb') or '—'))} dB</div></div>
</div>
<h3>Timestamped WAN Probe &amp; Outage Log</h3>
<table><thead><tr><th>Timestamp (UTC)</th><th>Target</th><th>Status</th><th>Packet Loss</th><th>Latency</th></tr></thead><tbody>{rows}</tbody></table>
</body></html>"""


def build_isp_evidence_pack_csv(data_dir: Path) -> bytes:
    cfg = get_isp_sla_config(data_dir)["config"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["timestamp_utc", "isp", "circuit_id", "target", "status", "loss_pct", "latency_ms", "optical_dbm", "docsis_snr_db"])
    for p in (cfg.get("probes") or []):
        w.writerow([
            p.get("ts", ""), cfg.get("ispName", ""), cfg.get("circuitId", ""),
            p.get("target", ""), "OK" if p.get("ok") else "OUTAGE",
            p.get("lossPct", 0), p.get("latencyMs", 0),
            p.get("opticalDbm", ""), p.get("docsisSnrDb", ""),
        ])
    return buf.getvalue().encode("utf-8")




# ============================================================================
# LAN NOC v4.7 / Phase 14.1 Backend Features:
#   1. Dual / Multi-ISP Redundant WAN Manager (config, independent TCP/ICMP probes, failover state, per-carrier SLA)
#   2. Automatic Animated SVG Replay Clip Generator (zero-ffmpeg lightweight incident synopsis attachment)
#   3. Enterprise Multi-Site / Multi-Floor / Dual-WAN Demo Topology Builder
# ============================================================================


DEFAULT_MULTI_WAN: Dict[str, Any] = {
    "enabled": False,
    "failoverAlert": True,
    "attachReplayClip": False,
    "replayClipHours": 6,
    "isps": [],
    "history": [],
    "lastProbeTs": "",
    "activePrimaryId": "",
    "failoverActive": False,
}


def _now_iso_wan() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def get_multi_wan_config(settings: Dict[str, Any]) -> Dict[str, Any]:
    raw = settings.get("multiWan") if isinstance(settings.get("multiWan"), dict) else {}
    out = dict(DEFAULT_MULTI_WAN)
    out.update(raw)
    isps = out.get("isps")
    out["isps"] = [x for x in isps if isinstance(x, dict)] if isinstance(isps, list) else []
    hist = out.get("history")
    out["history"] = [x for x in hist if isinstance(x, dict)][-200:] if isinstance(hist, list) else []
    return out


def save_multi_wan_config(settings: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_multi_wan_config(settings)
    if "enabled" in payload:
        cur["enabled"] = bool(payload.get("enabled"))
    if "failoverAlert" in payload:
        cur["failoverAlert"] = bool(payload.get("failoverAlert"))
    if "attachReplayClip" in payload:
        cur["attachReplayClip"] = bool(payload.get("attachReplayClip"))
    if "replayClipHours" in payload:
        try:
            cur["replayClipHours"] = max(1, min(24, int(payload.get("replayClipHours") or 6)))
        except Exception:
            cur["replayClipHours"] = 6
    if isinstance(payload.get("isps"), list):
        cleaned: List[Dict[str, Any]] = []
        for idx, item in enumerate(payload["isps"][:12]):
            if not isinstance(item, dict):
                continue
            isp_id = str(item.get("id") or f"isp-{idx + 1}").strip()[:40]
            name = str(item.get("name") or f"ISP {idx + 1}").strip()[:80]
            carrier = str(item.get("carrier") or "").strip()[:80]
            role = str(item.get("role") or ("primary" if idx == 0 else "backup")).strip().lower()
            if role not in ("primary", "backup", "active-active", "lte-5g"):
                role = "primary" if idx == 0 else "backup"
            probe_host = str(item.get("probeHost") or "1.1.1.1").strip()[:120]
            try:
                probe_port = max(1, min(65535, int(item.get("probePort") or 443)))
            except Exception:
                probe_port = 443
            site = str(item.get("site") or "").strip()[:80]
            bandwidth = str(item.get("bandwidth") or "").strip()[:40]
            prev = next((x for x in cur["isps"] if x.get("id") == isp_id), {})
            cleaned.append({
                "id": isp_id,
                "name": name,
                "carrier": carrier,
                "role": role,
                "probeHost": probe_host,
                "probePort": probe_port,
                "site": site,
                "bandwidth": bandwidth,
                "online": prev.get("online"),
                "latencyMs": prev.get("latencyMs"),
                "jitterMs": prev.get("jitterMs"),
                "lossPct": prev.get("lossPct", 0.0),
                "slaPct": prev.get("slaPct", 100.0),
                "checks": int(prev.get("checks") or 0),
                "okChecks": int(prev.get("okChecks") or 0),
                "lastCheck": prev.get("lastCheck", ""),
            })
        cur["isps"] = cleaned
    settings["multiWan"] = cur
    return cur


def _tcp_probe_once(host: str, port: int, timeout: float = 1.8) -> Optional[float]:
    t0 = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return round((time.perf_counter() - t0) * 1000.0, 2)
    except Exception:
        return None


def probe_multi_wan(cfg: Dict[str, Any], probe_fn=None) -> Dict[str, Any]:
    """Probe every configured ISP uplink independently (3 samples for jitter/loss) and evaluate failover."""
    fn = probe_fn or _tcp_probe_once
    isps = cfg.get("isps") if isinstance(cfg.get("isps"), list) else []
    now = _now_iso_wan()
    results: List[Dict[str, Any]] = []
    primary_down = False
    backup_up = False
    active_id = ""

    for isp in isps:
        if not isinstance(isp, dict):
            continue
        host = str(isp.get("probeHost") or "").strip()
        port = int(isp.get("probePort") or 443)
        samples: List[float] = []
        attempts = 3
        if host:
            for _ in range(attempts):
                ms = fn(host, port, 1.5)
                if ms is not None:
                    samples.append(float(ms))
        ok = len(samples) > 0
        avg_ms = round(sum(samples) / len(samples), 1) if samples else None
        jitter_ms = round(max(samples) - min(samples), 1) if len(samples) >= 2 else (0.0 if samples else None)
        loss_pct = round(((attempts - len(samples)) / attempts) * 100.0, 1)

        checks = int(isp.get("checks") or 0) + 1
        ok_checks = int(isp.get("okChecks") or 0) + (1 if ok else 0)
        sla_pct = round((ok_checks / max(1, checks)) * 100.0, 2)

        updated = dict(isp)
        updated.update({
            "online": ok,
            "latencyMs": avg_ms,
            "jitterMs": jitter_ms,
            "lossPct": loss_pct,
            "checks": checks,
            "okChecks": ok_checks,
            "slaPct": sla_pct,
            "lastCheck": now,
        })
        results.append(updated)

        role = str(updated.get("role") or "primary").lower()
        if role == "primary":
            if ok and not active_id:
                active_id = updated["id"]
            elif not ok:
                primary_down = True
        else:
            if ok:
                backup_up = True
                if not active_id:
                    active_id = updated["id"]

    failover_active = bool(primary_down and backup_up)
    cfg["isps"] = results
    cfg["lastProbeTs"] = now
    cfg["activePrimaryId"] = active_id
    cfg["failoverActive"] = failover_active

    hist = list(cfg.get("history") or [])
    hist.append({
        "ts": now,
        "failover": failover_active,
        "upCount": sum(1 for x in results if x.get("online")),
        "total": len(results),
        "latencies": {x["id"]: x.get("latencyMs") for x in results},
    })
    cfg["history"] = hist[-200:]
    return {
        "ok": True,
        "lastProbeTs": now,
        "failoverActive": failover_active,
        "activePrimaryId": active_id,
        "isps": results,
    }



# ---------------------------------------------------------------------------
# 20.13 Visual WAN Traceroute, BGP/RPKI Hop & ISP Peering Map
# ---------------------------------------------------------------------------

def _classify_hop(idx: int, ip: str, total: int) -> str:
    if not ip or ip == "*":
        return "timeout"
    try:
        addr = ipaddress.ip_address(ip)
        if addr.is_private or addr.is_link_local:
            return "LAN" if idx <= 2 else "ISP-CGNAT"
    except Exception:
        pass
    if idx == total:
        return "Destination"
    if idx <= 3:
        return "ISP First Hop"
    return "IXP / Transit"


def run_wan_traceroute(data_dir: Path, target: str = "1.1.1.1", max_hops: int = 12, synthetic_hops: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    tgt = re.sub(r"[^a-zA-Z0-9.:-]", "", str(target or "1.1.1.1"))[:120] or "1.1.1.1"
    hops: list[dict[str, Any]] = []
    if isinstance(synthetic_hops, list):
        raw_hops = synthetic_hops
        for i, h in enumerate(raw_hops, 1):
            ip = str(h.get("ip") or "*")
            rtt = float(h.get("rtt_ms") or 0.0)
            loss = float(h.get("loss_pct") or 0.0)
            hops.append({
                "hop": i,
                "ip": ip,
                "rtt_ms": round(rtt, 2),
                "loss_pct": round(loss, 1),
                "segment": _classify_hop(i, ip, len(raw_hops)),
                "spike": False,
            })
    else:
        is_win = platform.system().lower().startswith("win")
        cmd = ["tracert", "-d", "-h", str(max(3, min(20, int(max_hops)))), "-w", "800", tgt] if is_win else ["traceroute", "-n", "-m", str(max(3, min(20, int(max_hops)))), "-w", "1", tgt]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=18)
            for ln in (p.stdout or "").splitlines():
                m = re.match(r"^\s*(\d+)\s+(.*)$", ln)
                if not m:
                    continue
                idx = int(m.group(1))
                rest = m.group(2)
                ip_m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", rest)
                rtts = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*ms", rest)]
                ip = ip_m.group(1) if ip_m else "*"
                rtt = round(sum(rtts) / len(rtts), 2) if rtts else 0.0
                loss = 100.0 if ip == "*" else 0.0
                hops.append({"hop": idx, "ip": ip, "rtt_ms": rtt, "loss_pct": loss, "segment": "", "spike": False})
        except Exception:
            pass
        for h in hops:
            h["segment"] = _classify_hop(h["hop"], h["ip"], len(hops))

    # Flag first hop where latency jumps by >= 30ms
    prev_rtt = 0.0
    bottleneck_hop = None
    for h in hops:
        if h["rtt_ms"] > 0:
            if prev_rtt > 0 and (h["rtt_ms"] - prev_rtt) >= 30.0:
                h["spike"] = True
                if bottleneck_hop is None:
                    bottleneck_hop = h
            prev_rtt = h["rtt_ms"]

    res = {
        "ok": True,
        "target": tgt,
        "traced_at": now_iso(),
        "hop_count": len(hops),
        "bottleneck": bottleneck_hop,
        "hops": hops,
    }
    write_json(data_dir / "v62_wan_trace.json", res)
    return res


def get_last_wan_traceroute(data_dir: Path) -> dict[str, Any]:
    raw = read_json(data_dir / "v62_wan_trace.json", {})
    return raw if isinstance(raw, dict) and raw.get("ok") else {"ok": True, "target": "", "hops": [], "hop_count": 0}


# ---------------------------------------------------------------------------
# 20.14 Scheduled Speedtest & Bufferbloat Grade (A+–F) Monitor
# ---------------------------------------------------------------------------

def grade_bufferbloat(unloaded_ms: float, loaded_ms: float) -> tuple[str, float]:
    delta = max(0.0, round(float(loaded_ms) - float(unloaded_ms), 2))
    if delta < 5.0:
        return "A+", delta
    if delta < 15.0:
        return "A", delta
    if delta < 30.0:
        return "B", delta
    if delta < 60.0:
        return "C", delta
    if delta < 120.0:
        return "D", delta
    return "F", delta


def record_bufferbloat_sample(
    data_dir: Path,
    download_mbps: float,
    upload_mbps: float,
    unloaded_ms: float,
    loaded_ms: float,
    isp: str = "",
) -> dict[str, Any]:
    grade, delta = grade_bufferbloat(unloaded_ms, loaded_ms)
    sample = {
        "ts": now_iso(),
        "download_mbps": round(max(0.0, float(download_mbps)), 2),
        "upload_mbps": round(max(0.0, float(upload_mbps)), 2),
        "unloaded_ms": round(max(0.0, float(unloaded_ms)), 2),
        "loaded_ms": round(max(0.0, float(loaded_ms)), 2),
        "bloat_delta_ms": delta,
        "grade": grade,
        "isp": str(isp or "")[:64],
    }
    raw = read_json(data_dir / "v62_bufferbloat.json", {"samples": []})
    samples = raw.get("samples") if isinstance(raw, dict) and isinstance(raw.get("samples"), list) else []
    samples.insert(0, sample)
    write_json(data_dir / "v62_bufferbloat.json", {"samples": samples[:200]})
    return {"ok": True, "sample": sample}


def get_bufferbloat_history(data_dir: Path) -> dict[str, Any]:
    raw = read_json(data_dir / "v62_bufferbloat.json", {"samples": []})
    samples = raw.get("samples") if isinstance(raw, dict) and isinstance(raw.get("samples"), list) else []
    return {"ok": True, "samples": samples[:50], "latest": samples[0] if samples else None}


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v52_isp_sla_get(req: Any) -> None:
    req.send(200, get_isp_sla_config(req.data_dir))


def route_v52_isp_sla_save(req: Any) -> None:
    req.send(200, save_isp_sla_config(req.data_dir, req.body()))


def route_v52_isp_sla_probe(req: Any) -> None:
    req.send(200, capture_isp_evidence_probe(req.data_dir))


def route_v52_isp_sla_html(req: Any) -> None:
    raw_html = build_isp_evidence_pack_html(req.data_dir, saved=req.settings()).encode("utf-8")
    req.send_bytes(200, "text/html; charset=utf-8", raw_html)


def route_v52_isp_sla_csv(req: Any) -> None:
    raw_csv = build_isp_evidence_pack_csv(req.data_dir)
    req.send_bytes(200, "text/csv; charset=utf-8", raw_csv, {"Content-Disposition": 'attachment; filename="isp-sla-evidence.csv"'})



# ── Routes (/api/v55/multi-wan: settings, probe) ──

def _route_multi_wan_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_multi_wan_config(req.settings())})


def _route_multi_wan_config(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_multi_wan_config(cur, body))})


def _route_multi_wan_probe(req: Any) -> None:
    cur_mw = get_multi_wan_config(req.settings())
    res = probe_multi_wan(cur_mw)
    req.update_settings(lambda cur_all: cur_all.__setitem__("multiWan", cur_mw))
    req.send(200, res)


ROUTES = [
    ("GET", "/api/v52/isp-sla", route_v52_isp_sla_get, "stats"),
    ("POST", "/api/v52/isp-sla", route_v52_isp_sla_save, "stats"),
    ("POST", "/api/v52/isp-sla/probe", route_v52_isp_sla_probe, "stats"),
    ("GET", "/api/v52/isp-sla/report.html", route_v52_isp_sla_html, "stats"),
    ("GET", "/api/v52/isp-sla/report.csv", route_v52_isp_sla_csv, "stats"),
    ("GET", "/api/v55/multi-wan", _route_multi_wan_get, None),
    ("POST", "/api/v55/multi-wan/config", _route_multi_wan_config, None),
    ("POST", "/api/v55/multi-wan/probe", _route_multi_wan_probe, None),
]


