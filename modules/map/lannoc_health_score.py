"""The health score of the network (/api/v26/health-score), with what lowers it."""
from __future__ import annotations

import datetime
from typing import Any


def compute_health_score(
    topo: dict[str, Any],
    sla_data: dict[str, Any] | None = None,
    vlan_audit: dict[str, Any] | None = None,
    expiry_events: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    known = [n for n in nodes if isinstance(n.get("online"), bool)]
    away = [n for n in known if not n["online"] and n.get("mobileDevice")]
    offline = [n for n in known if not n["online"] and not n.get("mobileDevice")]
    crit_nodes = [n for n in known if n.get("critical") and not n.get("mobileDevice")]
    crit_offline = [n for n in crit_nodes if not n["online"]]

    # Weighted 100-point score. What nobody has measured is left out, and the others make up the 100.
    # - Availability: 40 pts, 30 of them for the critical devices when there are any
    # - WAN / ISP SLA: 25 pts
    # - Security / Exposed Ports audit: 20 pts
    # - SSL / Domain / Warranty expiries: 15 pts
    avail_score = None
    if known:
        gone = len(offline) / len(known)
        avail_score = round(40.0 - (30.0 * len(crit_offline) / len(crit_nodes) + 10.0 * gone if crit_nodes else 40.0 * gone), 1)

    uptime_pct, sla_met = (sla_data or {}).get("uptimePct"), (sla_data or {}).get("slaMet")
    wan_score = None if uptime_pct is None else round(max(0.0, min(25.0, uptime_pct / 4.0 - (0.0 if sla_met else 4.0))), 1)

    high_risk = int((vlan_audit or {}).get("highRiskCount", 0))
    med_risk = int((vlan_audit or {}).get("mediumRiskCount", 0))
    sec_penalty = min(20.0, high_risk * 4.0 + med_risk * 1.0)
    sec_score = round(max(0.0, 20.0 - sec_penalty), 1)

    exp_list = expiry_events or []
    expired_cnt = sum(1 for e in exp_list if e.get("urgency") == "expired")
    crit_exp_cnt = sum(1 for e in exp_list if e.get("urgency") == "critical")
    warn_exp_cnt = sum(1 for e in exp_list if e.get("urgency") == "warning")
    exp_penalty = min(15.0, expired_cnt * 6.0 + crit_exp_cnt * 3.0 + warn_exp_cnt * 1.0)
    exp_score = round(max(0.0, 15.0 - exp_penalty), 1)

    parts = [(got, most) for got, most in ((avail_score, 40), (wan_score, 25), (sec_score, 20), (exp_score, 15)) if got is not None]
    if avail_score is None and wan_score is None:  # an empty map has no health
        total_score, grade, status = None, "", "none"
    else:
        total_score = int(round(max(0.0, min(100.0, 100.0 * sum(p[0] for p in parts) / sum(p[1] for p in parts)))))
        grade = "A" if total_score >= 90 else ("B" if total_score >= 78 else ("C" if total_score >= 62 else "D"))
        status = "ok" if total_score >= 80 else ("warn" if total_score >= 60 else "err")

    return {
        "ok": True,
        "score": total_score,
        "grade": grade,
        "status": status,
        "breakdown": {
            "availability": {"score": avail_score, "max": 40, "online": len(known) - len(offline) - len(away), "away": len(away), "total": len(known), "unknown": len(nodes) - len(known), "criticalOffline": len(crit_offline)},
            "wanSla": {"score": wan_score, "max": 25, "uptimePct": uptime_pct, "slaMet": sla_met},
            "security": {"score": sec_score, "max": 20, "highRisk": high_risk, "mediumRisk": med_risk},
            "expiries": {"score": exp_score, "max": 15, "expired": expired_cnt, "critical": crit_exp_cnt, "warning": warn_exp_cnt},
        },
        "computedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def _route_health_score(req: Any) -> None:
    from lannoc_isp_uptime import compute_isp_sla
    from lannoc_vlan_audit import compute_vlan_and_nat_audit
    from lannoc_expiry_calendar import expiry_events
    topo = req.topology()
    sla = compute_isp_sla(req.settings(), req.service("history").get_payload(), topo, req.data_dir)
    vlans = compute_vlan_and_nat_audit(topo, (topo.get("meta") or {}).get("router"))
    req.send(200, compute_health_score(topo, sla, vlans, expiry_events(req, topo)))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v26/health-score", _route_health_score, None),
]
