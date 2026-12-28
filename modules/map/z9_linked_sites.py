"""Linked sites (/api/v46/federation/*): other Z9 servers, asked every five minutes how many of their devices are offline."""
from __future__ import annotations

import base64 as _base64
import hashlib as _hashlib
import hmac as _hmac
import html as _html
import json
import secrets as _secrets
import ssl
import threading
import time
import urllib.error
import urllib.parse as _urlparse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict

from z9_common import append_audit, exact_now_iso, kept_url, read_json as _read_json, url_without_secrets, write_json as _write_json, url_host
from z9_page_text import language_script, tx
from z9_rmm_endpoint_tools import confirmed_actor
from z9_secret_box import decrypt_text, encrypt_text

_FED_LOCK = threading.Lock()  # a poll takes seconds; what was saved or removed meanwhile must stay so
_FED_POLL_SEC = 300
_SSO_TICKET_TTL_SEC = 60
_REDEEMED_JTI: dict[str, float] = {}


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
        item["hasSsoTrust"] = bool(str(item.get("ssoSecretEnc") or "").strip())
        item.pop("ssoSecretEnc", None)
        item["url"] = url_without_secrets(item.get("url"))
        item["verifyTls"] = item.get("verifyTls") is not False
        redacted.append(item)
    return {"ok": True, "sites": redacted}


def save_fed_site(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    url = str(payload.get("url") or "").strip().rstrip("/")
    if not name or not url:
        return {"ok": False, "error_key": "fedErrNeed", "error": "Enter a name and an address."}
    if not (url.startswith("http://") or url.startswith("https://")):
        url = "http://" + url_host(url)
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
    new_sso = str(payload.get("ssoSecret") or "").strip()
    if new_sso:
        sso_enc = encrypt_text(data_dir, new_sso)
    elif payload.get("clearSsoSecret"):
        sso_enc = ""
    else:
        sso_enc = str(prev.get("ssoSecretEnc") or "") if url == prev.get("url") else ""
    entry = {
        "id": sid,
        "name": name[:60],
        "url": url[:240],
        "apiKey": str(payload.get("apiKey") or (prev.get("apiKey") if url == prev.get("url") else "") or "").strip(),
        "ssoSecretEnc": sso_enc,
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
    from z9_secret_refs import resolve_secret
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
        nm = "Z9 Control Center" if s.get("isLocal") else _html.escape(str(s.get("name") or s.get("id") or ""))
        tot = s.get("devicesTotal")
        off = s.get("devicesOffline")
        lat = f"{s['latencyMs']} ms" if s.get("latencyMs") is not None else "—"
        raw = str(s.get("url") or "")
        url = _html.escape(raw if raw.startswith(("http://", "https://")) else "/", quote=True)
        jump_btn = (
            f"<a class='btn' href='/'>{tx('commonOpenLinkBtn', 'Open')}</a>"
            if s.get("isLocal")
            else (
                f"<a class='btn' href='/federation/sso-jump?id={_urlparse.quote(str(s.get('id') or ''))}' target='_blank' rel='noopener'>{tx('commonOpenLinkBtn', 'Open')} (SSO) ↗</a>"
                if s.get("hasSsoTrust")
                else f"<a class='btn' href='{url}' target='_blank' rel='noopener'>{tx('commonOpenLinkBtn', 'Open')} ↗</a>"
            )
        )
        cards.append(
            f"<div class='card'><div class='row'><b>{nm}</b><span style='color:{col};font-weight:700'>{tx('commonMobOnline', 'Online') if up else tx('mobOffline', 'Offline')}</span></div>"
            f"<div class='kpi'>{tot if tot is not None else '—'} <small>{tx('rmmRoleTabDevices', 'Devices')}</small> · <span style='color:{'#f87171' if off else '#34d399'}'>{off if off is not None else '—'} <small>{tx('mobOffline', 'Offline')}</small></span></div>"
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
        f"<div style='font-size:13px;color:#94a3b8'>{tx('linkedSiteMspSitesLbl', 'Sites')}: <b>{wb.get('sites_online',0)}/{wb.get('site_count',0)}</b> · {tx('rmmRoleTabDevices', 'Devices')}: <b>{wb.get('total_devices',0)}</b> · {tx('mobOffline', 'Offline')}: <b>{wb.get('total_offline',0)}</b></div></div>"
        f"<div class='grid'>{''.join(cards)}</div>{language_script()}</body></html>"
    )


def route_v46_fed_wallboard(req: Any) -> None:
    req.send(200, build_federation_wallboard(req.data_dir, req.topology()))


def route_v46_fed_list(req: Any) -> None:
    req.send(200, list_fed_sites(req.data_dir))


def route_v46_fed_save(req: Any) -> None:
    req.send(200, save_fed_site(req.data_dir, req.body()))


def route_v46_fed_delete(req: Any) -> None:
    req.send(200, delete_fed_site(req.data_dir, str(req.body().get("id") or "")))


def route_v46_fed_poll(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, poll_fed_sites(req.data_dir))


def _fed_sso_file(data_dir: Path) -> Path:
    return data_dir / "v46_fed_sso.json"


def _b64u_enc(raw: bytes) -> str:
    return _base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64u_dec(s: str) -> bytes:
    pad = "=" * ((4 - len(s) % 4) % 4)
    return _base64.urlsafe_b64decode(s + pad)


def get_fed_sso_config(data_dir: Path) -> Dict[str, Any]:
    raw = _read_json(_fed_sso_file(data_dir), {})
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "ok": True,
        "acceptEnabled": bool(cfg.get("acceptEnabled", False)),
        "hasSecret": bool(str(cfg.get("secretEnc") or "").strip()),
        "updatedAt": str(cfg.get("updatedAt") or ""),
    }


def save_fed_sso_config(data_dir: Path, payload: Dict[str, Any], actor: str = "admin") -> Dict[str, Any]:
    with _FED_LOCK:
        cur = _read_json(_fed_sso_file(data_dir), {})
        cfg = dict(cur) if isinstance(cur, dict) else {}
        generated = ""
        if payload.get("generate"):
            generated = _secrets.token_urlsafe(32)
            cfg["secretEnc"] = encrypt_text(data_dir, generated)
        elif "secret" in payload:
            sec = str(payload.get("secret") or "").strip()
            if sec and len(sec) < 16:
                return {"ok": False, "error": "Federation SSO trust secret must be at least 16 characters."}
            cfg["secretEnc"] = encrypt_text(data_dir, sec) if sec else ""
        if "acceptEnabled" in payload:
            cfg["acceptEnabled"] = bool(payload.get("acceptEnabled"))
        if cfg.get("acceptEnabled") and not cfg.get("secretEnc"):
            generated = _secrets.token_urlsafe(32)
            cfg["secretEnc"] = encrypt_text(data_dir, generated)
        cfg["updatedAt"] = exact_now_iso()
        _write_json(_fed_sso_file(data_dir), cfg)
    append_audit(data_dir, {"action": "federation_sso_trust_updated", "actor": actor, "acceptEnabled": bool(cfg.get("acceptEnabled")), "rotated": bool(generated)})
    res = get_fed_sso_config(data_dir)
    if generated:
        res["generatedSecret"] = generated
    return res


def issue_fed_sso_jump(data_dir: Path, site_id: str, actor: str = "admin") -> Dict[str, Any]:
    sites = _read_json(_fed_file(data_dir), [])
    site = next((s for s in (sites if isinstance(sites, list) else []) if isinstance(s, dict) and s.get("id") == site_id), None)
    if not site:
        return {"ok": False, "error": "Linked site not found"}
    enc = str(site.get("ssoSecretEnc") or "").strip()
    if not enc:
        return {"ok": False, "error": "No mutual SSO trust secret is configured for this linked site."}
    secret = decrypt_text(data_dir, enc)
    if not secret:
        return {"ok": False, "error": "Could not decrypt SSO trust secret for this linked site."}
    now = int(time.time())
    body = {"sub": str(actor or "admin")[:64], "iat": now, "exp": now + _SSO_TICKET_TTL_SEC, "jti": _secrets.token_hex(12), "iss": site_id}
    payload_b64 = _b64u_enc(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    sig = _b64u_enc(_hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), _hashlib.sha256).digest())
    ticket = f"{payload_b64}.{sig}"
    base = str(site.get("url") or "").rstrip("/")
    append_audit(data_dir, {"action": "federation_sso_jump", "actor": body["sub"], "site": site_id})
    return {"ok": True, "siteId": site_id, "jumpUrl": f"{base}/federation/sso-accept?ticket={_urlparse.quote(ticket, safe='')}", "expiresInSec": _SSO_TICKET_TTL_SEC}


def redeem_fed_sso_ticket(data_dir: Path, ticket: str) -> Dict[str, Any]:
    raw = _read_json(_fed_sso_file(data_dir), {})
    cfg = raw if isinstance(raw, dict) else {}
    if not cfg.get("acceptEnabled") or not cfg.get("secretEnc"):
        return {"ok": False, "error": "Incoming Federation SSO is disabled on this server."}
    secret = decrypt_text(data_dir, str(cfg["secretEnc"]))
    if not secret:
        return {"ok": False, "error": "Federation SSO trust secret is unavailable."}
    parts = str(ticket or "").strip().split(".", 1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return {"ok": False, "error": "Malformed SSO jump ticket."}
    if not str(ticket).isascii():
        return {"ok": False, "error": "Malformed SSO jump ticket."}
    payload_b64, sig_b64 = parts
    expected = _b64u_enc(_hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), _hashlib.sha256).digest())
    if not _hmac.compare_digest(sig_b64, expected):
        return {"ok": False, "error": "Invalid SSO jump signature."}
    try:
        claims = json.loads(_b64u_dec(payload_b64).decode("utf-8"))
    except Exception:
        return {"ok": False, "error": "Unreadable SSO jump claims."}
    now = time.time()
    exp = float(claims.get("exp") or 0)
    jti = str(claims.get("jti") or "").strip()
    if not jti or exp < now or (exp - now) > (_SSO_TICKET_TTL_SEC + 30):
        return {"ok": False, "error": "Expired SSO jump ticket."}
    with _FED_LOCK:
        # Prune expired nonces and enforce strict single-use
        for k in [k for k, v in _REDEEMED_JTI.items() if v < now]:
            _REDEEMED_JTI.pop(k, None)
        if jti in _REDEEMED_JTI:
            return {"ok": False, "error": "SSO jump ticket has already been used."}
        _REDEEMED_JTI[jti] = exp
    actor = str(claims.get("sub") or "federation-admin")[:64]
    append_audit(data_dir, {"action": "federation_sso_login", "actor": actor, "iss": str(claims.get("iss") or "")[:64]})
    return {"ok": True, "actor": actor}


def route_v46_fed_sso_get(req: Any) -> None:
    req.send(200, get_fed_sso_config(req.data_dir))


def route_v46_fed_sso_save(req: Any) -> None:
    body = req.body()
    actor = confirmed_actor(req, body)
    if not actor:
        return
    req.send_result(save_fed_sso_config(req.data_dir, body, actor=actor))


def route_v46_fed_sso_jump(req: Any) -> None:
    body = req.body()
    res = issue_fed_sso_jump(req.data_dir, str(body.get("id") or "").strip(), actor=req.actor())
    req.send(200 if res.get("ok") else 400, res)


def render_sso_page(key: str, english: str, params: Dict[str, Any] | None = None) -> str:
    """The page a refused jump ends on."""
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'/><meta name='viewport' content='width=device-width,initial-scale=1'/><title>Z9 Control Center</title></head>"
        f"<body style='font-family:system-ui,sans-serif;padding:24px'><p>{tx(key, english, params)}</p><p><a href='/'>Z9 Control Center</a></p>{language_script()}</body></html>"
    )


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v46/federation/sites",     route_v46_fed_list,      None),
    ("GET",  "/api/v46/federation/wallboard", route_v46_fed_wallboard, None),
    ("GET",  "/api/v46/federation/sso-trust", route_v46_fed_sso_get,   None, "settings:write"),
    ("POST", "/api/v46/federation/sites",     route_v46_fed_save,      None),
    ("POST", "/api/v46/federation/delete",    route_v46_fed_delete,    None),
    ("POST", "/api/v46/federation/poll",      route_v46_fed_poll,      None),
    ("POST", "/api/v46/federation/sso-trust", route_v46_fed_sso_save,  None, "settings:write"),
    ("POST", "/api/v46/federation/sso-jump",  route_v46_fed_sso_jump,  None, "settings:write"),
]
