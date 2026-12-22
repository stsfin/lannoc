"""Reverse proxy routes, endpoint watchdogs, and cable/patch-panel book with printable labels.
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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from lannoc_cert_info import days_left, decode_certificate
from lannoc_common import first_node_ip, kept_url, node_ips, url_without_secrets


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
        if ip_s in node_ips(n):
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
            item["nodeLabel"] = node.get("label") or node.get("name") or first_node_ip(node)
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
                return days_left(decode_certificate(ssock.getpeercert(binary_form=True)))
    except Exception:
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
            r["tlsDaysLeft"] = _probe_tls_days(host, 443, timeout=2.5)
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
# 3. Synthetic Endpoint & API Watchdog (HTTP + JSON + Keyword Assertions)
# =============================================================================

def _watchdog_file(data_dir: Path) -> Path:
    return data_dir / "v45_watchdogs.json"


_WD_LOCK = threading.Lock()  # a round of checks takes seconds; what was saved or removed meanwhile must stay so
_WD_EVERY_SEC = 300
_WD_FAILS_BEFORE_ALERT = 2
_notify: Optional[Callable[..., Any]] = None  # AlertDispatcher.notify(kind, node_id, label, detail, ts)


def list_watchdogs(data_dir: Path) -> Dict[str, Any]:
    wds = _read_json(_watchdog_file(data_dir), [])
    if not isinstance(wds, list):
        wds = []
    passing = sum(1 for w in wds if w.get("lastOk") is True)
    failing = sum(1 for w in wds if w.get("lastOk") is False)
    shown = [{**w, "url": url_without_secrets(w.get("url"))} for w in wds]
    return {"ok": True, "watchdogs": shown, "total": len(wds), "passing": passing, "failing": failing}


def save_watchdog(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    url = str(payload.get("url") or "").strip()
    if not name or not url:
        return {"ok": False, "error": "Name and URL are required"}
    if not (url.startswith("http://") or url.startswith("https://")):
        url = "http://" + url
    wid = str(payload.get("id") or "").strip() or f"wd-{uuid.uuid4().hex[:8]}"
    with _WD_LOCK:
        entry = _save_watchdog_entry(data_dir, wid, name, url, payload)
    return {"ok": True, "watchdog": {**entry, "url": url_without_secrets(entry["url"])}}


def _save_watchdog_entry(data_dir: Path, wid: str, name: str, url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    wds = _read_json(_watchdog_file(data_dir), [])
    if not isinstance(wds, list):
        wds = []
    prev = next((w for w in wds if w.get("id") == wid), {})
    entry = {
        "id": wid,
        "name": name[:80],
        "url": kept_url(url, prev.get("url"))[:600],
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
        "fails": prev.get("fails", 0),
        "alerted": prev.get("alerted", False),
    }
    wds = [w for w in wds if w.get("id") != wid]
    wds.append(entry)
    _write_json(_watchdog_file(data_dir), wds)
    return entry


def delete_watchdog(data_dir: Path, wd_id: str) -> Dict[str, Any]:
    with _WD_LOCK:
        wds = _read_json(_watchdog_file(data_dir), [])
        if not isinstance(wds, list):
            wds = []
        before = len(wds)
        wds = [w for w in wds if w.get("id") != wd_id]
        _write_json(_watchdog_file(data_dir), wds)
    if len(wds) < before:
        _close_ticket(data_dir, wd_id)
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


def _check(w: Dict[str, Any]) -> Dict[str, Any]:
    """One request, judged by status, keyword and JSON path."""
    t0 = time.monotonic()
    ok, status_code, err = False, 0, ""
    try:
        ctx = None
        if str(w.get("url", "")).startswith("https://") and not w.get("verifyTls"):
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(w["url"], headers={"User-Agent": "Z9-Watchdog/1.0"})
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
                ok, err = _eval_json_path(json.loads(body), w["jsonPath"])
            except ValueError as je:
                err = f"Invalid JSON: {je}"
        else:
            ok = True
    except Exception as exc:
        err = str(exc)[:160]
    return {"ok": ok, "status": status_code, "ms": int((time.monotonic() - t0) * 1000), "err": err}


def _close_ticket(data_dir: Path, wd_id: str) -> None:
    from lannoc_psa_ext import resolve_alert_autoclose
    resolve_alert_autoclose(data_dir, f"watchdog:{wd_id}")


def run_watchdogs(data_dir: Path, wd_id: Optional[str] = None) -> Dict[str, Any]:
    """Runs the checks. Two failures in a row open a ticket and send an alert; the ticket closes when the check passes."""
    wds = _read_json(_watchdog_file(data_dir), [])
    wds = [w for w in wds if isinstance(w, dict) and (not wd_id or w.get("id") == wd_id)] if isinstance(wds, list) else []
    if not wds:
        return list_watchdogs(data_dir)
    with ThreadPoolExecutor(max_workers=min(8, len(wds))) as pool:
        got = {(w.get("id"), w.get("url")): res for w, res in zip(wds, pool.map(_check, wds))}
    now = _now_iso()
    failed: List[Dict[str, Any]] = []
    recovered: List[str] = []
    with _WD_LOCK:
        cur = _read_json(_watchdog_file(data_dir), [])
        for w in cur:
            res = got.get((w.get("id"), w.get("url")))
            if res is None:
                continue
            w.update(lastOk=res["ok"], lastStatus=res["status"], lastLatencyMs=res["ms"], lastError=res["err"], lastCheck=now)
            w["history"] = [*(w.get("history") or []), {"ts": now, "ok": res["ok"], "ms": res["ms"], "status": res["status"]}][-20:]
            w["fails"] = 0 if res["ok"] else int(w.get("fails") or 0) + 1
            if res["ok"] and w.get("alerted"):
                w["alerted"] = False
                recovered.append(str(w["id"]))
            elif w["fails"] >= _WD_FAILS_BEFORE_ALERT and not w.get("alerted"):
                w["alerted"] = True
                failed.append(dict(w))
        _write_json(_watchdog_file(data_dir), cur)
    for w in failed:
        from lannoc_psa_ext import ingest_alert_dedup
        text = f"Watchdog {w['name']} is failing: {w['lastError']}"
        ingest_alert_dedup(data_dir, f"watchdog:{w['id']}", text, "high",
                           i18n={"title_key": "v45TkWatchdog", "title_params": {"name": w["name"], "error": w["lastError"]}})
        if _notify:
            _notify("service_down", str(w["id"]), w["name"], text, now)
    for rid in recovered:
        _close_ticket(data_dir, rid)
    return list_watchdogs(data_dir)


def start_watchdog_checks(data_dir: Path, stop_event: threading.Event, notify: Optional[Callable[..., Any]] = None, log: Callable[[str], None] = print) -> None:
    """Runs the watchdogs every five minutes; before, only the button did."""
    global _notify
    _notify = notify

    def loop() -> None:
        from lannoc_modules import is_module_enabled
        while not stop_event.wait(_WD_EVERY_SEC):
            try:
                if is_module_enabled(data_dir, "services_view"):
                    run_watchdogs(data_dir)
            except Exception as exc:
                log(f"Watchdog check failed: {exc}")
    threading.Thread(target=loop, daemon=True, name="watchdogs").start()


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
            item["deviceLabel"] = nd.get("label") or nd.get("name") or first_node_ip(nd)
            item["deviceIp"] = first_node_ip(nd)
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
    "en": ("Z9 Control Center — Patch-Panel & Wall-Jack Cable Labels", "Print", "Back", "No cable book entries yet."),
    "fi": ("Z9 Control Center — Ristikytkentä- & seinärasiakaapelitarrat", "Tulosta", "Takaisin", "Kaapelikirjassa ei ole vielä merkintöjä."),
    "sv": ("Z9 Control Center — Patchpanel- & vägguttagsetiketter", "Skriv ut", "Tillbaka", "Inga kabelposter ännu."),
    "de": ("Z9 Control Center — Patchpanel- & Wanddosen-Etiketten", "Drucken", "Zurück", "Noch keine Kabeleinträge vorhanden."),
    "fr": ("Z9 Control Center — Étiquettes Patch-Panel & Prises", "Imprimer", "Retour", "Aucune entrée de câblage pour le moment."),
    "es": ("Z9 Control Center — Etiquetas de Patch-Panel y Tomas", "Imprimir", "Volver", "Aún no hay registros de cables."),
    "it": ("Z9 Control Center — Etichette Patch-Panel e Prese", "Stampa", "Indietro", "Nessuna voce nel registro cavi."),
    "pt": ("Z9 Control Center — Etiquetas Patch-Panel e Tomadas", "Imprimir", "Voltar", "Nenhum registro de cabo ainda."),
    "nl": ("Z9 Control Center — Patchpanel- & wanddooslabels", "Afdrukken", "Terug", "Nog geen kabelvermeldingen."),
    "pl": ("Z9 Control Center — Etykiety patchpanelu i gniazd", "Drukuj", "Wstecz", "Brak wpisów w książce kabli."),
    "ja": ("Z9 Control Center — パッチパネル & 壁コンセントラベル", "印刷", "戻る", "配線台帳にまだ項目がありません。"),
    "ko": ("Z9 Control Center — 패치 패널 및 벽면 잭 라벨", "인쇄", "뒤로", "케이블 북 항목이 아직 없습니다."),
    "bg": ("Z9 Control Center — Етикети за пач панели и стенни розетки", "Печат", "Назад", "Все още няма записи за кабели."),
    "cs": ("Z9 Control Center — Štítky patch panelů a zásuvek", "Tisk", "Zpět", "Zatím žádné záznamy kabelů."),
    "da": ("Z9 Control Center — Etiketter til patchpaneler og vægstik", "Udskriv", "Tilbage", "Ingen kabler registreret endnu."),
    "el": ("Z9 Control Center — Ετικέτες patch panel και πριζών", "Εκτύπωση", "Πίσω", "Δεν υπάρχουν ακόμη καταχωρίσεις καλωδίων."),
    "et": ("Z9 Control Center — Paneeli- ja seinapesade kaablisildid", "Prindi", "Tagasi", "Kaablikirjeid veel pole."),
    "ga": ("Z9 Control Center — Lipéid cáblaí do phainéil agus soicéid balla", "Priontáil", "Ar ais", "Níl aon iontráil cábla fós ann."),
    "hi": ("Z9 Control Center — पैच पैनल और वॉल जैक केबल लेबल", "प्रिंट करें", "वापस", "अभी कोई केबल प्रविष्टि नहीं है।"),
    "hu": ("Z9 Control Center — Patch panel és fali aljzat kábelcímkék", "Nyomtatás", "Vissza", "Még nincs kábelbejegyzés."),
    "is": ("Z9 Control Center — Merkimiðar fyrir tengibretti og veggtengla", "Prenta", "Til baka", "Engar kapalfærslur enn."),
    "lt": ("Z9 Control Center — Komutacinių skydų ir sieninių lizdų etiketės", "Spausdinti", "Atgal", "Kabelių įrašų dar nėra."),
    "lv": ("Z9 Control Center — Komutācijas paneļu un sienas ligzdu uzlīmes", "Drukāt", "Atpakaļ", "Vēl nav kabeļu ierakstu."),
    "mt": ("Z9 Control Center — Tikketti tal-kejbils għal patch panels u sokits", "Ipprintja", "Lura", "Għad m'hemmx kejbils irreġistrati."),
    "nb": ("Z9 Control Center — Etiketter for patchpaneler og veggkontakter", "Skriv ut", "Tilbake", "Ingen kabler registrert ennå."),
    "sk": ("Z9 Control Center — Štítky patch panelov a zásuviek", "Tlačiť", "Späť", "Zatiaľ žiadne záznamy káblov."),
    "sl": ("Z9 Control Center — Nalepke za priključne plošče in stenske vtičnice", "Natisni", "Nazaj", "Vnosov kablov še ni."),
    "sq": ("Z9 Control Center — Etiketa për patch panele dhe priza muri", "Printo", "Kthehu", "Ende nuk ka kabllo të regjistruara."),
    "sr": ("Z9 Control Center — Налепнице за печ панеле и зидне утичнице", "Штампај", "Назад", "Још нема уноса каблова."),
    "th": ("Z9 Control Center — ป้ายสายสำหรับแผงพักสายและเต้ารับผนัง", "พิมพ์", "กลับ", "ยังไม่มีรายการสายเคเบิล"),
    "uk": ("Z9 Control Center — Етикетки для патч-панелей і настінних розеток", "Друк", "Назад", "Записів про кабелі ще немає."),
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


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v45_proxy_list(req: Any) -> None:
    req.send(200, list_proxy_routes(req.data_dir, req.topology_path()))


def route_v45_proxy_save(req: Any) -> None:
    req.send(200, save_proxy_route(req.data_dir, req.body()))


def route_v45_proxy_delete(req: Any) -> None:
    req.send(200, delete_proxy_route(req.data_dir, str(req.body().get("id") or "")))


def route_v45_proxy_probe(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, probe_proxy_routes(req.data_dir, req.topology_path()))


def route_v45_proxy_import(req: Any) -> None:
    body = req.body()
    req.send(200, import_proxy_routes(
        req.data_dir,
        str(body.get("provider") or ""),
        str(body.get("baseUrl") or ""),
        str(body.get("token") or ""),
        req.topology_path(),
    ))


def route_v45_watchdogs_list(req: Any) -> None:
    req.send(200, list_watchdogs(req.data_dir))


def route_v45_watchdogs_save(req: Any) -> None:
    req.send(200, save_watchdog(req.data_dir, req.body()))


def route_v45_watchdogs_delete(req: Any) -> None:
    req.send(200, delete_watchdog(req.data_dir, str(req.body().get("id") or "")))


def route_v45_watchdogs_run(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, run_watchdogs(req.data_dir, body.get("id")))


def route_v45_cable_list(req: Any) -> None:
    req.send(200, list_cable_book(req.data_dir, req.topology_path()))


def route_v45_cable_labels(req: Any) -> None:
    clang = req.query("lang", "").strip()[:8]
    raw_html = build_cable_book_labels_html(req.data_dir, lang=clang).encode("utf-8")
    req.send_bytes(200, "text/html; charset=utf-8", raw_html)


def route_v45_cable_save(req: Any) -> None:
    req.send(200, save_cable_entry(req.data_dir, req.body()))


def route_v45_cable_delete(req: Any) -> None:
    req.send(200, delete_cable_entry(req.data_dir, str(req.body().get("id") or "")))


ROUTES = [
    ("GET", "/api/v45/proxy-routes", route_v45_proxy_list, "services_view"),
    ("POST", "/api/v45/proxy-routes", route_v45_proxy_save, "services_view"),
    ("POST", "/api/v45/proxy-routes/delete", route_v45_proxy_delete, "services_view"),
    ("POST", "/api/v45/proxy-routes/probe", route_v45_proxy_probe, "services_view"),
    ("POST", "/api/v45/proxy-routes/import", route_v45_proxy_import, "services_view"),
    ("GET", "/api/v45/watchdogs", route_v45_watchdogs_list, "services_view"),
    ("POST", "/api/v45/watchdogs", route_v45_watchdogs_save, "services_view"),
    ("POST", "/api/v45/watchdogs/delete", route_v45_watchdogs_delete, "services_view"),
    ("POST", "/api/v45/watchdogs/run", route_v45_watchdogs_run, "services_view"),
    ("GET", "/api/v45/cable-book", route_v45_cable_list, "rack_ipam"),
    ("GET", "/api/v45/cable-book/labels", route_v45_cable_labels, "rack_ipam"),
    ("POST", "/api/v45/cable-book", route_v45_cable_save, "rack_ipam"),
    ("POST", "/api/v45/cable-book/delete", route_v45_cable_delete, "rack_ipam"),
]


