"""Status pages for customers (/api/v57/status-pages*): public or behind a password."""
from __future__ import annotations

import hashlib
import hmac
import html as _html
import re
import secrets
import time
from pathlib import Path
from typing import Any

from lannoc_enterprise_store import _load_state, _now_iso_utc, _save_state, _STATE_LOCK


def _hash_secret(val: str) -> str:
    salt = secrets.token_hex(8)
    dk = hashlib.pbkdf2_hmac("sha256", val.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return f"pbkdf2${salt}${dk}"


def _verify_secret(val: str, stored: str) -> bool:
    if not stored:
        return True
    parts = stored.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2":
        return False
    _, salt, expected = parts
    dk = hashlib.pbkdf2_hmac("sha256", val.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(dk, expected)


_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")


def list_status_pages(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        out = []
        for slug, sp in (st.get("status_pages") or {}).items():
            safe = {k: v for k, v in sp.items() if k != "password_hash"}
            safe["password_protected"] = bool(sp.get("password_hash"))
            out.append(safe)
        out.sort(key=lambda x: str(x.get("title") or x.get("slug")).lower())
        return {"ok": True, "pages": out}


def save_status_page(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    raw_slug = str(body.get("slug") or "").strip().lower()
    raw_slug = re.sub(r"[^a-z0-9-]+", "-", raw_slug).strip("-")
    if not _SLUG_RE.fullmatch(raw_slug):
        return {"ok": False, "error": "Slug must be 2-49 lowercase letters, digits, or hyphens"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        pages = st.setdefault("status_pages", {})
        cur = pages.get(raw_slug) or {}
        pw_hash = cur.get("password_hash") or ""
        if body.get("clear_password"):
            pw_hash = ""
        elif body.get("password"):
            pw_hash = _hash_secret(str(body["password"]))
        sp = {
            "slug": raw_slug,
            "customer_id": str(body.get("customer_id") or cur.get("customer_id") or "").strip()[:64],
            "site": str(body.get("site") if "site" in body else cur.get("site") or "").strip()[:80],
            "title": str(body.get("title") or cur.get("title") or raw_slug.title()).strip()[:120],
            "subtitle": str(body.get("subtitle") or cur.get("subtitle") or "Live Infrastructure & Service Status").strip()[:200],
            "enabled": bool(body.get("enabled", True)),
            "password_hash": pw_hash,
            "show_maintenance": bool(body.get("show_maintenance", True)),
            "custom_notice": str(body.get("custom_notice") or "").strip()[:500],
            "updated_at": _now_iso_utc(),
        }
        pages[raw_slug] = sp
        _save_state(data_dir, st)
        safe = {k: v for k, v in sp.items() if k != "password_hash"}
        safe["password_protected"] = bool(pw_hash)
    return {"ok": True, "page": safe}


def delete_status_page(data_dir: Path | str, slug: str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if slug not in (st.get("status_pages") or {}):
            return {"ok": False, "error": "Status page not found"}
        del st["status_pages"][slug]
        _save_state(data_dir, st)
    return {"ok": True, "deleted": slug}


def build_status_page_payload(
    data_dir: Path | str,
    slug: str,
    password: str = "",
    rmm_agents: list[dict[str, Any]] | None = None,
    maint_windows: list[dict[str, Any]] | None = None,
    topology: dict[str, Any] | None = None,
) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        sp = (st.get("status_pages") or {}).get(slug)
        if not sp or not sp.get("enabled"):
            return {"ok": False, "error": "Status page not found", "_status": 404}
        if sp.get("password_hash") and not _verify_secret(password, sp["password_hash"]):
            return {"ok": False, "password_required": True, "title": sp.get("title"), "error": "Password required", "_status": 401}
        cust_id = sp.get("customer_id") or ""
        site_filter = sp.get("site") or ""
        open_tickets = [
            {"id": t["id"], "title": t["title"], "priority": t["priority"], "status": t["status"], "updated_at": t["updated_at"]}
            for t in (st.get("tickets") or [])
            if t.get("status") in ("open", "in_progress")
            and (not cust_id or t.get("customer_id") == cust_id)
            and (not site_filter or str(t.get("site") or "").lower() == site_filter.lower())
        ][:10]

    agents = [
        a for a in (rmm_agents or [])
        if not a.get("revoked")
        and (not cust_id or a.get("customer_id") == cust_id)
        and (not site_filter or str(a.get("site") or "").lower() == site_filter.lower())
    ]
    online_ag = sum(1 for a in agents if a.get("online"))
    nodes = (topology or {}).get("nodes") or []
    crit_nodes = [
        n for n in nodes
        if n.get("critical")
        and (not cust_id or str(n.get("customer_id") or n.get("customer") or "") == cust_id)
        and (not site_filter or str(n.get("site") or n.get("building") or "").lower() == site_filter.lower())
    ]
    online_crit = sum(1 for n in crit_nodes if n.get("online", True))
    mw = [
        w for w in (maint_windows or [])
        if (not cust_id or w.get("customer_id") == cust_id)
        and (not site_filter or not w.get("site") or str(w.get("site") or "").lower() == site_filter.lower())
    ]

    overall = "operational"
    if any(not n.get("online", True) for n in crit_nodes) or (agents and online_ag < len(agents)):
        overall = "degraded"
    if (crit_nodes and online_crit == 0) or (agents and online_ag == 0):
        overall = "outage"

    return {
        "ok": True,
        "slug": slug,
        "customer_id": cust_id,
        "site": site_filter,
        "title": sp.get("title"),
        "subtitle": sp.get("subtitle"),
        "custom_notice": sp.get("custom_notice") or "",
        "overall_status": overall,
        "generated_at": _now_iso_utc(),
        "summary": {
            "agents_online": online_ag,
            "agents_total": len(agents),
            "critical_services_online": online_crit,
            "critical_services_total": len(crit_nodes),
            "active_incidents": len(open_tickets),
        },
        "components": [
            {"name": a.get("hostname") or a.get("agent_id"), "site": a.get("site") or "", "role": a.get("device_role") or "workstation", "status": "operational" if a.get("online") else "outage"}
            for a in agents[:60]
        ],
        "incidents": open_tickets,
        "maintenance_windows": mw[:10] if sp.get("show_maintenance") else [],
    }


_SP_I18N: dict[str, dict[str, str]] = {
    "en": {"op": "All Systems Operational", "deg": "Partial Degradation", "out": "Service Outage", "pw_msg": "This status page is password-protected.", "pw_ph": "Enter status page password", "pw_btn": "Unlock Status Page", "ep": "Monitored Endpoints", "ep_none": "No monitored endpoints assigned yet.", "inc": "Active Incidents", "inc_none": "No active incidents.", "mw": "Scheduled Maintenance", "mw_none": "No upcoming maintenance windows.", "powered": "Powered by", "updated": "Updated"},
    "fi": {"op": "Kaikki järjestelmät toiminnassa", "deg": "Osittainen häiriö", "out": "Palvelukatko", "pw_msg": "Tämä tilasivu on suojattu salasanalla.", "pw_ph": "Syötä tilasivun salasana", "pw_btn": "Avaa tilasivu", "ep": "Valvotut laitteet", "ep_none": "Valvottuja laitteita ei ole vielä määritetty.", "inc": "Aktiiviset häiriöt", "inc_none": "Ei aktiivisia häiriöitä.", "mw": "Suunnitellut huollot", "mw_none": "Ei tulevia huoltoikkunoita.", "powered": "Palvelun tarjoaa", "updated": "Päivitetty"},
    "sv": {"op": "Alla system fungerar", "deg": "Delvis störning", "out": "Driftavbrott", "pw_msg": "Denna statussida är lösenordsskyddad.", "pw_ph": "Ange lösenord för statussidan", "pw_btn": "Lås upp statussida", "ep": "Övervakade enheter", "ep_none": "Inga övervakade enheter tilldelade ännu.", "inc": "Aktiva incidenter", "inc_none": "Inga aktiva incidenter.", "mw": "Planerat underhåll", "mw_none": "Inga kommande underhållsfönster.", "powered": "Drivs av", "updated": "Uppdaterad"},
    "de": {"op": "Alle Systeme betriebsbereit", "deg": "Teilweise Beeinträchtigung", "out": "Dienstausfall", "pw_msg": "Diese Statusseite ist passwortgeschützt.", "pw_ph": "Passwort der Statusseite eingeben", "pw_btn": "Statusseite entsperren", "ep": "Überwachte Endpunkte", "ep_none": "Noch keine überwachten Endpunkte zugewiesen.", "inc": "Aktive Vorfälle", "inc_none": "Keine aktiven Vorfälle.", "mw": "Geplante Wartung", "mw_none": "Keine bevorstehenden Wartungsfenster.", "powered": "Bereitgestellt von", "updated": "Aktualisiert"},
    "fr": {"op": "Tous les systèmes sont opérationnels", "deg": "Dégradation partielle", "out": "Panne de service", "pw_msg": "Cette page d'état est protégée par mot de passe.", "pw_ph": "Mot de passe de la page d'état", "pw_btn": "Déverrouiller la page", "ep": "Postes surveillés", "ep_none": "Aucun poste surveillé assigné.", "inc": "Incidents actifs", "inc_none": "Aucun incident actif.", "mw": "Maintenance planifiée", "mw_none": "Aucune fenêtre de maintenance à venir.", "powered": "Propulsé par", "updated": "Mis à jour"},
    "es": {"op": "Todos los sistemas operativos", "deg": "Degradación parcial", "out": "Interrupción del servicio", "pw_msg": "Esta página de estado está protegida con contraseña.", "pw_ph": "Introduce la contraseña", "pw_btn": "Desbloquear página", "ep": "Equipos supervisados", "ep_none": "Aún no hay equipos supervisados.", "inc": "Incidencias activas", "inc_none": "No hay incidencias activas.", "mw": "Mantenimiento programado", "mw_none": "No hay ventanas de mantenimiento próximas.", "powered": "Con tecnología de", "updated": "Actualizado"},
    "it": {"op": "Tutti i sistemi operativi", "deg": "Degrado parziale", "out": "Interruzione del servizio", "pw_msg": "Questa pagina di stato è protetta da password.", "pw_ph": "Inserisci la password", "pw_btn": "Sblocca pagina di stato", "ep": "Endpoint monitorati", "ep_none": "Nessun endpoint monitorato assegnato.", "inc": "Incidenti attivi", "inc_none": "Nessun incidente attivo.", "mw": "Manutenzione programmata", "mw_none": "Nessuna manutenzione pianificata.", "powered": "Offerto da", "updated": "Aggiornato"},
    "nl": {"op": "Alle systemen operationeel", "deg": "Gedeeltelijke verstoring", "out": "Servicestoring", "pw_msg": "Deze statuspagina is met een wachtwoord beveiligd.", "pw_ph": "Voer wachtwoord in", "pw_btn": "Statuspagina ontgrendelen", "ep": "Bewaakte eindpunten", "ep_none": "Nog geen bewaakte eindpunten toegewezen.", "inc": "Actieve incidenten", "inc_none": "Geen actieve incidenten.", "mw": "Gepland onderhoud", "mw_none": "Geen geplande onderhoudsvensters.", "powered": "Mogelijk gemaakt door", "updated": "Bijgewerkt"},
    "pl": {"op": "Wszystkie systemy sprawne", "deg": "Częściowe zakłócenia", "out": "Awaria usługi", "pw_msg": "Ta strona statusu jest chroniona hasłem.", "pw_ph": "Wpisz hasło strony statusu", "pw_btn": "Odblokuj stronę statusu", "ep": "Monitorowane urządzenia", "ep_none": "Nie przypisano jeszcze urządzeń.", "inc": "Aktywne incydenty", "inc_none": "Brak aktywnych incydentów.", "mw": "Planowane prace", "mw_none": "Brak zaplanowanych prac serwisowych.", "powered": "Obsługiwane przez", "updated": "Zaktualizowano"},
    "pt": {"op": "Todos os sistemas operacionais", "deg": "Degradação parcial", "out": "Interrupção do serviço", "pw_msg": "Esta página de estado está protegida por palavra-passe.", "pw_ph": "Introduza a palavra-passe", "pw_btn": "Desbloquear página", "ep": "Dispositivos monitorizados", "ep_none": "Nenhum dispositivo atribuído.", "inc": "Incidentes ativos", "inc_none": "Sem incidentes ativos.", "mw": "Manutenção agendada", "mw_none": "Sem janelas de manutenção agendadas.", "powered": "Fornecido por", "updated": "Atualizado"},
    "ja": {"op": "すべてのシステムが正常です", "deg": "一部で障害が発生しています", "out": "サービス停止", "pw_msg": "このステータスページはパスワードで保護されています。", "pw_ph": "パスワードを入力", "pw_btn": "ロック解除", "ep": "監視対象エンドポイント", "ep_none": "監視対象エンドポイントは未設定です。", "inc": "発生中のインシデント", "inc_none": "発生中のインシデントはありません。", "mw": "予定されたメンテナンス", "mw_none": "予定されたメンテナンスはありません。", "powered": "提供:", "updated": "更新:"},
    "ko": {"op": "모든 시스템 정상 작동 중", "deg": "부분 성능 저하", "out": "서비스 중단", "pw_msg": "이 상태 페이지는 비밀번호로 보호되어 있습니다.", "pw_ph": "비밀번호 입력", "pw_btn": "잠금 해제", "ep": "모니터링 대상 엔드포인트", "ep_none": "할당된 엔드포인트가 없습니다.", "inc": "활성 인시던트", "inc_none": "활성 인시던트가 없습니다.", "mw": "예정된 유지보수", "mw_none": "예정된 유지보수가 없습니다.", "powered": "제공:", "updated": "업데이트:"},
}


def _pick_lang(accept_language: str) -> tuple[str, dict[str, str]]:
    for part in str(accept_language or "").split(","):
        code = part.split(";")[0].strip().lower().split("-")[0]
        if code in _SP_I18N:
            return code, _SP_I18N[code]
    return "en", _SP_I18N["en"]


def render_status_page_html(payload: dict[str, Any], brand_name: str = "Z9 Control Center", accept_language: str = "") -> str:
    lang, tr = _pick_lang(accept_language)
    if payload.get("password_required"):
        title = _html.escape(str(payload.get("title") or brand_name))
        msg = _html.escape(str(payload.get("message") or tr["pw_msg"]))
        return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;background:#0b1220;color:#e2e8f0;font-family:system-ui,sans-serif;display:flex;min-height:100vh;align-items:center;justify-content:center}}
.card{{background:#111c32;border:1px solid #1e293b;border-radius:12px;padding:28px;max-width:360px;width:90%}}
input{{width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #334155;background:#0f172a;color:#fff;margin:10px 0}}
button{{width:100%;padding:10px;border-radius:8px;border:0;background:#0284c7;color:#fff;font-weight:600;cursor:pointer}}</style></head>
<body><form class="card" method="POST"><h2 style="margin:0 0 6px">{title}</h2><p style="color:#94a3b8;font-size:13px;margin:0 0 12px">{msg}</p>
<input type="password" name="pw" placeholder="{_html.escape(tr['pw_ph'])}" required autofocus><button type="submit">{_html.escape(tr['pw_btn'])}</button></form></body></html>"""

    st_map = {"operational": ("#10b981", tr["op"]), "degraded": ("#f59e0b", tr["deg"]), "outage": ("#ef4444", tr["out"])}
    col, st_lbl = st_map.get(payload.get("overall_status") or "operational", ("#10b981", tr["op"]))
    title = _html.escape(str(payload.get("title") or brand_name))
    sub = _html.escape(str(payload.get("subtitle") or ""))
    notice = _html.escape(str(payload.get("custom_notice") or ""))
    comps_html = "".join(
        f"<div class='row'><span>{_html.escape(c['name'])} <small style='color:#64748b'>{_html.escape(c.get('site',''))}</small></span>"
        f"<span style='color:{'#10b981' if c['status']=='operational' else '#ef4444'};font-weight:600'>{c['status'].upper()}</span></div>"
        for c in (payload.get("components") or [])
    ) or f"<div class='row' style='color:#64748b'>{_html.escape(tr['ep_none'])}</div>"
    inc_html = "".join(
        f"<div class='row'><span><b>{_html.escape(i['id'])}</b> {_html.escape(i['title'])}</span><span style='color:#f59e0b'>{_html.escape(i['status'].upper())}</span></div>"
        for i in (payload.get("incidents") or [])
    ) or f"<div class='row' style='color:#64748b'>{_html.escape(tr['inc_none'])}</div>"
    mw_html = "".join(
        f"<div class='row'><span>{_html.escape(w.get('name','Maintenance'))}</span><span style='color:#38bdf8'>{_html.escape(str(w.get('start_iso',''))[:16])}</span></div>"
        for w in (payload.get("maintenance_windows") or [])
    ) or f"<div class='row' style='color:#64748b'>{_html.escape(tr['mw_none'])}</div>"

    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;background:#0b1220;color:#e2e8f0;font-family:system-ui,sans-serif;padding:28px 16px}}
.wrap{{max-width:780px;margin:0 auto}}.banner{{background:{col}22;border:1px solid {col};border-radius:10px;padding:16px 20px;margin:18px 0;font-weight:700;color:{col}}}
.box{{background:#111c32;border:1px solid #1e293b;border-radius:10px;padding:16px;margin-bottom:16px}}
.row{{display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid #1e293b;font-size:14px}}.row:last-child{{border-bottom:0}}</style></head>
<body><div class="wrap"><h1 style="margin:0">{title}</h1><div style="color:#94a3b8;font-size:14px;margin-top:4px">{sub}</div>
<div class="banner">{_html.escape(st_lbl)}</div>{f'<div class="box" style="border-color:#38bdf8">{notice}</div>' if notice else ''}
<div class="box"><h3 style="margin:0 0 10px">{_html.escape(tr['ep'])}</h3>{comps_html}</div>
<div class="box"><h3 style="margin:0 0 10px">{_html.escape(tr['inc'])}</h3>{inc_html}</div>
<div class="box"><h3 style="margin:0 0 10px">{_html.escape(tr['mw'])}</h3>{mw_html}</div>
<div style="color:#64748b;font-size:12px;text-align:center">{_html.escape(tr['powered'])} {_html.escape(brand_name)} · {_html.escape(tr['updated'])} {_html.escape(str(payload.get('generated_at',''))[:19])} UTC</div></div></body></html>"""


def route_v57_status_pages_list(req: Any) -> None:
    req.send(200, list_status_pages(req.data_dir))


def route_v57_status_pages_save(req: Any) -> None:
    req.send_result(save_status_page(req.data_dir, req.body(allow_empty=False)))


def route_v57_status_pages_delete(req: Any) -> None:
    req.send_result(delete_status_page(req.data_dir, str(req.body(allow_empty=False).get("slug") or "")))


_GUESS_MAX, _GUESS_SEC = 10, 900
_guesses: dict[tuple[str, str], list[float]] = {}


def public_status_page(data_dir: Path | str, slug: str, password: str, topology: dict[str, Any], client: str = "") -> tuple[int, dict[str, Any]]:
    """(HTTP status, payload) of a public status page, for the JSON route and the /status/<slug> page in serve_map.
    Ten wrong passwords from one address lock that page for the address for up to 15 minutes."""
    who, now = (slug, client), time.monotonic()
    with _STATE_LOCK:
        wrong = [t for t in _guesses.get(who, []) if now - t < _GUESS_SEC]
    if password and len(wrong) >= _GUESS_MAX:
        text = "Too many wrong passwords. Try again in 15 minutes."
        return 429, {"ok": False, "password_required": True, "error": text, "message": text}
    import lannoc_maintenance  # one store: running or starting within 7 days, banner on
    from lannoc_rmm_agent import list_rmm_agents
    res = build_status_page_payload(data_dir, slug, password=password, rmm_agents=(list_rmm_agents(data_dir).get("agents") or []),
                                    maint_windows=lannoc_maintenance.status_page_windows(data_dir), topology=topology)
    if password and res.get("password_required"):
        with _STATE_LOCK:
            if len(_guesses) > 2000:
                _guesses.clear()
            _guesses[who] = [*wrong, now]
        res["message"] = "Wrong password."
    return int(res.pop("_status", 200 if res.get("ok") else 404)), res


def _route_public_status_page(req: Any) -> None:
    """No sign-in: the page is public, or has a password of its own (?pw= or X-Status-Password)."""
    slug = req.path[len("/api/v57/status-pages/"):].strip("/")
    req.send(*public_status_page(req.data_dir, slug, str(req.query("pw") or req.headers.get("X-Status-Password") or ""), req.topology(),
                                  client=str((req.http.client_address or ("",))[0])))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v57/status-pages", route_v57_status_pages_list, "services_view"),
    ("POST", "/api/v57/status-pages/save", route_v57_status_pages_save, "services_view"),
    ("POST", "/api/v57/status-pages/delete", route_v57_status_pages_delete, "services_view"),
    ("GET", "/api/v57/status-pages/*", _route_public_status_page, None),
]
