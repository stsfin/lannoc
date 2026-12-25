"""Linked sites (/api/v46/federation/*): other Z9 servers, asked every five minutes how many of their devices are offline."""
from __future__ import annotations

import hashlib
import hmac
import html as _html
import json
import secrets
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict

from lannoc_common import exact_now_iso, kept_url, read_json as _read_json, url_without_secrets, write_json as _write_json

_FED_LOCK = threading.Lock()  # a poll takes seconds; what was saved or removed meanwhile must stay so
_FED_POLL_SEC = 300
_USED_JUMP_NONCES: dict[str, float] = {}


def _fed_file(data_dir: Path) -> Path:
    return data_dir / "v46_federation.json"


def list_fed_sites(data_dir: Path) -> Dict[str, Any]:
    sites = _read_json(_fed_file(data_dir), [])
    if not isinstance(sites, list):
        sites = []
    redacted = []
    for s in sites:
        item = dict(s)
        item["hasApiKey"] = bool(str(item.get("apiKey") or "").strip())
        item["apiKey"] = ""
        item["url"] = url_without_secrets(item.get("url"))
        item["verifyTls"] = item.get("verifyTls") is not False
        redacted.append(item)
    return {"ok": True, "sites": redacted}


def save_fed_site(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    url = str(payload.get("url") or "").strip().rstrip("/")
    if not name or not url:
        return {"ok": False, "error": "Site name and URL are required"}
    if not (url.startswith("http://") or url.startswith("https://")):
        url = "http://" + url
    sid = str(payload.get("id") or "").strip() or f"site-{uuid.uuid4().hex[:8]}"
    with _FED_LOCK:
        _save_fed_entry(data_dir, sid, name, url, payload)
    return list_fed_sites(data_dir)


def _save_fed_entry(data_dir: Path, sid: str, name: str, url: str, payload: Dict[str, Any]) -> None:
    sites = _read_json(_fed_file(data_dir), [])
    if not isinstance(sites, list):
        sites = []
    prev = next((s for s in sites if s.get("id") == sid), {})
    url = kept_url(url, prev.get("url"))
    entry = {
        "id": sid,
        "name": name[:60],
        "url": url[:240],
        "apiKey": str(payload.get("apiKey") or (prev.get("apiKey") if url == prev.get("url") else "") or "").strip(),
        "verifyTls": bool(payload.get("verifyTls", prev.get("verifyTls", True))),
        "online": prev.get("online"),
        "version": prev.get("version", ""),
        "devicesTotal": prev.get("devicesTotal"),
        "devicesOffline": prev.get("devicesOffline"),
        "latencyMs": prev.get("latencyMs"),
        "lastPoll": prev.get("lastPoll", ""),
        "lastError": prev.get("lastError", ""),
    }
    sites = [s for s in sites if s.get("id") != sid]
    sites.append(entry)
    _write_json(_fed_file(data_dir), sites)


def delete_fed_site(data_dir: Path, site_id: str) -> Dict[str, Any]:
    with _FED_LOCK:
        sites = _read_json(_fed_file(data_dir), [])
        sites = [s for s in (sites if isinstance(sites, list) else []) if s.get("id") != site_id]
        _write_json(_fed_file(data_dir), sites)
    return list_fed_sites(data_dir)


def _poll_fed_site(s: Dict[str, Any]) -> Dict[str, Any]:
    """What one site answers. The API key goes only to a server whose certificate is checked, unless the user turned that off."""
    ctx = None
    if s["url"].startswith("https://"):
        ctx = ssl.create_default_context()
        if s.get("verifyTls") is False:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
    headers = {"Accept": "application/json", "User-Agent": "Z9-Federation/1.0"}
    from lannoc_secret_refs import resolve_secret
    key = resolve_secret(s.get("apiKey", ""))
    if key:
        headers["Authorization"] = f"Bearer {key}"

    def get(path: str) -> Any:
        with urllib.request.urlopen(urllib.request.Request(s["url"] + path, headers=headers), timeout=6, context=ctx) as r:
            return json.loads(r.read().decode("utf-8", "ignore"))

    out: Dict[str, Any] = {"lastPoll": exact_now_iso(), "lastError": "", "keyRefused": False, "devicesTotal": None, "devicesOffline": None}
    t0 = time.monotonic()
    try:
        ping = get("/api/ping")
        out.update(online=True, latencyMs=int((time.monotonic() - t0) * 1000), version=str((ping if isinstance(ping, dict) else {}).get("version") or ""))
    except Exception as exc:
        out.update(online=False, latencyMs=None, lastError=str(exc)[:160])
        return out
    try:
        topo = get("/api/topology")
        nodes = [n for n in topo.get("nodes") or [] if isinstance(n, dict)] if isinstance(topo, dict) else []
        out.update(devicesTotal=len(nodes), devicesOffline=sum(1 for n in nodes if n.get("online") is False))
    except urllib.error.HTTPError as exc:
        out.update(keyRefused=exc.code in (401, 403), lastError=f"HTTP {exc.code}")
    except Exception as exc:
        out["lastError"] = str(exc)[:160]
    return out


def poll_fed_sites(data_dir: Path) -> Dict[str, Any]:
    sites = _read_json(_fed_file(data_dir), [])
    sites = [s for s in sites if isinstance(s, dict)] if isinstance(sites, list) else []
    if sites:
        with ThreadPoolExecutor(max_workers=min(8, len(sites))) as pool:
            got = {(s.get("id"), s.get("url")): res for s, res in zip(sites, pool.map(_poll_fed_site, sites))}
        with _FED_LOCK:
            now = _read_json(_fed_file(data_dir), [])
            for s in now:
                s.update(got.get((s.get("id"), s.get("url")), {}))
            _write_json(_fed_file(data_dir), now)
    return list_fed_sites(data_dir)


def start_federation_polling(data_dir: Path, stop_event: threading.Event, log: Callable[[str], None] = print) -> None:
    """Asks the linked sites every five minutes; before, only the button did."""
    def loop() -> None:
        while not stop_event.wait(_FED_POLL_SEC):
            try:
                poll_fed_sites(data_dir)
            except Exception as exc:
                log(f"Federation poll failed: {exc}")
    threading.Thread(target=loop, daemon=True, name="federation-poll").start()


def build_federation_wallboard(data_dir: Path, local_topo: Dict[str, Any] | None = None, local_name: str = "This Server (Primary)") -> Dict[str, Any]:
    """Combine the local Z9 server and all linked federation sites into one master wallboard view."""
    nodes = [n for n in ((local_topo or {}).get("nodes") or []) if isinstance(n, dict)]
    local_total = len(nodes)
    local_off = sum(1 for n in nodes if n.get("online") is False and not n.get("mobileDevice"))
    entries: list[Dict[str, Any]] = [{
        "id": "local",
        "name": local_name,
        "url": "/",
        "isLocal": True,
        "online": True,
        "devicesTotal": local_total,
        "devicesOffline": local_off,
        "latencyMs": 0,
        "version": "",
        "lastPoll": exact_now_iso(),
        "hasApiKey": False,
    }]
    for s in list_fed_sites(data_dir).get("sites") or []:
        entries.append({**s, "isLocal": False})
    total_dev = sum(int(e.get("devicesTotal") or 0) for e in entries)
    total_off = sum(int(e.get("devicesOffline") or 0) for e in entries)
    sites_up = sum(1 for e in entries if e.get("online") is True)
    return {
        "ok": True,
        "generated_at": exact_now_iso(),
        "site_count": len(entries),
        "sites_online": sites_up,
        "total_devices": total_dev,
        "total_offline": total_off,
        "sites": entries,
    }


def render_federation_wallboard_html(wb: Dict[str, Any]) -> str:
    """Standalone dark-mode Master Wallboard HTML page combining all linked Z9 servers."""
    cards = []
    for s in (wb.get("sites") or []):
        up = s.get("online") is True
        col = "#34d399" if up else ("#f87171" if s.get("online") is False else "#94a3b8")
        nm = _html.escape(str(s.get("name") or s.get("id") or "Site"))
        tot = s.get("devicesTotal")
        off = s.get("devicesOffline")
        lat = f"{s['latencyMs']} ms" if s.get("latencyMs") is not None else "—"
        url = _html.escape(str(s.get("url") or "/"))
        jump_btn = (
            f"<a class='btn' href='/'>Open Local</a>"
            if s.get("isLocal")
            else f"<a class='btn' href='{url}' target='_blank' rel='noopener'>Open / SSO Jump ↗</a>"
        )
        cards.append(
            f"<div class='card'><div class='row'><b>{nm}</b><span style='color:{col};font-weight:700'>{'ONLINE' if up else 'OFFLINE'}</span></div>"
            f"<div class='kpi'>{tot if tot is not None else '—'} <small>devices</small> · <span style='color:{'#f87171' if off else '#34d399'}'>{off if off is not None else '—'} offline</span></div>"
            f"<div class='row' style='margin-top:10px;font-size:12px;color:#94a3b8'><span>RTT: {lat}</span>{jump_btn}</div></div>"
        )
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'/><meta name='viewport' content='width=device-width,initial-scale=1'/>"
        "<meta http-equiv='refresh' content='30'/><title>Z9 Federation Master Wallboard</title>"
        "<style>body{margin:0;background:#0b1120;color:#e2e8f0;font-family:system-ui,sans-serif;padding:24px}"
        ".hdr{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #1e293b;padding-bottom:14px;margin-bottom:18px}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}"
        ".card{background:#111827;border:1px solid #1f2937;border-radius:12px;padding:16px}"
        ".row{display:flex;justify-content:space-between;align-items:center;gap:8px}"
        ".kpi{font-size:22px;font-weight:700;margin-top:10px}.kpi small{font-size:12px;color:#94a3b8;font-weight:400}"
        ".btn{background:#0284c7;color:#fff;text-decoration:none;padding:5px 10px;border-radius:6px;font-size:12px;font-weight:600}</style></head><body>"
        f"<div class='hdr'><h1 style='margin:0;font-size:20px'>Z9 Federation Master Wallboard</h1>"
        f"<div style='font-size:13px;color:#94a3b8'>Sites: <b>{wb.get('sites_online',0)}/{wb.get('site_count',0)}</b> · Devices: <b>{wb.get('total_devices',0)}</b> · Offline: <b>{wb.get('total_offline',0)}</b></div></div>"
        f"<div class='grid'>{''.join(cards)}</div></body></html>"
    )


def create_sso_jump_url(data_dir: Path, site_id: str, actor: str = "admin", ttl_sec: int = 60) -> Dict[str, Any]:
    """Mint a short-lived HMAC-SHA256 signed SSO jump URL for a linked Z9 server."""
    sites = _read_json(_fed_file(data_dir), [])
    site = next((s for s in (sites if isinstance(sites, list) else []) if isinstance(s, dict) and s.get("id") == site_id), None)
    if not site:
        return {"ok": False, "error": "Linked site not found"}
    base = str(site.get("url") or "").rstrip("/")
    from lannoc_secret_refs import resolve_secret
    key = resolve_secret(str(site.get("apiKey") or ""))
    if not key:
        # No shared API key -> fall back cleanly to OIDC SSO login on the remote Z9 server
        return {"ok": True, "mode": "oidc", "site_id": site_id, "jump_url": f"{base}/api/v35/oidc/login?next=/", "expires_in": 0}
    exp = int(time.time()) + max(15, min(300, int(ttl_sec)))
    nonce = secrets.token_hex(12)
    msg = f"{site_id}|{actor}|{exp}|{nonce}".encode("utf-8")
    sig = hmac.new(key.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    qs = urllib.parse.urlencode({"site": site_id, "actor": actor, "exp": str(exp), "nonce": nonce, "sig": sig})
    return {"ok": True, "mode": "signed", "site_id": site_id, "jump_url": f"{base}/api/v46/federation/sso-accept?{qs}", "expires_in": exp - int(time.time())}


def verify_sso_jump_token(site_id: str, actor: str, exp: int, nonce: str, sig: str, shared_key: str, now_ts: float | None = None) -> tuple[bool, str]:
    """Verify a single-use HMAC-SHA256 federation SSO jump token."""
    now = float(now_ts) if now_ts is not None else time.time()
    if not shared_key or not nonce or not sig:
        return False, "Missing SSO jump credentials"
    if int(exp) < int(now):
        return False, "SSO jump token expired"
    msg = f"{site_id}|{actor}|{int(exp)}|{nonce}".encode("utf-8")
    expected = hmac.new(shared_key.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, str(sig)):
        return False, "Invalid SSO jump signature"
    with _FED_LOCK:
        for k in [k for k, v in _USED_JUMP_NONCES.items() if v < now]:
            _USED_JUMP_NONCES.pop(k, None)
        if nonce in _USED_JUMP_NONCES:
            return False, "SSO jump token already used"
        _USED_JUMP_NONCES[nonce] = float(exp) + 60.0
    return True, ""


def route_v46_fed_wallboard(req: Any) -> None:
    req.send(200, build_federation_wallboard(req.data_dir, req.topology()))


def route_v46_fed_sso_jump(req: Any) -> None:
    sid = str((req.body(allow_empty=True) or {}).get("id") or "").strip()
    req.send_result(create_sso_jump_url(req.data_dir, sid, actor=req.actor()))


def route_v46_fed_list(req: Any) -> None:
    req.send(200, list_fed_sites(req.data_dir))


def route_v46_fed_save(req: Any) -> None:
    req.send(200, save_fed_site(req.data_dir, req.body()))


def route_v46_fed_delete(req: Any) -> None:
    req.send(200, delete_fed_site(req.data_dir, str(req.body().get("id") or "")))


def route_v46_fed_poll(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, poll_fed_sites(req.data_dir))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v46/federation/sites",     route_v46_fed_list,      None),
    ("GET",  "/api/v46/federation/wallboard", route_v46_fed_wallboard, None),
    ("POST", "/api/v46/federation/sso-jump",  route_v46_fed_sso_jump,  None),
    ("POST", "/api/v46/federation/sites",     route_v46_fed_save,      None),
    ("POST", "/api/v46/federation/delete",    route_v46_fed_delete,    None),
    ("POST", "/api/v46/federation/poll",      route_v46_fed_poll,      None),
]
