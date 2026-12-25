"""Texts from the local AI: the executive summary, the incident report, the triage step of a flow, and explanations of a change or a CVE."""
from __future__ import annotations

import datetime as _dt
import html as _html
import re
import secrets
import time
from pathlib import Path
from typing import Any

from lannoc_common import first_node_ip, is_node_online, KeyedError, node_ips, number_between
from lannoc_local_ai import _ai_effective_lang, _ai_error, _call_local_llm, set_v51_data_dir
from lannoc_map_query import _is_down


def _severity_said(answer: str) -> str:
    """The first severity an answer names. "Not critical" is none, and a list of all three only repeats the question."""
    low = re.sub(r"critical\W+(?:or\W+)?warn(?:ing)?\W+(?:or\W+)?ignore\b", " ", answer.lower())
    low = re.sub(r"\b(?:not|non|no|isn't|never|nothing)\b[\s-]+(?:\w+\s+){0,2}?critical\b", " ", low)
    m = re.search(r"\b(critical|warn|ignore)", low)
    return m.group(1) if m else "warn"


def ai_triage_for_flow(saved: dict[str, Any], text: str, mode: str = "triage", instruction: str = "") -> dict[str, Any]:
    raw = str(text or "").strip()[:3000]
    m = str(mode or "triage").strip().lower()
    sys_p = "You are a concise NOC triage assistant. Reply in plain text without markdown fences."
    if m == "triage":
        user_p = f"{instruction or 'Classify severity as CRITICAL, WARN, or IGNORE and give a 1-sentence reason.'}\n\nInput:\n{raw}"
    elif m == "extract":
        user_p = f"{instruction or 'Extract key host, IP, and issue into a single JSON object.'}\n\nInput:\n{raw}"
    else:
        user_p = f"{instruction or 'Summarize this NOC output into 2 concise sentences for a helpdesk ticket.'}\n\nInput:\n{raw}"

    if m == "triage":
        sys_p += " Start your answer with exactly one of the words CRITICAL, WARN or IGNORE, whatever its language."

    ans, src = _call_local_llm(saved, sys_p, user_p, timeout=90)
    if not ans:  # nothing is guessed: whoever reads the text gets it as it came
        return {"ok": False, "source": src, "mode": m, "severity": "unknown", "branch": "fail", "summary": raw[:600],
                "reason": str(getattr(src, "why", None) or "The local AI is switched off.")}
    severity = _severity_said(ans)
    return {
        "ok": True,
        "source": src,
        "mode": m,
        "severity": severity,
        "branch": "fail" if (m == "triage" and severity == "ignore") else "ok",
        "summary": ans[:600],
    }


def generate_ai_exec_summary(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, lang: str = "") -> dict[str, Any]:
    lang = _ai_effective_lang(saved, lang)
    nodes = (topology or {}).get("nodes") or []
    online = sum(1 for n in nodes if is_node_online(n))
    offline = [str(n.get("label") or first_node_ip(n) or n.get("id")) for n in nodes if _is_down(n)]
    watts = 0.0
    try:
        from lannoc_power_cost import build_power_cost_summary
        from lannoc_racks import load_rack_cabinets
        pc = build_power_cost_summary(saved, topology, cabinets=load_rack_cabinets(data_dir))
        watts = float(pc.get("totalWatts") or 0.0)
    except Exception:
        pass
    facts = f"Total devices: {len(nodes)}, Online: {online}, Offline ({len(offline)}): {', '.join(offline[:8]) or 'none'}"
    unknown = len(nodes) - online - len(offline)
    facts += (f", Not checked: {unknown}" if unknown > 0 else "") + (f", Estimated Rack Load: {watts:g}W." if watts > 0 else ".")
    sys_p = f"You are a senior Network Operations Director. Write a concise executive NOC summary in language '{lang}' with 3 short sections: Health Overview, Top Risks, and Recommended Actions. Use only the facts you are given and make nothing up."
    ans, src = _call_local_llm(saved, sys_p, facts, timeout=90, lang=lang)
    if not ans:
        ans = "\n".join([
            f"Devices: {len(nodes)}. Online: {online}. Offline: {len(offline)}." + (f" Not checked: {unknown}." if unknown > 0 else ""),
            *([f"Offline now: {', '.join(offline[:20])}{' …' if len(offline) > 20 else ''}"] if offline else []),
            *([f"Power use of the racks: {watts:g} W"] if watts > 0 else []),
        ])
    return {"ok": True, "source": src, **_ai_error(src), "lang": lang, "facts": facts, "narrative": ans,
            "counts": {"total": len(nodes), "online": online, "offline": len(offline), "unknown": unknown, "offlineNames": offline[:20], "watts": watts},
            "generatedAt": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())}


def draft_ai_incident_report(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, body: dict[str, Any], events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """An incident report from what Z9 knows. events: what was recorded of the device, oldest first ({ts, field, from, to}).
    Without a model the parts nobody has filled in stay empty: a report for a customer must not state what nobody saw."""
    device = str(body.get("device") or body.get("nodeId") or "").strip()[:80]
    if not device:
        raise KeyedError("aiErrDevice", "Enter the device the incident was about.")
    title = str(body.get("title") or "").strip()[:120] or f"Incident report: {device}"
    duration_min = int(number_between("durationMin", body.get("durationMin") or 15, 1, 525600))
    notes = str(body.get("notes") or "").strip()[:1500]
    lang = _ai_effective_lang(saved, str(body.get("lang") or "").strip()[:8])

    nodes = [n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict)]
    node_map = {str(n.get("id")): n for n in nodes}
    matched = next((n for n in nodes if device.lower() in (str(n.get("id") or "").lower(), str(n.get("label") or "").lower(), *node_ips(n))), None) or {}
    dev_ip = first_node_ip(matched) or "-"
    dev_lbl = str(matched.get("label") or device)
    mid = str(matched.get("id") or "")
    joined: list[str] = []
    for e in (topology or {}).get("links") or []:
        ends = [str(e.get("from") or e.get("source") or ""), str(e.get("to") or e.get("target") or "")]
        if mid and mid in ends:
            joined += [x for x in ends if x != mid and x in node_map and x not in joined]
    near = [f"{node_map[x].get('label') or x} ({first_node_ip(node_map[x]) or '-'})" for x in joined[:10]]
    sla_pct = round((duration_min / (30.0 * 24.0 * 60.0)) * 100.0, 4)
    timeline = [f"{e.get('ts')}: {e.get('field')} {e.get('from') + ' -> ' if e.get('from') else ''}{e.get('to')}" for e in events or []]

    sys_p = (
        f"You are a senior SRE/NOC Incident Commander writing in language '{lang}'. "
        "Draft a client-ready Incident Report in Markdown with sections: "
        "1) Summary, 2) Timeline, 3) Impact, 4) Possible causes and follow-ups, 5) Update email to the customer. "
        "Use only the facts below. Do not make up times, causes, actions or a recovery: where a fact is missing, write [to fill in]."
    )
    user_p = (f"Title: {title}\nDevice: {dev_lbl} ({dev_ip})\nDuration: {duration_min} min ({sla_pct}% of 30 days)\n"
              f"Connected directly to it: {', '.join(near) or 'nothing on the map'}\nRecorded events: {'; '.join(timeline) or 'none'}\nNotes: {notes or 'none'}")
    ans, src = _call_local_llm(saved, sys_p, user_p, timeout=90, lang=lang)
    now_txt = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())

    if not ans:
        ans = "\n".join([
            f"# {title}", "",
            f"- Device: {dev_lbl} ({dev_ip})", f"- Duration: {duration_min} min ({sla_pct}% of 30 days)", f"- Written: {now_txt}", "",
            "## 1. Summary", notes or "[to fill in]", "",
            "## 2. Timeline", *([f"- {x}" for x in timeline] or ["[to fill in: Z9 recorded nothing about this device in the last 24 hours]"]), "",
            "## 3. Connected directly to the device", *([f"- {x}" for x in near] or ["- nothing on the map"]), "",
            "## 4. Cause and follow-ups", "[to fill in]",
        ])

    brand_name = "Z9 Control Center"
    logo_html = ""
    try:
        from lannoc_branding import get_branding_config
        br = get_branding_config(saved, data_dir)
        if br.get("enabled") and br.get("applyToReports", True):
            brand_name = br.get("brandName") or "Z9 Control Center"
            if br.get("reportLogoUrl"):
                logo_html = f'<img src="{_html.escape(br["reportLogoUrl"])}" style="max-height:44px;max-width:220px;object-fit:contain;margin-right:12px" />'
    except Exception:
        pass

    html_doc = f"""<!doctype html><html><head><meta charset="utf-8"><title>{_html.escape(title)}</title>
<style>body{{font-family:system-ui,-apple-system,sans-serif;max-width:840px;margin:28px auto;padding:0 18px;color:#0f172a;line-height:1.55}}
.hdr{{display:flex;align-items:center;border-bottom:2px solid #0ea5e9;padding-bottom:10px;margin-bottom:18px}}
pre{{white-space:pre-wrap;background:#f8fafc;border:1px solid #e2e8f0;padding:16px;border-radius:8px;font-family:inherit}}</style></head>
<body><div class="hdr">{logo_html}<div><h1 style="margin:0;font-size:20px">{_html.escape(title)}</h1><div style="color:#64748b;font-size:12px">{_html.escape(brand_name)} · {_html.escape(now_txt)}</div></div></div>
<pre>{_html.escape(ans)}</pre></body></html>"""

    return {
        "ok": True,
        "id": "air_" + secrets.token_hex(4),
        "title": title,
        "device": dev_lbl,
        "ip": dev_ip if matched else "",
        "durationMin": duration_min,
        "slaImpactPct": sla_pct,
        "source": src, **_ai_error(src),
        "markdown": ans,
        "html": html_doc,
        "createdAt": now_txt,
    }


def ai_explain_diff_or_cve(saved: dict[str, Any], content: str, kind: str = "diff", lang: str = "") -> dict[str, Any]:
    raw = str(content or "").strip()[:4000]
    if not raw:
        raise KeyedError("errFillIn", "Fill in the field first.")
    lang = _ai_effective_lang(saved, lang)
    sys_p = f"You are a network security engineer writing in '{lang}'. Explain the security/operational impact of this {kind} in 3 bullets and provide a concise remediation checklist or Ansible/CLI fix."
    ans, src = _call_local_llm(saved, sys_p, raw, timeout=90, lang=lang)
    if not ans:  # only a model can explain it: no ready-made text that looks like an analysis
        raise getattr(src, "why", None) or KeyedError("aiErrOff", "The local AI is not set up or did not answer. Check it in Settings.")
    return {"ok": True, "source": src, "kind": kind, "explanation": ans}


def _route_ai_exec_summary(req: Any) -> None:
    set_v51_data_dir(req.data_dir)
    body = req.body(allow_empty=True)
    cur = req.settings()
    req.send(200, generate_ai_exec_summary(cur, req.topology(), req.data_dir, lang=str(body.get("lang") or "")))


def _device_events(req: Any, topo: dict[str, Any], device: str) -> list[dict[str, Any]]:
    """What was recorded of a device in the last 24 hours, oldest first, at most 12."""
    want = device.strip().lower()
    node = next((n for n in topo.get("nodes") or [] if want and want in (str(n.get("id") or "").lower(), str(n.get("label") or "").lower(), *node_ips(n))), None)
    if node is None:
        return []
    from lannoc_device_history import get_device_history
    since, out = time.time() - 86400, []
    for e in get_device_history(req.data_dir, str(node.get("id")), req.service("history").get_payload())["entries"]:
        try:
            if _dt.datetime.fromisoformat(str(e.get("ts")).replace("Z", "+00:00")).timestamp() >= since:
                out.append(e)
        except ValueError:
            continue
    return out[:12][::-1]


def _route_ai_incident_report(req: Any) -> None:
    body = req.body(allow_empty=True)
    topo = req.topology()
    req.send(200, draft_ai_incident_report(req.settings(), topo, req.data_dir, body, events=_device_events(req, topo, str(body.get("device") or ""))))


def _route_ai_explain(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, ai_explain_diff_or_cve(req.settings(), str(body.get("content") or ""), kind=str(body.get("kind") or "diff"), lang=str(body.get("lang") or "")))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("POST", "/api/v51/ai/exec-summary",     _route_ai_exec_summary,       None),
    ("POST", "/api/v51/ai/incident-report",  _route_ai_incident_report,    None),
    ("POST", "/api/v51/ai/explain",          _route_ai_explain,            None),
]
