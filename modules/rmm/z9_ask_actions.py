"""Ask Z9, actions: reads "restart the print spooler on srv-01" as a proposal, and carries out what a person has confirmed.

propose() only fills in a card: nothing is stored or sent. There are four actions and no way to add one from a question or a
model: restart a service, isolate a computer, add a maintenance window, open a ticket. What the page sends after the click
goes through the role, the customers, a fresh confirmation and the war room locks again. No script is ever taken from a
question or a model.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import z9_rmm_agent as _rmm
from z9_ask_words import _REBOOT, _SERVICE, _any, stopped_services
from z9_common import KeyedError, to_float
from z9_rmm_endpoint_tools import _load_agents, allowed, endpoint, last_check_in
from z9_rmm_services import service_key, validate_service_name

_ISOLATE = _any("isolate quarantin eristä isoler isolier isoleer isola aísla aisl odizoluj izoluj izolova izoláld izolál isoleeri izolir изолир ізолю απομόν "
                "aonraigh leithlis einangra izoliuo izolē iżola izolo अलग_कर แยก 隔離 격리 izoleaz yalıt karantina isolasi karantin i-isolate ihiwalay 隔离 اعزل عزل الگ_کر")
_TICKET = _any("ticket tiket tiketti tikett ärende sak_for vikapyyn störungsmeldung incidencia chamado zgłoszeni požiadavk požadavek hibajegy pilet zahtev тикет заявк "
               "квиток звернен αίτημα ticéad beiðni bilet_za užklaus pieteikum टिकट ตั๋ว チケット 티켓 tichet zahtjev bilet destek_kayd tiketin 工单 工單 تذكرة ٹکٹ")
_WINDOW = _any("maintenance huolto huollo underhåll vedligehold vedlikehold wartung onderhoud mantenimiento manutenção manutenzione konserwac údržb karbantart hoolduse "
               "vzdrževan održavan одржава поддръж обслуговув συντήρησ cothabháil viðhald priežiūr apkop manutenzjoni mirëmbajt रखरखाव บำรุงรักษา メンテナンス 유지보수 점검 mentenan întreține bakım pemeliharaan pagmamantenisyo 维护 維護 صيانة الصيانة مینٹیننس دیکھ_بھال")
_HOURS = re.compile(r"(\d+)\s*(?:h\b|hour|tun|tim|stund|std|uur|uren|heure|hora|or[ae]\b|godzin|hodin|óra|órá|ur[aoe]?\b|sat|час|годин|ώρ|uair|klukk|valand|stund|siegħa|sigħat|orë|घंट|ชั่วโมง|時間|시간|saat|jam|oras|小时|小時|ساع|گھنٹ)")
_MINUTES = re.compile(r"(\d+)\s*(?:min|мин|хв|λεπ|nóim|mín|perc|मिनट|นาที|分|분|dakika|menit|دقيق|دقائق|منٹ)")
_SMALL = frozenset("a an the on at in for to of please now service services auf dem den der die das für bitte im le la les sur du de el en del por favor il lo su per på "
                   "för til i no na dla do w v z za ve palvelu palvelun palvelin koneella koneelta koneessa ole hyvä "
                   "pe te rog molim üzerinde lütfen di tolong ang ng sa pakiusap 上的 上 的 请 請 على في من فضلك پر کو کریں کا کی".split())
MAX_MINUTES = 7 * 24 * 60


def _named_service(agent: dict[str, Any], text: str) -> str:
    """The service in the question: one the endpoint has, else the word that is left. Never one the question does not name."""
    quoted = re.search(r"[\"'“„«]([^\"'”“»]{1,120})[\"'”“»]", text)
    known = [(str(s.get(k) or ""), str(s.get("name") or "")) for s in (agent.get("service_inventory") or {}).get("services") or [] if isinstance(s, dict) for k in ("display", "name")]
    known += [(n, n) for n in stopped_services(agent) or []]
    wanted = quoted[1].strip() if quoted else text
    for said, name in sorted(known, key=lambda x: -len(x[0])):
        if len(said) > 1 and re.search(rf"(?<![\w-]){re.escape(service_key(said))}(?![\w-])", wanted.lower()):
            return name
    if quoted:
        return wanted
    left = [w for w in re.sub(f"{_REBOOT}|{_SERVICE}", " ", text, flags=re.I).split() if w.strip("?!.,:").lower() not in _SMALL]
    return left[0].strip("?!.,:") if len(left) == 1 else ""


def _kind(text: str) -> str:
    """Which action the words ask for."""
    if re.search(_TICKET, text):
        return "ticket"
    if re.search(_WINDOW, text):
        return "maintenance"
    if re.match(rf"\W*(?:\w+\s+)?{_ISOLATE}", text):  # "isolate pc-7", not "which computers are isolated"
        return "isolate"
    return "restart_service" if re.search(_REBOOT, text) else ""


def propose(data_dir: Path, question: str, agent_ids: set[str] | None = None, hint: Any = None) -> dict[str, Any] | None:
    """The action the question asks for, for the card that the user confirms; None when it asks for none.
    It must name exactly one endpoint that the user may see. hint: what the Local AI made of a question whose words say
    nothing here. It can pick one of the four actions, and a service only when the question names it too."""
    from z9_ask_network import named_agents
    agents = {aid: a for aid, a in (_load_agents(data_dir).get("agents") or {}).items()
              if isinstance(a, dict) and not a.get("revoked") and (agent_ids is None or aid in agent_ids)}
    named = named_agents(agents, question)
    if len(named) != 1:
        return None
    agent = agents[named[0]]
    host = str(agent.get("hostname") or "")
    text = re.sub(rf"(?<![\w-]){re.escape(host)}(?![\w-])", " ", question, count=1, flags=re.I)
    low = text.lower()
    hint = hint if isinstance(hint, dict) else {}
    kind = _kind(low) or (hint["kind"] if hint.get("kind") in tuple(ACTIONS) else "")
    card = {"agent_id": named[0], "hostname": host, "online": last_check_in(agent)["online"]}
    if kind == "ticket":
        after = question.partition(":")[2].strip()
        return {"kind": "ticket", **card, "title": (after or question).strip()[:180]}
    if kind == "maintenance":
        minutes = int(m[1]) if (m := _MINUTES.search(low)) else int(m[1]) * 60 if (m := _HOURS.search(low)) else 60
        return {"kind": "maintenance", **card, "minutes": max(5, min(MAX_MINUTES, minutes))}
    if kind == "isolate":
        return {"kind": "isolate", **card}
    if kind == "restart_service":
        service = _named_service(agent, text)
        if not service and str(hint.get("service") or "").strip().lower() in low:
            service = str(hint.get("service") or "").strip()
        try:
            return {"kind": "restart_service", **card, "service": validate_service_name(service)}
        except ValueError:
            return {"kind": "restart_service", **card, "service": ""} if re.search(_SERVICE, low) else None
    return None


def _maintenance(data_dir: Path, agent: dict[str, Any], body: dict[str, Any], actor: str) -> dict[str, Any]:
    from z9_maintenance import save_window
    minutes = max(5, min(MAX_MINUTES, int(to_float(body.get("minutes")) or 60)))
    start = datetime.now(timezone.utc)
    return save_window(data_dir, {"name": f"Ask Z9: {agent.get('hostname') or agent['agent_id']}", "scope_type": "agent", "scope_id": agent["agent_id"], "recurrence": "once",
                                  "start_iso": start.isoformat(), "end_iso": (start + timedelta(minutes=minutes)).isoformat(), "show_status_banner": False})


def _ticket(data_dir: Path, agent: dict[str, Any], body: dict[str, Any], actor: str) -> dict[str, Any]:
    from z9_tickets import create_ticket
    if not str(body.get("title") or "").strip():
        raise KeyedError("errFillIn", "Fill in the field first.")
    return create_ticket(data_dir, {"title": body["title"], "description": body.get("description"), "priority": body.get("priority"), "agent_id": agent["agent_id"],
                                    "hostname": agent.get("hostname"), "customer_id": agent.get("customer_id"), "source": "ask_z9"}, actor=actor)


def _restart_service(data_dir: Path, agent: dict[str, Any], body: dict[str, Any], actor: str) -> dict[str, Any]:
    from z9_rmm_services import queue_service_operation
    return queue_service_operation(data_dir, agent["agent_id"], "restart", service_name=str(body.get("service") or "").strip(), actor=actor)


def _isolate(data_dir: Path, agent: dict[str, Any], body: dict[str, Any], actor: str) -> dict[str, Any]:
    from z9_rmm_endpoint_checks import queue_isolation
    return queue_isolation(data_dir, agent, True, str(body.get("reason") or "").strip()[:200], actor=actor)


# kind: (what does it, the RMM permission it needs, whether it interrupts who works on that computer)
ACTIONS = {
    "restart_service": (_restart_service, "rmm_scripting", True),
    "isolate": (_isolate, "rmm_scripting", True),
    "maintenance": (_maintenance, "rmm_update_scheduler", False),
    "ticket": (_ticket, "rmm_view", False),
}


def _route_act(req: Any) -> None:
    from z9_warroom import lock_refusal
    body = req.body() or {}
    kind, aid = str(body.get("kind") or ""), str(body.get("agent_id") or "").strip()
    if kind not in ACTIONS:
        raise KeyedError("errUnknownAction", "Unknown action.")
    do, permission, interrupts = ACTIONS[kind]
    if not allowed(req, permission, [aid]):
        return
    if not req.step_up_available():
        req.send(403, {"ok": False, "error_key": "authSetupRequired", "error": "Set up this server first."})
        return
    step_up = req.check_step_up(body)
    if not step_up:
        req.send(403, {"ok": False, "step_up_required": True, "error_key": "commonStepUpNeeded", "error": "Confirm with your PIN or password, a passkey or single sign-on, and try again."})
        return
    agent = {**endpoint(req.data_dir, aid), "agent_id": aid}
    if interrupts and lock_refusal(req, body, aid, agent.get("hostname"), agent.get("ip")):
        return
    actor = req.actor(step_up)
    res = do(req.data_dir, agent, body, actor)
    if res.get("ok"):
        _rmm._append_audit(req.data_dir, {"action": f"ask_z9_{kind}", "agent_id": aid, "actor": actor})
    cmd = str((res.get("command") or {}).get("cmd_id") or "")
    req.send_result({"ok": True, "cmd_id": cmd, "ticket_id": str((res.get("ticket") or {}).get("id") or "")} if res.get("ok") else res)


ROUTES = [
    ("POST", "/api/v56/rmm-agent/ask/act", _route_act, "rmm"),
]
