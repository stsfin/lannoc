"""The network digest (/api/alerts/digest): the state of the map in numbers and names, sent to the alert channel."""
from __future__ import annotations

from typing import Any


def digest_facts(topo: dict[str, Any], wan_lat: dict[str, Any] | None = None, cert_warn_days: int = 14) -> dict[str, Any]:
    """The numbers and names of a digest. The page writes them in the user's language."""
    warn_days = max(1, min(180, int(cert_warn_days or 14)))
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    pools: list[str] = []
    certs: list[str] = []
    for n in nodes:
        name = n.get("label") or n.get("id")
        for p in ((n.get("metrics") or {}).get("pools") or []):
            if isinstance(p, dict) and not (p.get("healthy") is not False and str(p.get("status") or "ONLINE").upper() in ("ONLINE", "HEALTHY")):
                pools.append(f"{name}: {p.get('name')} ({p.get('status') or 'unhealthy'})")
        for s in (n.get("services") or []):
            days = (s.get("certDaysLeft") if s.get("certDaysLeft") is not None else s.get("tlsDaysLeft")) if isinstance(s, dict) else None
            if isinstance(days, int) and days <= warn_days:
                certs.append(f"{name}:{s.get('port')} ({days} d)")
    wan = wan_lat if isinstance(wan_lat, dict) and wan_lat.get("internetMs") is not None else {}
    return {"total": len(nodes), "online": sum(1 for n in nodes if n.get("online") is True),
            "offline": [str(n.get("label") or n.get("id")) for n in nodes if n.get("online") is False],
            "wanMs": wan.get("internetMs"), "lossPct": wan.get("lossPct") or 0, "pools": pools, "certs": certs}


def _first(items: list[str], most: int = 8) -> str:
    return ", ".join(items[:most]) + (f" +{len(items) - most}" if len(items) > most else "")


def build_digest_summary(facts: dict[str, Any], lang: str = "en") -> str:
    """digest_facts() as one line for the webhook, in the user's or customer's language."""
    from z9_page_text import fmt_text
    lines = [fmt_text(lang, "repDigestOnline", "{online}/{total} online, {offline} offline",
                      online=facts["online"], total=facts["total"], offline=len(facts["offline"]))]
    if facts["wanMs"] is not None:
        lines.append(fmt_text(lang, "repDigestWan", "WAN latency: {ms} ms (loss {loss}%)",
                              ms=facts["wanMs"], loss=facts["lossPct"]))
    for lkey, fallback, key in (
        ("repOfflineLbl", "Offline", "offline"),
        ("repDigestPools", "Storage pools", "pools"),
        ("repDigestCerts", "Expiring certificates", "certs"),
    ):
        if facts[key]:
            lines.append(f"{fmt_text(lang, lkey, fallback)}: {_first(facts[key])}")
    return " | ".join(lines)


def _route_digest(req: Any) -> None:
    from z9_page_text import resolve_report_lang
    lang = resolve_report_lang(req.settings(), accept_language=str(req.headers.get("Accept-Language") or ""))
    warn_days = int((req.service("alert_settings") or {}).get("certWarnDays", 14))
    facts = digest_facts(req.topology(), req.service("wan_latency").snapshot(), cert_warn_days=warn_days)
    msg = build_digest_summary(facts, lang=lang)
    res = req.service("alerts").send_now("digest", "Z9 Control Center", msg, lang=lang)
    req.send(200 if res["ok"] else 400, {**res, "summary": msg, "digest": facts, "lang": lang})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("POST", "/api/alerts/digest", _route_digest, None),
]
