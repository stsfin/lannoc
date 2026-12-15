"""LAN NOC v4.5 — Phase 4 Next-Wave NOC & Homelab Features (Pure Python Stdlib)

1. Local DNS / Reverse-Proxy Route Map (NPM, Traefik, Caddy, Cloudflare, Manual)
2. Smart Power-Off / Graceful Shutdown Sequencer (UPS Low-Battery Playbook)
3. Synthetic Endpoint & API Watchdog (HTTP + JSON + Keyword Assertions)
4. Interactive Physical Patch-Panel & Wall-Jack Cable Book (+ Printable Labels)
5. Local AI / Ollama NOC Copilot (100% Local Ollama / OpenAI-Compatible)
6. Firewall Rule & VLAN Matrix Visualizer (Inter-VLAN Matrix & ANY->ANY Warnings)
"""

from __future__ import annotations

import datetime
import html as html_lib
import json
import os
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional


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
    s = str(val or "").strip()
    if s.startswith("${ENV:") and s.endswith("}"):
        return os.environ.get(s[6:-1].strip(), "")
    return s


def _mask_secret(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if s.startswith("${ENV:"):
        return s
    if len(s) <= 6:
        return "••••••"
    return s[:3] + "••••" + s[-3:]


def _load_topology_nodes(topology_path: Path) -> List[Dict[str, Any]]:
    topo = _read_json(topology_path, {})
    return topo.get("nodes", []) if isinstance(topo, dict) else []


# =============================================================================
# 1. Local DNS / Reverse-Proxy Route Map
# =============================================================================

def _proxy_file(data_dir: Path) -> Path:
    return data_dir / "v45_proxy_routes.json"


def _match_node_for_ip(nodes: List[Dict[str, Any]], ip: str) -> Optional[Dict[str, Any]]:
    ip_s = str(ip or "").strip()
    if not ip_s:
        return None
    for n in nodes:
        if str(n.get("ip") or "").strip() == ip_s:
            return n
    return None


def list_proxy_routes(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    routes = _read_json(_proxy_file(data_dir), [])
    if not isinstance(routes, list):
        routes = []
    nodes = _load_topology_nodes(topology_path)
    enriched = []
    dangling_count = 0
    for r in routes:
        item = dict(r)
        node = _match_node_for_ip(nodes, item.get("targetIp", ""))
        if node:
            item["nodeId"] = node.get("id", "")
            item["nodeLabel"] = node.get("label") or node.get("name") or node.get("ip")
            item["nodeOnline"] = node.get("online", True)
        else:
            item["nodeOnline"] = None
        dangling = bool(
            item.get("portOk") is False
            or item.get("nodeOnline") is False
            or (isinstance(item.get("tlsDaysLeft"), (int, float)) and item["tlsDaysLeft"] < 14)
        )
        item["dangling"] = dangling
        if dangling:
            dangling_count += 1
        enriched.append(item)
    return {"ok": True, "routes": enriched, "total": len(enriched), "dangling": dangling_count}


def save_proxy_route(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    host = str(payload.get("hostname") or "").strip()
    target_ip = str(payload.get("targetIp") or "").strip()
    if not host or not target_ip:
        return {"ok": False, "error": "Hostname and target IP are required"}
    routes = _read_json(_proxy_file(data_dir), [])
    if not isinstance(routes, list):
        routes = []
    rid = str(payload.get("id") or "").strip() or f"pr-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": rid,
        "hostname": host,
        "targetIp": target_ip,
        "targetPort": int(payload.get("targetPort") or 80),
        "provider": str(payload.get("provider") or "manual").strip().lower(),
        "tls": bool(payload.get("tls", True)),
        "note": str(payload.get("note") or "").strip()[:160],
        "portOk": payload.get("portOk"),
        "tlsDaysLeft": payload.get("tlsDaysLeft"),
        "latencyMs": payload.get("latencyMs"),
        "lastCheck": payload.get("lastCheck", ""),
    }
    routes = [r for r in routes if r.get("id") != rid]
    routes.append(entry)
    _write_json(_proxy_file(data_dir), routes)
    return {"ok": True, "route": entry}


def delete_proxy_route(data_dir: Path, route_id: str) -> Dict[str, Any]:
    routes = _read_json(_proxy_file(data_dir), [])
    if not isinstance(routes, list):
        routes = []
    before = len(routes)
    routes = [r for r in routes if r.get("id") != route_id]
    _write_json(_proxy_file(data_dir), routes)
    return {"ok": True, "deleted": before - len(routes)}


def _probe_tcp(ip: str, port: int, timeout: float = 2.0) -> tuple[bool, int]:
    t0 = time.monotonic()
    try:
        with socket.create_connection((ip, int(port)), timeout=timeout):
            return True, int((time.monotonic() - t0) * 1000)
    except Exception:
        return False, int((time.monotonic() - t0) * 1000)


def _probe_tls_days(hostname: str, port: int = 443, timeout: float = 3.0) -> Optional[int]:
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with socket.create_connection((hostname, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = ssock.getpeercert()
                if not cert:
                    return None
                not_after = cert.get("notAfter")
                if not_after:
                    exp = datetime.datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(
                        tzinfo=datetime.timezone.utc
                    )
                    return int((exp - datetime.datetime.now(datetime.timezone.utc)).total_seconds() // 86400)
    except Exception:
        return None
    return None


def probe_proxy_routes(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    routes = _read_json(_proxy_file(data_dir), [])
    if not isinstance(routes, list):
        routes = []
    now = _now_iso()
    for r in routes:
        ok, ms = _probe_tcp(str(r.get("targetIp") or ""), int(r.get("targetPort") or 80), timeout=2.0)
        r["portOk"] = ok
        r["latencyMs"] = ms
        r["lastCheck"] = now
        if r.get("tls"):
            host = str(r.get("hostname") or "").split("://")[-1].split("/")[0].split(":")[0]
            days = _probe_tls_days(host, 443, timeout=2.5)
            if days is not None:
                r["tlsDaysLeft"] = days
    _write_json(_proxy_file(data_dir), routes)
    return list_proxy_routes(data_dir, topology_path)


def import_proxy_routes(
    data_dir: Path, provider: str, base_url: str, token: str, topology_path: Path
) -> Dict[str, Any]:
    prov = str(provider or "").strip().lower()
    url = str(base_url or "").strip().rstrip("/")
    tok = _resolve_secret(token)
    if not url:
        return {"ok": False, "error": "Provider API URL is required"}
    headers = {"Accept": "application/json", "User-Agent": "LAN-NOC/4.5"}
    if tok:
        headers["Authorization"] = f"Bearer {tok}"

    discovered: List[Dict[str, Any]] = []
    try:
        if prov == "npm":
            req = urllib.request.Request(f"{url}/api/nginx/proxy-hosts", headers=headers)
            with urllib.request.urlopen(req, timeout=8) as resp:
                items = json.loads(resp.read().decode("utf-8", "ignore"))
            for it in (items if isinstance(items, list) else []):
                for dom in (it.get("domain_names") or []):
                    discovered.append({
                        "hostname": dom,
                        "targetIp": str(it.get("forward_host") or ""),
                        "targetPort": int(it.get("forward_port") or 80),
                        "provider": "npm",
                        "tls": bool(it.get("certificate_id")),
                    })
        elif prov == "traefik":
            req = urllib.request.Request(f"{url}/api/http/routers", headers=headers)
            with urllib.request.urlopen(req, timeout=8) as resp:
                items = json.loads(resp.read().decode("utf-8", "ignore"))
            import re as _re
            for it in (items if isinstance(items, list) else []):
                rule = str(it.get("rule") or "")
                hosts = _re.findall(r"Host\(`([^`]+)`\)", rule)
                for h in hosts:
                    discovered.append({
                        "hostname": h,
                        "targetIp": urllib.parse.urlparse(url).hostname or "127.0.0.1",
                        "targetPort": 443 if it.get("tls") else 80,
                        "provider": "traefik",
                        "tls": bool(it.get("tls")),
                        "note": f"svc: {it.get('service', '')}",
                    })
        elif prov == "caddy":
            req = urllib.request.Request(f"{url}/config/apps/http/servers", headers=headers)
            with urllib.request.urlopen(req, timeout=8) as resp:
                servers = json.loads(resp.read().decode("utf-8", "ignore"))
            if isinstance(servers, dict):
                for _sname, sdata in servers.items():
                    for rt in (sdata.get("routes") or []):
                        hosts = []
                        for m in (rt.get("match") or []):
                            hosts.extend(m.get("host") or [])
                        dial = ""
                        for hnd in (rt.get("handle") or []):
                            for up in (hnd.get("upstreams") or []):
                                if up.get("dial"):
                                    dial = str(up["dial"])
                                    break
                        ip, port = (dial.split(":")[0], int(dial.split(":")[1])) if ":" in dial else (dial or "127.0.0.1", 80)
                        for h in hosts:
                            discovered.append({
                                "hostname": h, "targetIp": ip, "targetPort": port, "provider": "caddy", "tls": True
                            })
        else:
            return {"ok": False, "error": f"Unsupported auto-import provider: {prov} (use npm, traefik, or caddy)"}
    except Exception as exc:
        return {"ok": False, "error": f"Import failed ({prov}): {exc}"}

    existing = _read_json(_proxy_file(data_dir), [])
    if not isinstance(existing, list):
        existing = []
    by_host = {str(r.get("hostname") or "").lower(): r for r in existing}
    added = 0
    for d in discovered:
        hk = str(d.get("hostname") or "").lower()
        if hk and hk not in by_host and d.get("targetIp"):
            d["id"] = f"pr-{uuid.uuid4().hex[:8]}"
            existing.append(d)
            by_host[hk] = d
            added += 1
    _write_json(_proxy_file(data_dir), existing)
    res = list_proxy_routes(data_dir, topology_path)
    res["imported"] = added
    return res


# =============================================================================
# 2. Smart Power-Off / Graceful Shutdown Sequencer (UPS Low-Battery Playbook)
# =============================================================================

def _shutdown_file(data_dir: Path) -> Path:
    return data_dir / "v45_shutdown_seqs.json"


def list_shutdown_seqs(data_dir: Path) -> Dict[str, Any]:
    seqs = _read_json(_shutdown_file(data_dir), [])
    if not isinstance(seqs, list):
        seqs = []
    return {"ok": True, "sequences": seqs}


def save_shutdown_seq(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "error": "Sequence name is required"}
    steps_in = payload.get("steps") or []
    if not isinstance(steps_in, list) or not steps_in:
        return {"ok": False, "error": "At least one shutdown step is required"}
    clean_steps = []
    for st in steps_in[:30]:
        if not isinstance(st, dict):
            continue
        clean_steps.append({
            "label": str(st.get("label") or st.get("host") or "Step").strip()[:80],
            "method": str(st.get("method") or "ssh").strip().lower(),
            "host": str(st.get("host") or "").strip(),
            "user": str(st.get("user") or "root").strip(),
            "keyId": str(st.get("keyId") or "").strip(),
            "command": str(st.get("command") or "sudo shutdown -h now").strip()[:240],
            "webhookUrl": str(st.get("webhookUrl") or "").strip(),
            "delaySec": max(0, min(600, int(st.get("delaySec") or 0))),
        })
    seqs = _read_json(_shutdown_file(data_dir), [])
    if not isinstance(seqs, list):
        seqs = []
    sid = str(payload.get("id") or "").strip() or f"sd-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": sid,
        "name": name,
        "upsThresholdPct": max(5, min(90, int(payload.get("upsThresholdPct") or 20))),
        "enabled": bool(payload.get("enabled", True)),
        "steps": clean_steps,
        "updatedAt": _now_iso(),
    }
    seqs = [s for s in seqs if s.get("id") != sid]
    seqs.append(entry)
    _write_json(_shutdown_file(data_dir), seqs)
    return {"ok": True, "sequence": entry}


def delete_shutdown_seq(data_dir: Path, seq_id: str) -> Dict[str, Any]:
    seqs = _read_json(_shutdown_file(data_dir), [])
    if not isinstance(seqs, list):
        seqs = []
    before = len(seqs)
    seqs = [s for s in seqs if s.get("id") != seq_id]
    _write_json(_shutdown_file(data_dir), seqs)
    return {"ok": True, "deleted": before - len(seqs)}


def run_shutdown_seq(data_dir: Path, seq_id: str, dry_run: bool = True) -> Dict[str, Any]:
    seqs = _read_json(_shutdown_file(data_dir), [])
    seq = next((s for s in (seqs if isinstance(seqs, list) else []) if s.get("id") == seq_id), None)
    if not seq:
        return {"ok": False, "error": "Shutdown sequence not found"}
    logs: List[Dict[str, Any]] = []
    for idx, st in enumerate(seq.get("steps") or [], start=1):
        method = st.get("method", "ssh")
        host = st.get("host", "")
        delay = int(st.get("delaySec") or 0)
        if dry_run:
            logs.append({
                "step": idx,
                "label": st.get("label") or host,
                "method": method,
                "host": host,
                "delaySec": delay,
                "status": "dry-run",
                "detail": f"Would run {method} on {host or st.get('webhookUrl', '')} (wait {delay}s)",
            })
            continue
        if delay > 0:
            time.sleep(min(delay, 30))
        if method == "webhook" and st.get("webhookUrl"):
            try:
                req = urllib.request.Request(
                    st["webhookUrl"],
                    data=json.dumps({"event": "lan_noc_graceful_shutdown", "sequence": seq["name"], "step": st.get("label")}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=8) as resp:
                    logs.append({"step": idx, "label": st.get("label"), "status": "ok", "detail": f"HTTP {resp.status}"})
            except Exception as exc:
                logs.append({"step": idx, "label": st.get("label"), "status": "error", "detail": str(exc)})
        else:
            try:
                from lanmap_v41_features import run_remote_console  # type: ignore
                res = run_remote_console(
                    data_dir,
                    mode="ssh",
                    host=host,
                    user=st.get("user") or "root",
                    port=22,
                    key_id=st.get("keyId") or "",
                    script=st.get("command") or "sudo shutdown -h now",
                )
                logs.append({
                    "step": idx,
                    "label": st.get("label") or host,
                    "status": "ok" if res.get("exitCode") == 0 else "error",
                    "detail": (res.get("stdout") or res.get("stderr") or f"exit {res.get('exitCode')}")[:200],
                })
            except Exception as exc:
                logs.append({"step": idx, "label": st.get("label") or host, "status": "error", "detail": str(exc)})
    return {"ok": True, "sequence": seq["name"], "dryRun": bool(dry_run), "executedAt": _now_iso(), "steps": logs}


# =============================================================================
# 3. Synthetic Endpoint & API Watchdog (HTTP + JSON + Keyword Assertions)
# =============================================================================

def _watchdog_file(data_dir: Path) -> Path:
    return data_dir / "v45_watchdogs.json"


def list_watchdogs(data_dir: Path) -> Dict[str, Any]:
    wds = _read_json(_watchdog_file(data_dir), [])
    if not isinstance(wds, list):
        wds = []
    passing = sum(1 for w in wds if w.get("lastOk") is True)
    failing = sum(1 for w in wds if w.get("lastOk") is False)
    return {"ok": True, "watchdogs": wds, "total": len(wds), "passing": passing, "failing": failing}


def save_watchdog(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    url = str(payload.get("url") or "").strip()
    if not name or not url:
        return {"ok": False, "error": "Name and URL are required"}
    if not (url.startswith("http://") or url.startswith("https://")):
        url = "http://" + url
    wds = _read_json(_watchdog_file(data_dir), [])
    if not isinstance(wds, list):
        wds = []
    wid = str(payload.get("id") or "").strip() or f"wd-{uuid.uuid4().hex[:8]}"
    prev = next((w for w in wds if w.get("id") == wid), {})
    entry = {
        "id": wid,
        "name": name[:80],
        "url": url[:300],
        "expectedStatus": int(payload.get("expectedStatus") or 200),
        "keyword": str(payload.get("keyword") or "").strip()[:120],
        "jsonPath": str(payload.get("jsonPath") or "").strip()[:120],
        "timeoutSec": max(2, min(30, int(payload.get("timeoutSec") or 6))),
        "verifyTls": bool(payload.get("verifyTls", False)),
        "lastOk": prev.get("lastOk"),
        "lastStatus": prev.get("lastStatus"),
        "lastLatencyMs": prev.get("lastLatencyMs"),
        "lastError": prev.get("lastError", ""),
        "lastCheck": prev.get("lastCheck", ""),
        "history": prev.get("history", [])[-20:],
    }
    wds = [w for w in wds if w.get("id") != wid]
    wds.append(entry)
    _write_json(_watchdog_file(data_dir), wds)
    return {"ok": True, "watchdog": entry}


def delete_watchdog(data_dir: Path, wd_id: str) -> Dict[str, Any]:
    wds = _read_json(_watchdog_file(data_dir), [])
    if not isinstance(wds, list):
        wds = []
    before = len(wds)
    wds = [w for w in wds if w.get("id") != wd_id]
    _write_json(_watchdog_file(data_dir), wds)
    return {"ok": True, "deleted": before - len(wds)}


def _eval_json_path(obj: Any, expr: str) -> tuple[bool, str]:
    expr = expr.strip()
    if not expr:
        return True, ""
    if "=" in expr:
        path_part, expected = expr.split("=", 1)
        has_eq = True
    else:
        path_part, expected = expr, ""
        has_eq = False
    cur = obj
    for seg in path_part.strip().split("."):
        if isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
        elif isinstance(cur, list) and seg.isdigit() and int(seg) < len(cur):
            cur = cur[int(seg)]
        else:
            return False, f"JSON key '{path_part}' missing"
    if has_eq and str(cur).lower() != expected.strip().lower():
        return False, f"JSON '{path_part}'={cur!r} != {expected.strip()!r}"
    return True, ""


def run_watchdogs(data_dir: Path, wd_id: Optional[str] = None) -> Dict[str, Any]:
    wds = _read_json(_watchdog_file(data_dir), [])
    if not isinstance(wds, list):
        wds = []
    now = _now_iso()
    for w in wds:
        if wd_id and w.get("id") != wd_id:
            continue
        t0 = time.monotonic()
        ok = False
        status_code = 0
        err = ""
        try:
            ctx = None
            if str(w.get("url", "")).startswith("https://") and not w.get("verifyTls"):
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            req = urllib.request.Request(w["url"], headers={"User-Agent": "LAN-NOC-Watchdog/4.5"})
            try:
                with urllib.request.urlopen(req, timeout=int(w.get("timeoutSec") or 6), context=ctx) as resp:
                    status_code = resp.status
                    body = resp.read(262144).decode("utf-8", "ignore")
            except urllib.error.HTTPError as he:
                status_code = he.code
                body = he.read(65536).decode("utf-8", "ignore")
            exp_status = int(w.get("expectedStatus") or 200)
            if status_code != exp_status:
                err = f"HTTP {status_code} (expected {exp_status})"
            elif w.get("keyword") and w["keyword"] not in body:
                err = f"Keyword '{w['keyword']}' not found"
            elif w.get("jsonPath"):
                try:
                    jobj = json.loads(body)
                    jok, jerr = _eval_json_path(jobj, w["jsonPath"])
                    if not jok:
                        err = jerr
                    else:
                        ok = True
                except Exception as je:
                    err = f"Invalid JSON: {je}"
            else:
                ok = True
        except Exception as exc:
            err = str(exc)[:160]
        ms = int((time.monotonic() - t0) * 1000)
        w["lastOk"] = ok
        w["lastStatus"] = status_code
        w["lastLatencyMs"] = ms
        w["lastError"] = err
        w["lastCheck"] = now
        hist = list(w.get("history") or [])
        hist.append({"ts": now, "ok": ok, "ms": ms, "status": status_code})
        w["history"] = hist[-20:]
    _write_json(_watchdog_file(data_dir), wds)
    return list_watchdogs(data_dir)


# =============================================================================
# 4. Interactive Physical Patch-Panel & Wall-Jack Cable Book
# =============================================================================

def _cable_file(data_dir: Path) -> Path:
    return data_dir / "v45_cable_book.json"


def list_cable_book(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    entries = _read_json(_cable_file(data_dir), [])
    if not isinstance(entries, list):
        entries = []
    nodes = _load_topology_nodes(topology_path)
    by_id = {n.get("id"): n for n in nodes}
    enriched = []
    for e in entries:
        item = dict(e)
        nd = by_id.get(item.get("nodeId"))
        if nd:
            item["deviceLabel"] = nd.get("label") or nd.get("name") or nd.get("ip")
            item["deviceIp"] = nd.get("ip") or ""
            item["deviceOnline"] = nd.get("online", True)
        enriched.append(item)
    return {"ok": True, "entries": enriched, "total": len(enriched)}


def save_cable_entry(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    wall_jack = str(payload.get("wallJack") or "").strip()
    patch_port = str(payload.get("patchPort") or "").strip()
    if not wall_jack and not patch_port:
        return {"ok": False, "error": "Wall jack or patch panel port is required"}
    entries = _read_json(_cable_file(data_dir), [])
    if not isinstance(entries, list):
        entries = []
    cid = str(payload.get("id") or "").strip() or f"cb-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": cid,
        "room": str(payload.get("room") or "").strip()[:60],
        "wallJack": wall_jack[:40],
        "patchPanel": str(payload.get("patchPanel") or "PP-01").strip()[:40],
        "patchPort": patch_port[:40],
        "switchName": str(payload.get("switchName") or "").strip()[:60],
        "switchPort": str(payload.get("switchPort") or "").strip()[:40],
        "nodeId": str(payload.get("nodeId") or "").strip(),
        "deviceLabel": str(payload.get("deviceLabel") or "").strip()[:80],
        "cableType": str(payload.get("cableType") or "Cat6A").strip()[:30],
        "color": str(payload.get("color") or "Blue").strip()[:24],
        "vlan": str(payload.get("vlan") or "").strip()[:24],
        "note": str(payload.get("note") or "").strip()[:160],
    }
    entries = [e for e in entries if e.get("id") != cid]
    entries.append(entry)
    _write_json(_cable_file(data_dir), entries)
    return {"ok": True, "entry": entry}


def delete_cable_entry(data_dir: Path, entry_id: str) -> Dict[str, Any]:
    entries = _read_json(_cable_file(data_dir), [])
    if not isinstance(entries, list):
        entries = []
    before = len(entries)
    entries = [e for e in entries if e.get("id") != entry_id]
    _write_json(_cable_file(data_dir), entries)
    return {"ok": True, "deleted": before - len(entries)}


_CABLE_LABELS_I18N = {
    "en": ("LAN NOC — Patch-Panel & Wall-Jack Cable Labels", "Print", "Back", "No cable book entries yet."),
    "fi": ("LAN NOC — Ristikytkentä- & seinärasiakaapelitarrat", "Tulosta", "Takaisin", "Kaapelikirjassa ei ole vielä merkintöjä."),
    "sv": ("LAN NOC — Patchpanel- & vägguttagsetiketter", "Skriv ut", "Tillbaka", "Inga kabelposter ännu."),
    "de": ("LAN NOC — Patchpanel- & Wanddosen-Etiketten", "Drucken", "Zurück", "Noch keine Kabeleinträge vorhanden."),
    "fr": ("LAN NOC — Étiquettes Patch-Panel & Prises", "Imprimer", "Retour", "Aucune entrée de câblage pour le moment."),
    "es": ("LAN NOC — Etiquetas de Patch-Panel y Tomas", "Imprimir", "Volver", "Aún no hay registros de cables."),
    "it": ("LAN NOC — Etichette Patch-Panel e Prese", "Stampa", "Indietro", "Nessuna voce nel registro cavi."),
    "pt": ("LAN NOC — Etiquetas Patch-Panel e Tomadas", "Imprimir", "Voltar", "Nenhum registro de cabo ainda."),
    "nl": ("LAN NOC — Patchpanel- & wanddooslabels", "Afdrukken", "Terug", "Nog geen kabelvermeldingen."),
    "pl": ("LAN NOC — Etykiety patchpanelu i gniazd", "Drukuj", "Wstecz", "Brak wpisów w książce kabli."),
    "ja": ("LAN NOC — パッチパネル & 壁コンセントラベル", "印刷", "戻る", "配線台帳にまだ項目がありません。"),
    "ko": ("LAN NOC — 패치 패널 및 벽면 잭 라벨", "인쇄", "뒤로", "케이블 북 항목이 아직 없습니다."),
}


def build_cable_book_labels_html(data_dir: Path, lang: str = "en") -> str:
    entries = _read_json(_cable_file(data_dir), [])
    if not isinstance(entries, list):
        entries = []
    use_lang = (lang or "en").strip().lower()
    title_txt, print_txt, back_txt, empty_txt = _CABLE_LABELS_I18N.get(use_lang, _CABLE_LABELS_I18N["en"])
    cards = []
    for e in entries:
        cards.append(
            f"<div class='lbl'>"
            f"<div class='top'><b>{html_lib.escape(e.get('wallJack') or '—')}</b>"
            f"<span>{html_lib.escape(e.get('cableType') or '')} {html_lib.escape(e.get('vlan') or '')}</span></div>"
            f"<div class='mid'>{html_lib.escape(e.get('patchPanel') or '')} / {html_lib.escape(e.get('patchPort') or '')}"
            f" → {html_lib.escape(e.get('switchName') or '')} {html_lib.escape(e.get('switchPort') or '')}</div>"
            f"<div class='bot'>{html_lib.escape(e.get('room') or '')} · {html_lib.escape(e.get('deviceLabel') or '')}</div>"
            f"</div>"
        )
    body = "".join(cards) or f"<p>{html_lib.escape(empty_txt)}</p>"
    return f"""<!doctype html>
<html lang="{html_lib.escape(use_lang)}"><head><meta charset="utf-8"><title>{html_lib.escape(title_txt)}</title>
<style>
body{{font-family:system-ui,Segoe UI,sans-serif;margin:18px;color:#0f172a}}
.head{{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:14px;flex-wrap:wrap}}
.acts{{display:flex;gap:8px}}
.btn{{padding:6px 14px;cursor:pointer;border:1px solid #cbd5e1;border-radius:7px;background:#f8fafc;color:#0f172a;font-weight:600;text-decoration:none;font-size:13px}}
.btn.pri{{background:#0284c7;border-color:#0284c7;color:#fff}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}}
.lbl{{border:1.5px dashed #334155;border-radius:6px;padding:8px 10px;page-break-inside:avoid}}
.top{{display:flex;justify-content:space-between;font-size:13px;margin-bottom:3px}}
.mid{{font-family:ui-monospace,Consolas,monospace;font-size:11px;color:#1e293b}}
.bot{{font-size:10.5px;color:#475569;margin-top:3px}}
@media print{{.no-print{{display:none}}}}
</style></head><body>
<div class="head"><h2 style="margin:0">🔌 {html_lib.escape(title_txt)}</h2>
<div class="acts no-print">
  <button class="btn" onclick="if(window.opener){{window.close();}}else if(history.length>1){{history.back();}}else{{location.href='/';}}">← {html_lib.escape(back_txt)}</button>
  <button class="btn pri" onclick="window.print()">🖨️ {html_lib.escape(print_txt)}</button>
</div></div>
<div class="grid">{body}</div>
</body></html>"""


# =============================================================================
# 5. Local AI / Ollama NOC Copilot (Optional, 100% Local)
# =============================================================================

def _ai_file(data_dir: Path) -> Path:
    return data_dir / "v45_ai_copilot.json"


_DEFAULT_AI_CFG = {
    "enabled": False,
    "provider": "ollama",
    "baseUrl": "http://127.0.0.1:11434",
    "model": "llama3.2",
    "apiKey": "",
    "systemPrompt": "You are LAN NOC Copilot, a concise local network operations assistant. Answer using the provided live LAN topology, events, and monitor context.",
    "includeContext": True,
    "responseLanguage": "auto",
    "summarizeTerminalSessions": False,
}

_AI_LANG_NAMES: Dict[str, str] = {
    "en": "English", "fi": "Finnish", "sv": "Swedish", "de": "German",
    "fr": "French", "es": "Spanish", "pt": "Portuguese", "it": "Italian",
    "nl": "Dutch", "da": "Danish", "nb": "Norwegian", "is": "Icelandic",
    "pl": "Polish", "cs": "Czech", "sk": "Slovak", "sl": "Slovenian",
    "hu": "Hungarian", "et": "Estonian", "lv": "Latvian", "lt": "Lithuanian",
    "el": "Greek", "bg": "Bulgarian", "uk": "Ukrainian", "sr": "Serbian",
    "sq": "Albanian", "ga": "Irish", "mt": "Maltese", "hi": "Hindi",
    "th": "Thai", "ko": "Korean", "ja": "Japanese",
}


def resolve_ai_language_instruction(resp_lang: str, ui_lang: str = "en") -> str:
    code = str(resp_lang or "auto").strip().lower()
    if code in ("", "auto"):
        code = str(ui_lang or "en").strip().lower()
    name = _AI_LANG_NAMES.get(code)
    if not name:
        return ""
    if code == "en":
        return "LANGUAGE RULE: Always write all responses, labels, titles, and summaries in English. Never switch to an unrelated language."
    return (
        f"LANGUAGE RULE: The user's configured language is {name}. "
        f"Always write all responses, flow names, node labels, and summaries strictly in {name} "
        f"(only fall back to English if the user explicitly writes their prompt in English). "
        f"Never guess or switch to any other unrelated language (such as Italian, Spanish, or French)."
    )


def get_ai_config(data_dir: Path, redact: bool = True) -> Dict[str, Any]:
    raw = _read_json(_ai_file(data_dir), {})
    cfg = dict(_DEFAULT_AI_CFG)
    if isinstance(raw, dict):
        cfg.update(raw)
    if redact:
        has_key = bool(str(cfg.get("apiKey") or "").strip())
        cfg["hasApiKey"] = has_key
        cfg["apiKeyMasked"] = _mask_secret(cfg.get("apiKey", ""))
        cfg["apiKey"] = ""
    return {"ok": True, "config": cfg}


def save_ai_config(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_ai_config(data_dir, redact=False)["config"]
    cur["enabled"] = bool(payload.get("enabled", cur.get("enabled", False)))
    cur["provider"] = str(payload.get("provider") or cur.get("provider") or "ollama").strip().lower()
    if cur["provider"] not in ("ollama", "openai"):
        cur["provider"] = "ollama"
    cur["baseUrl"] = str(payload.get("baseUrl") or cur.get("baseUrl") or "http://127.0.0.1:11434").strip().rstrip("/")
    cur["model"] = str(payload.get("model") or cur.get("model") or "llama3.2").strip()
    if payload.get("clearApiKey"):
        cur["apiKey"] = ""
    elif str(payload.get("apiKey") or "").strip():
        cur["apiKey"] = str(payload["apiKey"]).strip()
    if "systemPrompt" in payload:
        cur["systemPrompt"] = str(payload.get("systemPrompt") or _DEFAULT_AI_CFG["systemPrompt"]).strip()[:1200]
    if "includeContext" in payload:
        cur["includeContext"] = bool(payload["includeContext"])
    if "summarizeTerminalSessions" in payload:
        cur["summarizeTerminalSessions"] = bool(payload["summarizeTerminalSessions"])
    if "responseLanguage" in payload:
        rl = str(payload.get("responseLanguage") or "auto").strip().lower()
        cur["responseLanguage"] = rl if (rl == "auto" or rl in _AI_LANG_NAMES) else "auto"
    _write_json(_ai_file(data_dir), cur)
    return get_ai_config(data_dir, redact=True)


def list_ai_models(
    data_dir: Path, base_url: Optional[str] = None, provider: Optional[str] = None, api_key: Optional[str] = None
) -> Dict[str, Any]:
    cfg = get_ai_config(data_dir, redact=False)["config"]
    prov = (provider or cfg["provider"]).strip().lower()
    url = (base_url or cfg["baseUrl"]).strip().rstrip("/")
    key = _resolve_secret(api_key if api_key else cfg.get("apiKey", ""))
    headers = {"Accept": "application/json", "User-Agent": "LAN-NOC/4.5"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    try:
        endpoint = f"{url}/api/tags" if prov == "ollama" else f"{url}/v1/models"
        req = urllib.request.Request(endpoint, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))
        if prov == "ollama":
            models = [m.get("name") for m in (data.get("models") or []) if m.get("name")]
        else:
            models = [m.get("id") for m in (data.get("data") or []) if m.get("id")]
        return {"ok": True, "models": models, "provider": prov, "baseUrl": url}
    except Exception as exc:
        return {"ok": False, "error": f"Could not reach {prov} at {url}: {exc}", "models": []}


def _build_noc_context(data_dir: Path, topology_path: Path, history_path: Path) -> str:
    nodes = _load_topology_nodes(topology_path)
    online = [n for n in nodes if n.get("online", True) is not False]
    offline = [n for n in nodes if n.get("online") is False]
    off_list = ", ".join(f"{n.get('label') or n.get('id')} ({n.get('ip') or 'no-ip'})" for n in offline[:20]) or "None"
    port_nodes = []
    for n in nodes:
        svcs = n.get("services") or []
        if svcs:
            ports = ",".join(str(s.get("port") or s.get("name") or "") for s in svcs[:8])
            port_nodes.append(f"{n.get('label') or n.get('ip')}[{ports}]")
    hist = _read_json(history_path, {})
    events = (hist.get("events") or [])[-12:] if isinstance(hist, dict) else []
    ev_lines = "; ".join(f"{e.get('kind')}:{e.get('label') or e.get('nodeId')}({e.get('ts', '')[:16]})" for e in events) or "None"
    pr = list_proxy_routes(data_dir, topology_path)
    wd = list_watchdogs(data_dir)
    return (
        f"LIVE LAN NOC CONTEXT ({_now_iso()}):\n"
        f"- Total devices: {len(nodes)} (Online: {len(online)}, Offline: {len(offline)})\n"
        f"- Offline devices: {off_list}\n"
        f"- Devices with monitored services/ports: {', '.join(port_nodes[:25]) or 'None'}\n"
        f"- Recent network events: {ev_lines}\n"
        f"- Reverse-proxy routes: {pr['total']} total, {pr['dangling']} dangling\n"
        f"- Synthetic watchdogs: {wd['total']} total, {wd['passing']} passing, {wd['failing']} failing\n"
    )


def _ai_request(prov: str, url: str, model: str, key: str, chat_msgs: List[Dict[str, str]], timeout: int = 180) -> str:
    """One chat completion against Ollama (/api/chat) or an OpenAI-compatible server; returns the reply text."""
    headers = {"Content-Type": "application/json", "User-Agent": "LAN-NOC/4.5"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if prov == "ollama":
        endpoint = f"{url}/api/chat"
        payload_obj = {"model": model, "messages": chat_msgs, "stream": False, "think": False}
        req = urllib.request.Request(endpoint, data=json.dumps(payload_obj).encode("utf-8"), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", "ignore"))
        except urllib.error.HTTPError as he:
            if he.code == 400:
                payload_obj.pop("think", None)
                req2 = urllib.request.Request(endpoint, data=json.dumps(payload_obj).encode("utf-8"), headers=headers, method="POST")
                with urllib.request.urlopen(req2, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8", "ignore"))
            else:
                raise
        return (data.get("message") or {}).get("content") or ""
    endpoint = f"{url}/v1/chat/completions"
    body = json.dumps({"model": model, "messages": chat_msgs, "temperature": 0.2}).encode("utf-8")
    req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", "ignore"))
    choices = data.get("choices") or []
    return ((choices[0].get("message") or {}).get("content") or "") if choices else ""


def ai_complete(data_dir: Path, system: str, user: str, ui_lang: str = "en", timeout: int = 180) -> Dict[str, Any]:
    """A single task for the configured Local AI (no NOC context, no chat history), e.g. a session summary."""
    cfg = get_ai_config(data_dir, redact=False)["config"]
    if not cfg.get("enabled"):
        return {"ok": False, "error": "Local AI is switched off. Enable it in Settings → Local AI & Copilot."}
    lang_instr = resolve_ai_language_instruction(cfg.get("responseLanguage", "auto"), ui_lang=ui_lang)
    msgs = [{"role": "system", "content": "\n\n".join(x for x in (system, lang_instr) if x)}, {"role": "user", "content": user}]
    t0 = time.monotonic()
    try:
        reply = _ai_request(cfg["provider"], cfg["baseUrl"].rstrip("/"), cfg["model"], _resolve_secret(cfg.get("apiKey", "")), msgs, timeout=timeout)
    except Exception as exc:
        return {"ok": False, "error": f"AI request failed ({cfg['provider']} @ {cfg['baseUrl']}): {exc}"}
    return {"ok": True, "reply": (reply or "").strip(), "model": cfg["model"], "provider": cfg["provider"], "latencyMs": int((time.monotonic() - t0) * 1000)}


def chat_ai_copilot(
    data_dir: Path,
    topology_path: Path,
    history_path: Path,
    prompt: str,
    messages: Optional[List[Dict[str, str]]] = None,
    ui_lang: str = "en",
) -> Dict[str, Any]:
    cfg = get_ai_config(data_dir, redact=False)["config"]
    if not cfg.get("enabled"):
        return {"ok": False, "error": "Local AI / Ollama Copilot is disabled. Enable it in Settings → AI / Ollama Copilot."}
    q = str(prompt or "").strip()
    if not q:
        return {"ok": False, "error": "Prompt is empty"}
    prov = cfg["provider"]
    url = cfg["baseUrl"].rstrip("/")
    model = cfg["model"]
    key = _resolve_secret(cfg.get("apiKey", ""))
    sys_prompt = cfg.get("systemPrompt") or _DEFAULT_AI_CFG["systemPrompt"]
    lang_instr = resolve_ai_language_instruction(cfg.get("responseLanguage", "auto"), ui_lang=ui_lang)
    ctx_summary = _build_noc_context(data_dir, topology_path, history_path) if cfg.get("includeContext", True) else ""
    full_sys = "\n\n".join(p for p in (sys_prompt, lang_instr, ctx_summary) if p).strip()

    chat_msgs: List[Dict[str, str]] = [{"role": "system", "content": full_sys}]
    if isinstance(messages, list):
        for m in messages[-8:]:
            if isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content"):
                chat_msgs.append({"role": m["role"], "content": str(m["content"])[:2000]})
    chat_msgs.append({"role": "user", "content": q[:3000]})

    t0 = time.monotonic()
    try:
        reply = _ai_request(prov, url, model, key, chat_msgs)
        return {
            "ok": True,
            "reply": reply.strip() or "(Empty response from model)",
            "model": model,
            "provider": prov,
            "latencyMs": int((time.monotonic() - t0) * 1000),
        }
    except Exception as exc:
        return {"ok": False, "error": f"AI request failed ({prov} @ {url}): {exc}"}


# =============================================================================
# 6. Firewall Rule & VLAN Matrix Visualizer
# =============================================================================

def _fw_file(data_dir: Path) -> Path:
    return data_dir / "v45_fw_matrix.json"


def _discover_vlans(topology_path: Path, rules: List[Dict[str, Any]]) -> List[str]:
    vlans = set()
    for n in _load_topology_nodes(topology_path):
        v = str(n.get("vlan") or "").strip()
        if v:
            vlans.add(v if v.upper().startswith("VLAN") else f"VLAN {v}")
    for r in rules:
        for k in ("srcVlan", "dstVlan"):
            v = str(r.get(k) or "").strip()
            if v and v.upper() != "ANY":
                vlans.add(v)
    if not vlans:
        vlans = {"LAN (VLAN 1)", "IoT (VLAN 20)", "Guest (VLAN 30)", "Servers (VLAN 10)"}
    return sorted(vlans)


def get_fw_matrix(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    rules = _read_json(_fw_file(data_dir), [])
    if not isinstance(rules, list):
        rules = []
    vlans = _discover_vlans(topology_path, rules)
    warnings = []
    for r in rules:
        src = str(r.get("srcVlan") or "").upper()
        dst = str(r.get("dstVlan") or "").upper()
        act = str(r.get("action") or "").lower()
        ports = str(r.get("ports") or "ANY").upper()
        if act == "allow" and (src == "ANY" or dst == "ANY") and ports in ("", "ANY", "*"):
            warnings.append(f"Overly permissive rule: {r.get('srcVlan')} → {r.get('dstVlan')} ALLOW ANY")
        elif act == "allow" and "GUEST" in src and ("LAN" in dst or "SERVER" in dst or "MGMT" in dst):
            warnings.append(f"Risky rule: Guest VLAN allowed into {r.get('dstVlan')}")
    return {"ok": True, "vlans": vlans, "rules": rules, "warnings": warnings}


def save_fw_rule(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    src = str(payload.get("srcVlan") or "").strip()
    dst = str(payload.get("dstVlan") or "").strip()
    if not src or not dst:
        return {"ok": False, "error": "Source VLAN and Destination VLAN are required"}
    action = str(payload.get("action") or "allow").strip().lower()
    if action not in ("allow", "limited", "block"):
        action = "allow"
    rules = _read_json(_fw_file(data_dir), [])
    if not isinstance(rules, list):
        rules = []
    rid = str(payload.get("id") or "").strip() or f"fw-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": rid,
        "srcVlan": src[:48],
        "dstVlan": dst[:48],
        "action": action,
        "ports": str(payload.get("ports") or ("ANY" if action == "allow" else "")).strip()[:80],
        "source": str(payload.get("source") or "manual").strip()[:32],
        "note": str(payload.get("note") or "").strip()[:140],
    }
    rules = [r for r in rules if r.get("id") != rid]
    rules.append(entry)
    _write_json(_fw_file(data_dir), rules)
    return {"ok": True, "rule": entry}


def delete_fw_rule(data_dir: Path, rule_id: str) -> Dict[str, Any]:
    rules = _read_json(_fw_file(data_dir), [])
    if not isinstance(rules, list):
        rules = []
    before = len(rules)
    rules = [r for r in rules if r.get("id") != rule_id]
    _write_json(_fw_file(data_dir), rules)
    return {"ok": True, "deleted": before - len(rules)}


def seed_fw_matrix(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    rules = _read_json(_fw_file(data_dir), [])
    if not isinstance(rules, list):
        rules = []
    if not rules:
        vlans = _discover_vlans(topology_path, [])
        seed = [
            {"id": "fw-seed-1", "srcVlan": vlans[0], "dstVlan": vlans[-1], "action": "allow", "ports": "ANY", "source": "auto", "note": "Admin/LAN to Servers"},
            {"id": "fw-seed-2", "srcVlan": "IoT (VLAN 20)", "dstVlan": vlans[0], "action": "block", "ports": "ALL", "source": "auto", "note": "Isolate IoT from LAN"},
            {"id": "fw-seed-3", "srcVlan": "IoT (VLAN 20)", "dstVlan": "Servers (VLAN 10)", "action": "limited", "ports": "TCP 8123, 1883", "source": "auto", "note": "Home Assistant & MQTT only"},
            {"id": "fw-seed-4", "srcVlan": "Guest (VLAN 30)", "dstVlan": vlans[0], "action": "block", "ports": "ALL", "source": "auto", "note": "Guest isolation"},
        ]
        _write_json(_fw_file(data_dir), seed)
    return get_fw_matrix(data_dir, topology_path)
