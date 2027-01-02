"""Z9 Control Center — Linked tickets, KB articles, and similar-fix suggestions for an RMM endpoint page."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from z9_cmdb_store import details_of, read_store
from z9_common import KeyedError, read_json
from z9_msp_fleet_data import customer_scope, fleet_tickets
from z9_rmm_roles import in_scope
from z9_runbook_wiki import list_runbook_wiki

_STOP_WORDS = frozenset({
    "windows", "microsoft", "linux", "macos", "server", "update", "driver", "service",
    "system", "runtime", "visual", "studio", "common", "client", "agent", "tools",
    "version", "security", "standard", "edition", "professional", "enterprise", "home",
    "64-bit", "32-bit", "x64", "x86", "arm64", "the", "and", "for", "with", "from",
})


def _terms_from(text: str) -> list[str]:
    found = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9._-]{2,}", str(text or "").lower())
    out: list[str] = []
    seen: set[str] = set()
    for w in found:
        if len(w) < 4 or w in _STOP_WORDS or w.isdigit() or w in seen:
            continue
        seen.add(w)
        out.append(w)
    return out


def _signals_for_agent(agent: dict[str, Any]) -> dict[str, list[str]]:
    """Extract (alert, model, software) matching tokens from an endpoint's live state and inventory."""
    tel = agent.get("telemetry") if isinstance(agent.get("telemetry"), dict) else {}
    inv = agent.get("inventory") if isinstance(agent.get("inventory"), dict) else {}
    hw = inv.get("hardware") if isinstance(inv.get("hardware"), dict) else {}

    alert_src: list[str] = []
    for svc in (agent.get("watched_services_down") or []):
        alert_src.append(str(svc.get("name") if isinstance(svc, dict) else svc))
    for note in (tel.get("status_notes") or []):
        alert_src.append(str(note))
    for fim in (agent.get("fim_events") or [])[:10]:
        if isinstance(fim, dict):
            alert_src.append(str(fim.get("path") or fim.get("event") or ""))
    alert_terms = _terms_from(" ".join(alert_src))[:20]

    model_src = " ".join(
        str(x or "") for x in (
            hw.get("model"), hw.get("vendor"), agent.get("model"), agent.get("vendor"),
            agent.get("os_version"),
        )
    )
    model_terms = _terms_from(model_src)[:15]

    sw_terms: list[str] = []
    seen_sw: set[str] = set()
    for app in (inv.get("software") or [])[:120]:
        name = str(app.get("name") if isinstance(app, dict) else app or "")
        for tok in _terms_from(name):
            if tok not in seen_sw:
                seen_sw.add(tok)
                sw_terms.append(tok)
            if len(sw_terms) >= 60:
                break
        if len(sw_terms) >= 60:
            break

    return {"alert": alert_terms, "model": model_terms, "software": sw_terms}


def _score_text(haystack: str, signals: dict[str, list[str]]) -> tuple[int, list[str], list[str]]:
    words = set(re.findall(r"[a-z0-9][a-z0-9._-]{2,}", haystack.lower()))  # whole words: "edge" is not in "knowledge"
    words |= {w.strip("._-") for w in words}
    score = 0
    reasons: list[str] = []
    matched: list[str] = []
    weights = (("alert", 5), ("model", 3), ("software", 2))
    for kind, w in weights:
        hits = [tok for tok in signals[kind] if tok in words]
        if hits:
            score += w * min(3, len(hits))
            reasons.append(kind)
            for h in hits[:2]:
                if h not in matched:
                    matched.append(h)
    return score, reasons, matched[:5]


def endpoint_knowledge(data_dir: Path, agent_id: str, scope: list[str] | None) -> dict[str, Any]:
    """Return linked tickets & KB articles for an endpoint, plus suggested similar tickets & articles."""
    raw_agents = read_json(data_dir / "rmm_agents.json", {}, dict)
    agents = raw_agents.get("agents") if isinstance(raw_agents.get("agents"), dict) else {}
    agent = agents.get(agent_id)
    if not isinstance(agent, dict):
        raise KeyedError("epErrGone", "This endpoint is no longer in the list.")
    if not in_scope(scope, agent.get("customer_id") or "", agent.get("site") or ""):
        raise KeyedError("commonErrScope", "Your role is limited to some customers.")

    cmdb_key = f"endpoint:{agent_id}"
    agent_ip = str(agent.get("ip") or agent.get("source_ip") or "").strip()
    all_tickets = fleet_tickets(data_dir, scope)
    linked_tickets: list[dict[str, Any]] = []
    linked_t_ids: set[str] = set()
    solved_article_ids: set[str] = set()

    for tk in all_tickets:
        tid = str(tk.get("id") or "")
        if not tid:
            continue
        item_keys = {str(x.get("key") or "") for x in (tk.get("items") or []) if isinstance(x, dict)}
        is_linked = (
            str(tk.get("agent_id") or "") == agent_id
            or cmdb_key in item_keys
            or (agent_ip and str(tk.get("node_ip") or "").strip() == agent_ip and str(tk.get("customer_id") or "") == str(agent.get("customer_id") or ""))  # two customers can have the same addresses
        )
        if is_linked:
            linked_t_ids.add(tid)
            linked_tickets.append({
                "id": tid,
                "title": str(tk.get("title") or tk.get("subject") or tid),
                "status": str(tk.get("status") or "open"),
                "priority": str(tk.get("priority") or "normal"),
                "at": str(tk.get("updated_at") or tk.get("created_at") or tk.get("at") or ""),
            })
            for aid_field in ("solved_by_article", "kb_article_id"):
                if tk.get(aid_field):
                    solved_article_ids.add(str(tk[aid_field]))

    # Articles linked directly to the endpoint, via its tickets, or via CMDB specs/config links
    det = details_of(read_store(data_dir), [cmdb_key])
    cmdb_art_ids: set[str] = set()
    for sec in ("specs", "config"):
        for lnk in ((det.get(sec) or {}).get("links") or []):
            if isinstance(lnk, dict) and lnk.get("article"):
                cmdb_art_ids.add(str(lnk["article"]))

    all_articles = (list_runbook_wiki(data_dir) or {}).get("articles") or []
    linked_articles: list[dict[str, Any]] = []
    linked_a_ids: set[str] = set()
    for art in all_articles:
        aid = str(art.get("id") or "")
        if not aid:
            continue
        cid = str(art.get("customer_id") or "").strip()
        if cid and not in_scope(scope, cid, ""):
            continue
        if str(art.get("device_id") or "") == agent_id or aid in solved_article_ids or aid in cmdb_art_ids:
            linked_a_ids.add(aid)
            linked_articles.append({
                "id": aid,
                "title": str(art.get("title") or aid),
                "category": str(art.get("category") or ""),
                "updatedAt": str(art.get("updated_at") or art.get("created_at") or ""),
            })

    # Similar tickets & articles matched by active alerts/services, hardware model/OS, or installed software
    signals = _signals_for_agent(agent)
    sim_tickets: list[tuple[int, dict[str, Any]]] = []
    for tk in all_tickets:
        tid = str(tk.get("id") or "")
        if not tid or tid in linked_t_ids:
            continue
        hay = " ".join(str(tk.get(k) or "") for k in ("title", "subject", "description", "resolution", "category"))
        score, reasons, matched = _score_text(hay, signals)
        if score > 0:
            if str(tk.get("status") or "") in ("resolved", "closed"):
                score += 2  # prefer tickets that already have a known fix
            sim_tickets.append((score, {
                "id": tid,
                "title": str(tk.get("title") or tk.get("subject") or tid),
                "status": str(tk.get("status") or "open"),
                "priority": str(tk.get("priority") or "normal"),
                "at": str(tk.get("updated_at") or tk.get("created_at") or tk.get("at") or ""),
                "reasons": reasons,
                "matchedTerms": matched,
            }))
    sim_tickets.sort(key=lambda x: (-x[0], x[1]["id"]))

    sim_articles: list[tuple[int, dict[str, Any]]] = []
    for art in all_articles:
        aid = str(art.get("id") or "")
        if not aid or aid in linked_a_ids:
            continue
        cid = str(art.get("customer_id") or "").strip()
        if cid and not in_scope(scope, cid, ""):
            continue
        tags = " ".join(str(tg) for tg in (art.get("tags") or []))
        hay = " ".join((str(art.get("title") or ""), str(art.get("category") or ""), tags, str(art.get("content") or "")[:2000]))
        score, reasons, matched = _score_text(hay, signals)
        if score > 0:
            sim_articles.append((score, {
                "id": aid,
                "title": str(art.get("title") or aid),
                "category": str(art.get("category") or ""),
                "reasons": reasons,
                "matchedTerms": matched,
            }))
    sim_articles.sort(key=lambda x: (-x[0], x[1]["id"]))

    return {
        "ok": True,
        "agentId": agent_id,
        "tickets": linked_tickets[:20],
        "articles": linked_articles[:20],
        "similarTickets": [x[1] for x in sim_tickets[:8]],
        "similarArticles": [x[1] for x in sim_articles[:8]],
    }


def _route_endpoint_knowledge(req: Any) -> None:
    try:
        aid = req.query("agentId", "").strip()
        if not aid:
            req.send(400, {"ok": False, "error": "agentId is required"})
            return
        req.send(200, endpoint_knowledge(req.data_dir, aid, customer_scope(req)))
    except KeyedError as exc:
        status = 403 if exc.key == "commonErrScope" else 404
        req.send(status, exc.refusal())
    except Exception as exc:
        req.service("log")(f"Endpoint knowledge error: {exc}")
        req.send(500, {"ok": False, "error": "Internal error"})


ROUTES = [
    ("GET", "/api/rmm/endpoint-knowledge", _route_endpoint_knowledge, "rmm"),
]
