"""The scorecard of all endpoints: updates, online now, encryption and hardware, on the page and as a printable one."""
from __future__ import annotations

import html
import re
import time
from typing import Any

from lannoc_comstore import get_comstore_state
from lannoc_compliance_log import query_compliance_audit
from lannoc_config_rules import public_config_compliance_state
from lannoc_endpoint_blocks import get_endpoint_flow_blocks
from lannoc_page_text import language_script, tx
from lannoc_patch_approval import get_patch_enterprise_state


def _grade_for_score(score: float | None) -> str:
    if score is None:
        return "—"
    for limit, grade in ((95, "A+"), (90, "A"), (85, "B+"), (80, "B"), (70, "C"), (60, "D")):
        if score >= limit:
            return grade
    return "F"


def _pending_updates(a: dict[str, Any]) -> int | None:
    """Open updates of an endpoint, or None while it has not reported an update scan."""
    tel = a.get("telemetry") if isinstance(a.get("telemetry"), dict) else {}
    if tel.get("updates_scanned_at") or tel.get("available_updates") or tel.get("pending_updates"):
        return int(tel.get("pending_updates") or 0)
    pend = a.get("pending_updates")
    if isinstance(pend, list):
        return len(pend)
    return int(pend) if pend is not None else None


def _disk_encrypted(a: dict[str, Any]) -> bool | None:
    """Whether the system disk is encrypted, or None while the endpoint has not said."""
    tel = a.get("telemetry") if isinstance(a.get("telemetry"), dict) else {}
    if isinstance(tel.get("bitlocker_active"), bool):
        return tel["bitlocker_active"]
    status = str((((a.get("inventory") or {}).get("encryption") or {}).get("status")) or "").strip().lower()
    if status in ("on", "encrypted", "1"):
        return True
    if status in ("off", "unencrypted", "0"):
        return False
    return bool(a["bitlocker_enabled"]) if a.get("bitlocker_enabled") is not None else None


def _hardware_reasons(a: dict[str, Any]) -> list[str] | None:
    """What is wrong with the hardware (empty = nothing), or None while the endpoint has reported none of it."""
    tel = a.get("telemetry") if isinstance(a.get("telemetry"), dict) else {}
    health = (a.get("inventory") or {}).get("hardware_health") or {}
    fill = [float(d["used_pct"]) for d in tel.get("disks") or [] if isinstance(d, dict) and d.get("used_pct") is not None]
    if a.get("disk_pct") is not None:
        fill.append(float(a["disk_pct"]))
    smart = [str(d.get("health") or "") for d in health.get("disks") or [] if isinstance(d, dict) and d.get("health")]
    age = float(a.get("hardware_age_years") or 0)
    if not fill and not smart and not age:
        return None
    out = []
    if fill and max(fill) >= 88:
        out.append(f"Disk {max(fill):.0f}% full")
    if any(re.search(r"unhealthy|warning|degraded|fail|pred|bad|error", h, re.I) for h in smart):
        out.append("Disk health warning")
    if age >= 4.0:
        out.append(f"Hardware age {age:.1f}y")
    return out


def _share(values: list[bool | None]) -> float | None:
    """Percentage of True among the known values; None when nothing is known."""
    known = [v for v in values if v is not None]
    return round(100.0 * sum(known) / len(known), 1) if known else None


def _weighted(parts: list[tuple[float, float | None]]) -> float | None:
    """Weighted average over the parts that are known."""
    known = [(w, v) for w, v in parts if v is not None]
    return round(sum(w * v for w, v in known) / sum(w for w, _ in known), 1) if known else None


def _epoch_seconds(value: Any) -> float:
    """Agent ``last_seen`` is an ISO-8601 string (``last_seen_ts`` is epoch seconds); accept either, never raise."""
    if value in (None, ""):
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        pass
    try:
        from datetime import datetime, timezone

        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except (TypeError, ValueError):
        return 0.0


def compute_executive_scorecard(
    agents: list[dict[str, Any]],
    customer_id: str = "",
    site: str = "",
    incidents: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Executive Health Scorecard: updates, online now, encryption and hardware, from what the endpoints report.

    A value nobody has reported is None and left out of the score, never counted as good or bad."""
    now = int(time.time())
    scoped = []
    for a in (agents or []):
        if a.get("revoked"):
            continue
        if customer_id and str(a.get("customer_id") or a.get("customer") or "").strip() != customer_id:
            continue
        if site and str(a.get("site") or "").strip() != site:
            continue
        scoped.append(a)

    def measure(rows: list[dict[str, Any]]) -> dict[str, float | None]:
        online = []
        for x in rows:
            seen = _epoch_seconds(x.get("last_seen_ts")) or _epoch_seconds(x.get("last_seen"))
            online.append(bool(x.get("online")) or (seen > 0 and (now - seen) < 600))
        pend = [_pending_updates(x) for x in rows]
        hw = [_hardware_reasons(x) for x in rows]
        return {
            "online_n": sum(online),
            "online": _share(online),
            "patch": _share([None if p is None else p == 0 for p in pend]),
            "enc": _share([_disk_encrypted(x) for x in rows]),
            "hw": _share([None if r is None else not r for r in hw]),
        }

    by_cust: dict[str, list[dict[str, Any]]] = {}
    names: dict[str, str] = {}
    lifecycle_flags: list[dict[str, Any]] = []
    for a in scoped:
        cid = str(a.get("customer_id") or a.get("customer") or "")
        by_cust.setdefault(cid, []).append(a)
        names[cid] = str(a.get("customer_name") or names.get(cid) or cid)
        reasons = _hardware_reasons(a)
        if reasons:
            lifecycle_flags.append({
                "agent_id": a.get("id") or a.get("agent_id") or "",
                "hostname": a.get("hostname") or a.get("name") or "unknown",
                "customer": names[cid],
                "reasons": reasons,
            })

    m = measure(scoped)
    # Factor open high/critical incidents gently into the online share.
    open_crit = len([i for i in (incidents or []) if str(i.get("severity") or "").lower() in ("critical", "high") and not i.get("resolved")])
    uptime = None if m["online"] is None else round(max(0.0, m["online"] - min(10.0, open_crit * 0.5)), 2)
    composite = _weighted([(0.35, m["patch"]), (0.30, uptime), (0.20, m["enc"]), (0.15, m["hw"])])
    breakdown = []
    for cid, rows in sorted(by_cust.items(), key=lambda x: (not x[0], names[x[0]].lower())):
        c = measure(rows)
        sc = _weighted([(0.4, c["patch"]), (0.35, c["online"]), (0.25, c["enc"])])
        breakdown.append({
            "customer": names[cid],
            "endpoints": len(rows),
            "online_pct": c["online"],
            "patch_pct": c["patch"],
            "encryption_pct": c["enc"],
            "score": sc,
            "grade": _grade_for_score(sc),
        })

    return {
        "generated_at": now,
        "customer_id": customer_id or "all",
        "site": site or "all",
        "total_endpoints": len(scoped),
        "online_endpoints": m["online_n"],
        "patch_compliance_pct": m["patch"],
        "sla_uptime_pct": uptime,
        "encryption_pct": m["enc"],
        "hardware_health_pct": m["hw"],
        "composite_score": composite,
        "grade": _grade_for_score(composite),
        "lifecycle_flags": lifecycle_flags[:50],
        "customer_breakdown": breakdown,
    }


def render_scorecard_html(sc: dict[str, Any], nonce: str = "") -> str:
    """Printable scorecard. Text is English in the HTML and carries data-i18n keys (ui.<key>, {name} params in
    data-i18n-p); the nonce'd script swaps in the viewer's language from the same packs the console uses."""
    def pct(v: Any) -> str:
        return "—" if v is None else f"{v}%"

    rows = "".join(
        f"<tr><td>{html.escape(str(b['customer'])) or tx('v61NoCustomer', 'No customer')}</td><td>{b['endpoints']}</td>"
        f"<td>{pct(b['online_pct'])}</td><td>{pct(b['patch_pct'])}</td>"
        f"<td>{pct(b['encryption_pct'])}</td><td><b>{html.escape(str(b['grade']))}</b> ({'—' if b['score'] is None else b['score']})</td></tr>"
        for b in sc.get("customer_breakdown", [])
    )
    grade = str(sc.get("grade", ""))
    script = language_script(nonce)
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<title>Z9 Control Center — Executive Health Scorecard</title>"
        "<style>body{font-family:system-ui,sans-serif;background:#0b1220;color:#e5e7eb;padding:24px}"
        ".kpis{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin:16px 0}"
        ".kpi{background:#111a2e;border:1px solid #22304d;border-radius:10px;padding:12px;text-align:center}"
        "table{width:100%;border-collapse:collapse;margin-top:16px}th,td{padding:8px 10px;border-bottom:1px solid #22304d;text-align:left}</style>"
        "</head><body>"
        f"<h1>Z9 Control Center — {tx('v83ScTitle', 'Executive Health Scorecard (Grade {grade})', {'grade': grade})}</h1>"
        f"<div class='kpis'>"
        f"<div class='kpi'><div>{tx('v83ScComposite', 'Composite')}</div><h2>{'—' if sc['composite_score'] is None else str(sc['composite_score']) + '/100'}</h2></div>"
        f"<div class='kpi'><div>{tx('v83ScPatch', 'Patch Compliance')}</div><h2>{pct(sc['patch_compliance_pct'])}</h2></div>"
        f"<div class='kpi'><div>{tx('v47MobOnline', 'Online')}</div><h2>{pct(sc['sla_uptime_pct'])}</h2></div>"
        f"<div class='kpi'><div>{tx('v83ScEncryption', 'Encryption')}</div><h2>{pct(sc['encryption_pct'])}</h2></div>"
        f"<div class='kpi'><div>{tx('v83ScHardware', 'Hardware Health')}</div><h2>{pct(sc['hardware_health_pct'])}</h2></div>"
        f"</div>"
        f"<table><thead><tr><th>{tx('v75Customer', 'Customer')}</th><th>{tx('v83ScEndpoints', 'Endpoints')}</th>"
        f"<th>{tx('v47MobOnline', 'Online')}</th><th>{tx('v83ScPatched', 'Patched')}</th>"
        f"<th>{tx('v69MobEnc', 'Encrypted')}</th><th>{tx('v83ScGrade', 'Grade')}</th></tr></thead>"
        f"<tbody>{rows or ('<tr><td colspan=6>' + tx('v83ScNoEndpoints', 'No endpoints in scope') + '</td></tr>')}</tbody></table>"
        f"{script}"
        "</body></html>"
    )


def route_v82_overview(req: Any) -> None:
    from lannoc_msp_fleet_data import customer_scope
    from lannoc_rmm_agent import list_rmm_agents
    from lannoc_rmm_endpoint_tools import scoped_agent_ids, visible
    scope, ids = customer_scope(req), scoped_agent_ids(req)
    ags = visible(req, list_rmm_agents(req.data_dir).get("agents") or [])
    comstore = get_comstore_state(req.data_dir)
    if scope is not None:  # a role limited to some customers
        comstore = {**comstore, "deployments": [d for d in comstore.get("deployments") or [] if d.get("targets") and set(d["targets"]) <= ids]}
    req.send(200, {
        "ok": True,
        "patch_enterprise": get_patch_enterprise_state(req.data_dir),
        "config_compliance": public_config_compliance_state(req.data_dir),
        "scorecard": compute_executive_scorecard(ags),
        "comstore": comstore,
        "compliance_audit": None if scope is not None else query_compliance_audit(req.data_dir, limit=25),
        "flow_blocks": get_endpoint_flow_blocks(),
    })


def route_v82_scorecard(req: Any) -> None:
    import secrets as _secrets
    from lannoc_rmm_agent import list_rmm_agents
    from lannoc_rmm_endpoint_tools import visible
    ags = visible(req, list_rmm_agents(req.data_dir).get("agents") or [])
    cid = req.query("customer_id", "").strip()
    site = req.query("site", "").strip()
    fmt = req.query("format", "json").lower()
    sc = compute_executive_scorecard(ags, customer_id=cid, site=site)
    if fmt == "html":
        nonce = _secrets.token_urlsafe(16)
        req.send_bytes(
            200,
            "text/html; charset=utf-8",
            render_scorecard_html(sc, nonce=nonce).encode("utf-8"),
            {"Content-Security-Policy": f"default-src 'none'; style-src 'unsafe-inline'; script-src 'self' 'nonce-{nonce}'; connect-src 'self'"},
        )
    else:
        req.send(200, {"ok": True, "scorecard": sc})


ROUTES = [
    ("GET", "/api/v82/overview", route_v82_overview, "rmm"),
    ("GET", "/api/v82/scorecard", route_v82_scorecard, "rmm"),
]
