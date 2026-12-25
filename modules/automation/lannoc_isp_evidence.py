"""ISP evidence pack (/api/v52/isp-sla*): what the internet line did, for a dispute with the ISP.

Pings an address outside, on request or every ten minutes when regular sampling is on, keeps 30 days of answers and puts
them next to the contract and the speed test history in a report. The regular samples are taken by the minute check in
lannoc_multi_wan.py.
"""
from __future__ import annotations

import csv
import html as html_lib
import io
import platform
import re
import subprocess
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from lannoc_common import csv_cell, now_iso, read_json, to_float, write_json

_SLA_LOCK = threading.RLock()
_SAMPLE_EVERY_SEC = 600
_KEEP_PROBES = 4320  # 30 days, one every ten minutes
_OUTAGE_ROWS = 200  # in the printed report
_OLD_NAME = "Primary Fiber / Cable ISP"  # was filled in for everybody and saved with the first probe

_DEFAULT_ISP_SLA = {
    "ispName": "",
    "circuitId": "",
    "contractDownMbps": None,
    "contractUpMbps": None,
    "slaTargetPct": 99.9,
    "opticalDbm": "",
    "docsisSnrDb": "",
    "wanGateway": "1.1.1.1",
    "autoSample": False,
    "probes": [],  # newest first
}


def _isp_sla_file(data_dir: Path) -> Path:
    return data_dir / "v52_isp_sla.json"


def _load_sla(data_dir: Path) -> Dict[str, Any]:
    raw = read_json(_isp_sla_file(data_dir), {})
    cfg = {**_DEFAULT_ISP_SLA, **(raw if isinstance(raw, dict) else {})}
    if cfg["ispName"] == _OLD_NAME:
        cfg["ispName"] = ""
        if not cfg["circuitId"] and (cfg["contractDownMbps"], cfg["contractUpMbps"]) == (1000, 500):
            cfg["contractDownMbps"] = cfg["contractUpMbps"] = None
    cfg["probes"] = [p for p in cfg.get("probes") or [] if isinstance(p, dict)]
    return cfg


def get_isp_sla_config(data_dir: Path) -> Dict[str, Any]:
    cfg = _load_sla(data_dir)
    probes = cfg["probes"]
    good = [p for p in probes if p.get("ok")]
    times = [float(p["latencyMs"]) for p in good if p.get("latencyMs") is not None]
    uptime = round(len(good) / len(probes) * 100.0, 3) if probes else None
    return {
        "ok": True,
        "config": {**cfg, "probes": probes[:50]},
        "summary": {
            "sampleCount": len(probes),
            "uptimePct": uptime,
            "slaMet": None if uptime is None else uptime >= float(cfg.get("slaTargetPct") or 99.9),
            "avgLatencyMs": round(sum(times) / len(times), 1) if times else None,
            "outageSamples": len(probes) - len(good),
            "since": probes[-1].get("ts", "") if probes else "",
        },
    }


def save_isp_sla_config(data_dir: Path, body: Dict[str, Any]) -> Dict[str, Any]:
    with _SLA_LOCK:
        cur = _load_sla(data_dir)
        for k, size in (("ispName", 80), ("circuitId", 80), ("opticalDbm", 20), ("docsisSnrDb", 20)):
            if k in body:
                cur[k] = str(body[k] or "").strip()[:size]
        for k in ("contractDownMbps", "contractUpMbps"):
            if k in body:
                num = to_float(body[k])
                cur[k] = num if num and num > 0 else None
        if "slaTargetPct" in body:
            cur["slaTargetPct"] = min(100.0, max(0.0, to_float(body["slaTargetPct"]) or 99.9))
        if "wanGateway" in body:
            cur["wanGateway"] = _ping_target(body["wanGateway"])
        if "autoSample" in body:
            cur["autoSample"] = bool(body["autoSample"])
        write_json(_isp_sla_file(data_dir), cur)
    return get_isp_sla_config(data_dir)


def _ping_target(value: Any) -> str:
    return re.sub(r"[^A-Za-z0-9.:-]", "", str(value or "")).lstrip("-")[:120] or "1.1.1.1"


def ping_times(out: str, target: str = "") -> List[float]:
    """The answer times (ms) in ping output of any language. Only reply lines count as an answer:
    Windows also ends without an error when a router says that the address cannot be reached."""
    times = []
    for line in out.splitlines():
        low = line.lower()
        if "ttl=" in low or "hlim=" in low or (":" in target and target.lower() in low):
            m = re.search(r"[=<]\s*(\d+(?:[.,]\d+)?)\s*ms", low)
            if m:
                times.append(float(m[1].replace(",", ".")))
    return times


def parse_ping(out: str, target: str = "") -> tuple[bool, float, Optional[float]]:
    """(answered, loss in percent, average ms) of ping output."""
    times = ping_times(out, target)
    if not times:
        return False, 100.0, None
    loss = re.search(r"(\d+(?:[.,]\d+)?)\s*%", out)
    return True, float(loss[1].replace(",", ".")) if loss else 0.0, round(sum(times) / len(times), 1)


def capture_isp_evidence_probe(data_dir: Path) -> Dict[str, Any]:
    target = _ping_target(_load_sla(data_dir)["wanGateway"])
    cmd = ["ping", "-n", "2", "-w", "1200", target] if platform.system() == "Windows" else ["ping", "-c", "2", "-W", "2", target]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=8).stdout or ""
    except subprocess.TimeoutExpired:
        out = ""  # no answer in time: an outage. A missing ping program is an error, not an outage.
    ok, loss, ms = parse_ping(out, target)
    with _SLA_LOCK:
        cur = _load_sla(data_dir)
        probe = {"ts": now_iso(), "target": target, "ok": ok, "lossPct": loss, "latencyMs": ms,
                 "opticalDbm": str(cur["opticalDbm"] or ""), "docsisSnrDb": str(cur["docsisSnrDb"] or "")}
        cur["probes"] = [probe, *cur["probes"]][:_KEEP_PROBES]
        write_json(_isp_sla_file(data_dir), cur)
    return {**get_isp_sla_config(data_dir), "probe": probe}


def _speed_tests(data_dir: Path, saved: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Real speed tests, newest first; a failed one has no speed to compare."""
    from lannoc_wan_speedtest import get_status
    return [r for r in get_status(data_dir, saved)["history"] if r.get("down_mbps") and not r.get("error")]


def _cell(value: Any, unit: str = "") -> str:
    return "—" if value in (None, "") else html_lib.escape(f"{value}{unit}")


def build_isp_evidence_pack_html(data_dir: Path, saved: Optional[Dict[str, Any]] = None) -> str:
    from lannoc_branding_psa import get_branding_config
    cfg, summ = _load_sla(data_dir), get_isp_sla_config(data_dir)["summary"]
    br = get_branding_config(saved or {}, data_dir)
    brand = str(br["brandName"]) if br.get("enabled") and br.get("brandName") else "Z9 Control Center"
    name = cfg["ispName"] or "ISP"
    down, up = cfg["contractDownMbps"], cfg["contractUpMbps"]
    # Every outage counts as evidence: they come first, then the newest samples.
    shown = [p for p in cfg["probes"] if not p.get("ok")][:_OUTAGE_ROWS] or cfg["probes"][:50]
    cut = (f"<p>The newest {_OUTAGE_ROWS} of {summ['outageSamples']} outage samples. The CSV file has all of them.</p>"
           if summ["outageSamples"] > _OUTAGE_ROWS else "")
    rows = "".join(
        f"<tr><td>{_cell(str(p.get('ts', ''))[:19].replace('T', ' '))}</td><td>{_cell(p.get('target'))}</td>"
        f"<td style='color:{'#16a34a' if p.get('ok') else '#dc2626'};font-weight:700'>{'OK' if p.get('ok') else 'OUTAGE'}</td>"
        f"<td>{_cell(p.get('lossPct'), '%')}</td><td>{_cell(p.get('latencyMs') if p.get('ok') else None, ' ms')}</td></tr>"
        for p in shown) or "<tr><td colspan='5'>No probe samples captured yet.</td></tr>"
    from lannoc_wan_speedtest import utc_text
    tests = _speed_tests(data_dir, saved or {})

    def share(got: Any, want: Any) -> str:
        return f"{_cell(got or None, ' Mbps')}" + (f" ({round(float(got) / float(want) * 100)}%)" if got and want else "")
    speed_rows = "".join(
        f"<tr><td>{_cell(utc_text(r.get('ts')))}</td><td>{share(r.get('down_mbps'), down)}</td>"
        f"<td>{share(r.get('up_mbps'), up)}</td><td>{_cell(r.get('idle_ms') or None, ' ms')}</td></tr>"
        for r in tests[:20]) or "<tr><td colspan='4'>No speed tests have been run yet.</td></tr>"
    avg_down = round(sum(float(r["down_mbps"]) for r in tests) / len(tests), 1) if tests else None
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>ISP SLA Evidence Pack — {html_lib.escape(name)}</title>
<style>body{{font-family:system-ui,Segoe UI,sans-serif;max-width:920px;margin:28px auto;color:#0f172a;padding:0 16px}}
.hdr{{display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #0284c7;padding-bottom:12px;margin-bottom:18px}}
.grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:18px}}
.box{{border:1px solid #cbd5e1;border-radius:10px;padding:10px;background:#f8fafc}}
table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{border:1px solid #e2e8f0;padding:7px 9px;text-align:left}}th{{background:#f1f5f9}}
@media print{{.no-print{{display:none}}}}</style></head><body>
<div class="hdr"><div><h1 style="margin:0;font-size:22px">ISP Outage &amp; SLA Dispute Evidence Pack</h1>
<div style="color:#475569;font-size:13px">{html_lib.escape(name)} · Circuit: {_cell(cfg['circuitId'])} · Generated {now_iso()[:16]} by {html_lib.escape(brand)}</div></div>
<button class="no-print" onclick="window.print()" style="padding:8px 14px;border-radius:8px;background:#0284c7;color:#fff;border:none;font-weight:700;cursor:pointer">Print / Save PDF</button></div>
<div class="grid">
  <div class="box"><div style="font-size:11px;color:#64748b">Observed Uptime</div><div style="font-size:22px;font-weight:800">{_cell(summ['uptimePct'], '%')}</div><div style="font-size:11px">SLA Target: {_cell(cfg['slaTargetPct'], '%')}<br>{summ['sampleCount']} samples since {_cell(summ['since'][:10])}</div></div>
  <div class="box"><div style="font-size:11px;color:#64748b">Contracted Speed</div><div style="font-size:20px;font-weight:800">{_cell(down)} / {_cell(up)} Mbps</div><div style="font-size:11px">Measured download, average: {_cell(avg_down, ' Mbps')}</div></div>
  <div class="box"><div style="font-size:11px;color:#64748b">Avg WAN Latency</div><div style="font-size:22px;font-weight:800">{_cell(summ['avgLatencyMs'], ' ms')}</div><div style="font-size:11px">Outage samples: {summ['outageSamples']}</div></div>
  <div class="box"><div style="font-size:11px;color:#64748b">Optical / DOCSIS</div><div style="font-size:16px;font-weight:800">{_cell(cfg['opticalDbm'], ' dBm')}</div><div style="font-size:11px">SNR: {_cell(cfg['docsisSnrDb'], ' dB')}</div></div>
</div>
<h3>Speed Tests Against the Contract</h3>
<table><thead><tr><th>Timestamp (UTC)</th><th>Download</th><th>Upload</th><th>Latency</th></tr></thead><tbody>{speed_rows}</tbody></table>
<h3>{'Outage Log' if summ['outageSamples'] else 'Latest Probes'}</h3>
<table><thead><tr><th>Timestamp (UTC)</th><th>Target</th><th>Status</th><th>Packet Loss</th><th>Latency</th></tr></thead><tbody>{rows}</tbody></table>{cut}
</body></html>"""


def build_isp_evidence_pack_csv(data_dir: Path) -> bytes:
    cfg = _load_sla(data_dir)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["timestamp_utc", "isp", "circuit_id", "target", "status", "loss_pct", "latency_ms", "optical_dbm", "docsis_snr_db"])
    for p in cfg["probes"]:
        # The optical level is a negative number: only the texts need the guard against formulas.
        w.writerow([p.get("ts", ""), csv_cell(cfg["ispName"]), csv_cell(cfg["circuitId"]), p.get("target", ""),
                    "OK" if p.get("ok") else "OUTAGE", p.get("lossPct"), p.get("latencyMs") if p.get("ok") else "",
                    *(v if to_float(v) is not None else csv_cell(v) for v in (p.get("opticalDbm", ""), p.get("docsisSnrDb", "")))])
    return buf.getvalue().encode("utf-8")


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


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v52/isp-sla", route_v52_isp_sla_get, "stats"),
    ("POST", "/api/v52/isp-sla", route_v52_isp_sla_save, "stats"),
    ("POST", "/api/v52/isp-sla/probe", route_v52_isp_sla_probe, "stats"),
    ("GET", "/api/v52/isp-sla/report.html", route_v52_isp_sla_html, "stats"),
    ("GET", "/api/v52/isp-sla/report.csv", route_v52_isp_sla_csv, "stats"),
]
