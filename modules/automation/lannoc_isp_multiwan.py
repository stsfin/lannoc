"""Internet lines: the ISP evidence pack (/api/v52/isp-sla*) and the multi-WAN monitor (/api/v55/multi-wan*).

Evidence pack: pings an address outside, on request or every ten minutes when regular sampling is on, keeps 30 days of
answers and puts them next to the contract and the speed test history in a report for the ISP.

Multi-WAN: while it is on, every uplink's address is checked once a minute. All checks leave through the server's
current route, so uplinks can only be told apart by addresses that only one of them reaches (the ISP's gateway).
"""
from __future__ import annotations

import csv
import datetime
import html as html_lib
import io
import platform
import re
import secrets
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from lannoc_common import csv_cell, now_iso, read_json, to_float, write_json

# ── ISP evidence pack ─────────────────────────────────────────────────────────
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


# ── Multi-WAN ─────────────────────────────────────────────────────────────────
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
_RESULTS = ("online", "latencyMs", "jitterMs", "lossPct", "slaPct", "checks", "okChecks", "lastCheck", "failedInRow", "downTold")
_TOP = ("history", "lastProbeTs", "activePrimaryId", "failoverActive")
_WATCH_SEC = 60
_SAVE_SEC = 600  # results are kept in memory in between: settings.json need not be rewritten every minute
_DOWN_AFTER = 2  # failed checks in a row before an alert: one lost minute is no outage
_check_lock = threading.Lock()  # one check at a time: two at once would both build on the same earlier results
_live_lock = threading.Lock()
_live: Dict[str, Any] = {}  # {"isps": {id: results}, "top": {...}} newer than the settings file


def _now_iso_wan() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def get_multi_wan_config(settings: Dict[str, Any]) -> Dict[str, Any]:
    raw = settings.get("multiWan") if isinstance(settings.get("multiWan"), dict) else {}
    out = {**DEFAULT_MULTI_WAN, **raw}
    isps, hist = out.get("isps"), out.get("history")
    out["isps"] = [dict(x) for x in isps if isinstance(x, dict)] if isinstance(isps, list) else []
    out["history"] = [x for x in hist if isinstance(x, dict)][-200:] if isinstance(hist, list) else []
    return out


def save_multi_wan_config(settings: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_multi_wan_config(settings)
    for k in ("enabled", "failoverAlert", "attachReplayClip"):
        if k in payload:
            cur[k] = bool(payload[k])
    if "replayClipHours" in payload:
        cur["replayClipHours"] = max(1, min(24, int(to_float(payload["replayClipHours"]) or 6)))
    if isinstance(payload.get("isps"), list):
        cleaned: List[Dict[str, Any]] = []
        used: set[str] = set()
        for idx, item in enumerate(x for x in payload["isps"][:12] if isinstance(x, dict)):
            isp_id = str(item.get("id") or "").strip()[:40]
            if not isp_id or isp_id in used:
                isp_id = f"isp-{secrets.token_hex(3)}"
            used.add(isp_id)
            role = str(item.get("role") or "").strip().lower()
            if role not in ("primary", "backup", "active-active", "lte-5g"):
                role = "primary" if idx == 0 else "backup"
            host = str(item.get("probeHost") or "1.1.1.1").strip()[:120]
            port = max(1, min(65535, int(to_float(item.get("probePort")) or 443)))
            prev = next((x for x in cur["isps"] if x.get("id") == isp_id), {})
            if (prev.get("probeHost"), prev.get("probePort")) != (host, port):
                prev = {}  # another address: its past says nothing about this one
            cleaned.append({
                "id": isp_id,
                "name": str(item.get("name") or f"ISP {idx + 1}").strip()[:80],
                "carrier": str(item.get("carrier") or "").strip()[:80],
                "role": role,
                "probeHost": host,
                "probePort": port,
                "site": str(item.get("site") or "").strip()[:80],
                "bandwidth": str(item.get("bandwidth") or "").strip()[:40],
                **{k: prev.get(k) for k in _RESULTS},
            })
        cur["isps"] = cleaned
    settings["multiWan"] = cur
    return cur


def _tcp_probe_once(host: str, port: int, timeout: float = 1.8) -> Optional[float]:
    t0 = time.perf_counter()
    try:
        socket.create_connection((host, port), timeout=timeout).close()
    except ConnectionRefusedError:
        pass  # a gateway that refuses the port has answered: the line works
    except OSError:
        return None
    return round((time.perf_counter() - t0) * 1000.0, 2)


def _ping_samples(host: str) -> List[float]:
    """Answer times of three pings: a second try for a gateway that drops the port."""
    if _ping_target(host) != host:
        return []
    cmd = ["ping", "-n", "3", "-w", "1000", host] if platform.system() == "Windows" else ["ping", "-c", "3", "-W", "1", host]
    try:
        return ping_times(subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=8).stdout or "", host)
    except (OSError, subprocess.TimeoutExpired):
        return []


def probe_multi_wan(cfg: Dict[str, Any], probe_fn: Any = None) -> Dict[str, Any]:
    """Checks every uplink (three tries each, for jitter and loss) and works out whether a backup has taken over."""
    fn = probe_fn or _tcp_probe_once
    now = _now_iso_wan()

    def answers(isp: Dict[str, Any]) -> List[float]:
        host, port = str(isp.get("probeHost") or "").strip(), int(isp.get("probePort") or 443)
        got = [float(ms) for ms in (fn(host, port, 1.5) for _ in range(3 if host else 0)) if ms is not None]
        return got or (_ping_samples(host)[:3] if host and probe_fn is None else [])
    isps = [x for x in cfg.get("isps") or [] if isinstance(x, dict)]
    with ThreadPoolExecutor(max_workers=12) as pool:  # a dead line takes seconds: the others do not wait for it
        found = list(pool.map(answers, isps))
    results: List[Dict[str, Any]] = []
    for isp, samples in zip(isps, found):
        ok = bool(samples)
        checks, ok_checks = int(isp.get("checks") or 0) + 1, int(isp.get("okChecks") or 0) + ok
        results.append({
            **isp,
            "online": ok,
            "latencyMs": round(sum(samples) / len(samples), 1) if ok else None,
            "jitterMs": round(max(samples) - min(samples), 1) if len(samples) > 1 else None,
            "lossPct": round((3 - len(samples)) / 3 * 100.0, 1),
            "checks": checks,
            "okChecks": ok_checks,
            "slaPct": round(ok_checks / checks * 100.0, 2),
            "lastCheck": now,
            "failedInRow": 0 if ok else int(isp.get("failedInRow") or 0) + 1,
        })
    primaries = [x for x in results if x.get("role") == "primary"]
    others = [x for x in results if x.get("role") != "primary"]
    active = next((x["id"] for x in primaries + others if x["online"]), "")
    failover = any(not x["online"] for x in primaries) and any(x["online"] for x in others)
    hist = [*(cfg.get("history") or []), {
        "ts": now, "failover": failover, "upCount": sum(x["online"] for x in results), "total": len(results),
        "latencies": {x["id"]: x["latencyMs"] for x in results}}]
    cfg.update(isps=results, lastProbeTs=now, activePrimaryId=active, failoverActive=failover, history=hist[-200:])
    return {"ok": True, "lastProbeTs": now, "failoverActive": failover, "activePrimaryId": active, "isps": results}


def _at(ts: Any) -> float:
    """A saved time as a number: as text, an hour of checks looks old when the clocks go back."""
    try:
        return datetime.datetime.fromisoformat(str(ts or "").replace("Z", "+00:00")).timestamp()
    except (ValueError, OSError, OverflowError):
        return 0.0


def _merge(cfg: Dict[str, Any], live: Dict[str, Any]) -> Dict[str, Any]:
    """Results by uplink id into the settings as they are now: an edit made during the check is kept."""
    if live and _at(live["top"].get("lastProbeTs")) >= _at(cfg.get("lastProbeTs")):
        for isp in cfg["isps"]:
            got = live["isps"].get(isp.get("id"))
            if got and got["at"] == (isp.get("probeHost"), isp.get("probePort")):
                isp.update({k: v for k, v in got.items() if k != "at"})
        cfg.update(live["top"])
    return cfg


def _keep_live(cfg: Dict[str, Any]) -> Dict[str, Any]:
    live = {"isps": {x["id"]: {"at": (x.get("probeHost"), x.get("probePort")), **{k: x.get(k) for k in _RESULTS}}
                     for x in cfg["isps"] if x.get("id")},
            "top": {k: cfg.get(k) for k in _TOP}}
    with _live_lock:
        _live.clear()
        _live.update(live)
    return live


def current_multi_wan(settings: Dict[str, Any]) -> Dict[str, Any]:
    with _live_lock:
        return _merge(get_multi_wan_config(settings), dict(_live))


def run_multi_wan_check(settings: Dict[str, Any], save: Optional[Callable[[Any], Any]], notify: Optional[Callable[..., Any]] = None,
                        always_save: bool = True, by_hand: bool = False) -> Dict[str, Any]:
    """One check of all uplinks. The check by the clock alerts on a line that went down or came back.

    Each line remembers in downTold whether its outage was told, so an alert that could not go out is sent by a later
    check. A check by hand shows its results but sends nothing and is no failed minute: the next one by the clock does both."""
    with _check_lock:
        cfg = current_multi_wan(settings)
        before = {x.get("id"): x for x in cfg["isps"]}
        was_failover = cfg["failoverActive"]
        res = probe_multi_wan(cfg)
        changed = cfg["failoverActive"] != was_failover
        backups = ", ".join(x["name"] for x in cfg["isps"] if x.get("online") and x.get("role") != "primary")
        alerts = settings.get("alerts") if isinstance(settings.get("alerts"), dict) else {}
        wanted = bool(cfg["failoverAlert"] and alerts.get("enabled", True))
        for x in cfg["isps"]:
            old = before.get(x["id"]) or {}
            failed, told = int(old.get("failedInRow") or 0), old.get("downTold")
            if told is None:  # saved by an older version, which told at the second failed check
                told = failed >= _DOWN_AFTER
            if by_hand:
                x["failedInRow"] = 0 if x["online"] else failed
            elif x["online"] and told:
                sent = notify("wan_uplink_up", f"uplink-{x['id']}", x["name"], f"Internet uplink {x['name']} is back", now_iso()) if notify and wanted else None
                told = sent is False  # False: too soon after an equal alert, so the next check tries again
            elif x["failedInRow"] >= _DOWN_AFTER and not told and notify and wanted:
                text = f"Internet uplink {x['name']} does not answer ({x['probeHost']})"
                if x.get("role") == "primary" and backups:
                    text += f". Backup still up: {backups}"
                told = notify("wan_uplink_down", f"uplink-{x['id']}", x["name"], text, now_iso()) is not False
            changed = changed or told != bool(old.get("downTold"))
            x["downTold"] = told
        live = _keep_live(cfg)
        if save and (always_save or changed):
            save(lambda cur: cur.__setitem__("multiWan", _merge(get_multi_wan_config(cur), live)))
    return res


def start_wan_watch(data_dir: Path, stop_event: threading.Event, read_settings: Callable[[], Dict[str, Any]],
                    update_settings: Callable[[Any], Any], notify: Optional[Callable[..., Any]] = None,
                    log: Callable[[str], None] = print) -> None:
    """Checks the uplinks every minute and samples the ISP line every ten minutes, each only when it is switched on."""
    def loop() -> None:
        from lannoc_modules import is_module_enabled
        saved_at = sampled_at = 0.0
        while not stop_event.wait(_WATCH_SEC):
            now = time.monotonic()
            try:
                settings = read_settings()
                mw = get_multi_wan_config(settings)
                if mw["enabled"] and mw["isps"]:
                    due = now - saved_at >= _SAVE_SEC
                    run_multi_wan_check(settings, update_settings, notify, always_save=due)
                    saved_at = now if due else saved_at
                if now - sampled_at >= _SAMPLE_EVERY_SEC - 5 and is_module_enabled(data_dir, "stats") and _load_sla(data_dir)["autoSample"]:
                    sampled_at = now
                    capture_isp_evidence_probe(data_dir)
            except Exception as exc:
                log(f"Internet line check failed: {exc}")
    threading.Thread(target=loop, daemon=True, name="wan-watch").start()


# ── HTTP routes (modules/core/lannoc_router.py) ──────────────────────────────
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


def _route_multi_wan_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": current_multi_wan(req.settings())})


def _route_multi_wan_config(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_multi_wan_config(cur, body))})


def _route_multi_wan_probe(req: Any) -> None:
    req.send(200, run_multi_wan_check(req.settings(), req.update_settings, by_hand=True))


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
