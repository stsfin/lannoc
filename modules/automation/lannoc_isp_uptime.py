"""The internet connection over the last 30 days (/api/v25/isp-sla*): uptime, outages and speed tests beside what the plan promises."""
from __future__ import annotations

import datetime
import lannoc_status_history
import lannoc_wan_speedtest
from pathlib import Path
from typing import Any

from lannoc_common import number_between, to_float


def compute_isp_sla(settings: dict[str, Any], history_payload: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    """The internet connection over the last 30 days: how long the internet device on the map was up, its outages and the
    speed tests. What was not measured is None, never a guess."""
    cfg = settings.get("ispSla") if isinstance(settings.get("ispSla"), dict) else {}
    plan_down, plan_up = to_float(cfg.get("planDownMbps")), to_float(cfg.get("planUpMbps"))
    target = to_float(cfg.get("slaTargetPct")) or 99.5
    nodes = [n for n in topology.get("nodes") or [] if isinstance(n, dict) and n.get("id")]
    lines = {}
    for category in ("wan", "modem"):  # the internet itself; without it on the map, the modem
        lines = lines or {str(n["id"]): str(n.get("label") or n["id"]) for n in nodes if str(n.get("category") or "").lower() == category}

    seen = lannoc_status_history.device_history(data_dir, 30)
    uptimes = [seen[i]["uptime_pct"] for i in lines if (seen.get(i) or {}).get("uptime_pct") is not None]
    uptime = round(sum(uptimes) / len(uptimes), 2) if uptimes else None

    since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30)

    def recent(ts: Any) -> bool:
        try:
            at = datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        except ValueError:
            return False
        return (at if at.tzinfo else at.astimezone()) >= since

    # A router that reports its own line writes wan_down and wan_up under "wan": that is the one line on the map.
    only_line = next(iter(lines)) if len(lines) == 1 else ""
    outages, ended = [], {}
    for ev in (history_payload or {}).get("events") or []:  # newest first
        nid = str(ev.get("nodeId") or "") if isinstance(ev, dict) else ""
        nid = only_line if nid == "wan" and nid not in lines else nid
        if nid not in lines or not recent(ev.get("ts")):
            continue
        by_router = str(ev.get("kind")).startswith("wan_")
        if ev.get("kind") in ("online", "wan_up"):
            ended[(nid, by_router)] = ev["ts"]
        elif ev.get("kind") in ("offline", "wan_down"):
            outages.append({"ts": ev["ts"], "until": ended.pop((nid, by_router), ""), "label": lines[nid], "byRouter": by_router})

    def started(o: dict[str, Any]) -> float:
        return datetime.datetime.fromisoformat(str(o["ts"]).replace("Z", "+00:00")).timestamp()

    # The scan usually sees the same outage: it counts once.
    outages = [o for o in outages if not (o["byRouter"] and any(not x["byRouter"] and abs(started(x) - started(o)) <= 900 for x in outages))]
    for o in outages:
        del o["byRouter"]

    tests = [r for r in lannoc_wan_speedtest.get_status(data_dir, settings)["history"] if not r.get("error") and recent(r.get("ts"))]

    def average(key: str) -> float | None:
        vals = [v for v in (to_float(r.get(key)) for r in tests) if v]
        return round(sum(vals) / len(vals), 1) if vals else None

    down, up = average("down_mbps"), average("up_mbps")
    return {
        "ok": True,
        "config": {"ispName": str(cfg.get("ispName") or ""), "planDownMbps": plan_down, "planUpMbps": plan_up, "slaTargetPct": target},
        "hasLine": bool(lines),
        "uptimePct": uptime,
        "slaMet": None if uptime is None else uptime >= target,
        "outageCount": len(outages),
        "outages": outages[:25],
        "speedTests": len(tests),
        "avgDownMbps": down,
        "avgUpMbps": up,
        "avgLatencyMs": average("idle_ms"),
        "downCompliancePct": round(down / plan_down * 100, 1) if down and plan_down else None,
        "upCompliancePct": round(up / plan_up * 100, 1) if up and plan_up else None,
        "generatedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def _route_isp_sla_get(req: Any) -> None:
    req.send(200, compute_isp_sla(req.settings(), req.service("history_payload"), req.topology(), req.data_dir))


def _route_isp_sla_config(req: Any) -> None:
    body = req.body(allow_empty=True)

    def plan(key: str) -> float | None:
        return number_between(key, body[key], 0.1, 1_000_000) if body.get(key) not in (None, "", 0) else None
    cfg = {"ispName": str(body.get("ispName") or "").strip()[:80], "planDownMbps": plan("planDownMbps"), "planUpMbps": plan("planUpMbps"),
           "slaTargetPct": number_between("slaTargetPct", body.get("slaTargetPct") or 99.5, 50, 100)}
    req.update_settings(lambda saved: saved.update(ispSla=cfg))
    _route_isp_sla_get(req)


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v25/isp-sla",         _route_isp_sla_get,         None),
    ("POST", "/api/v25/isp-sla/config",  _route_isp_sla_config,      None),
]
