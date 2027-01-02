"""Software licenses (/api/itam/licenses*): how many were bought, until when and for how much, who has one, and on how many endpoints the program was found.

{"licenses": [{"id", "name", "vendor", "customerId", "seats" (0: any number), "until", "price", "period", "supplier", "notes", "programs": ["Name*"],
               "holders": [{"id", "person" or "key", "name", "since"}], "told": what an alert was sent about}]} in itam.json (z9_itam_assets.py)
"""
from __future__ import annotations

import datetime
import fnmatch
import re
import secrets
from pathlib import Path
from typing import Any, Callable, Iterable

from z9_common import KeyedError, number_between
from z9_itam_assets import change_itam, day, line, read_itam, today

PERIODS = ("once", "month", "year")
_MOST, _MOST_HOLDERS, _MOST_FOUND = 1000, 5000, 200
WARN_DAYS = (30, 7)


# ── What is in use ──

def _programs(agent: dict[str, Any]) -> list[str]:
    inv = agent.get("inventory") if isinstance(agent.get("inventory"), dict) else {}
    return [str(s.get("name") or "") for s in inv.get("software") or [] if isinstance(s, dict) and s.get("name")]


def _fits(patterns: Iterable[str]) -> Callable[[str], bool]:
    """Whether a program is one of these. A * stands for any text."""
    found = re.compile("|".join(fnmatch.translate(p.lower().replace("[", "[[]")) for p in patterns) or "(?!)")
    return lambda name: bool(found.match(name.lower()))


def found_on(lic: dict[str, Any], agents: list[dict[str, Any]]) -> list[dict[str, str]]:
    """The endpoints that have the program: of the customer that the license belongs to, or of everybody."""
    fits, out = _fits(lic.get("programs") or []), []
    for a in agents if lic.get("programs") else ():
        if lic.get("customerId") and str(a.get("customer_id") or "") != lic["customerId"]:
            continue
        name = next((p for p in _programs(a) if fits(p)), "")
        if name:
            out.append({"agentId": str(a.get("agent_id") or ""), "name": str(a.get("hostname") or a.get("agent_id") or ""), "program": name})
    return sorted(out, key=lambda x: x["name"].lower())


def state_of(lic: dict[str, Any], found: int, now: str) -> dict[str, Any]:
    """In use is the larger of the two numbers: somebody who has one can use it on a computer that Z9 does not know, and the other way round."""
    used = max(found, len(lic.get("holders") or []))
    left = (datetime.date.fromisoformat(lic["until"]) - datetime.date.fromisoformat(now)).days if lic.get("until") else None
    return {"used": used, "over": max(0, used - lic["seats"]) if lic.get("seats") else 0, "daysLeft": left}


def check_licenses(data_dir: Path, notify: Callable[..., Any], lang: str = "en") -> None:
    """Alerts 30 days and 7 days before a license ends, when it has ended, and when more are in use than were bought. Each one once."""
    from z9_msp_fleet_data import fleet_agents
    from z9_page_text import fmt_text
    rows = read_itam(data_dir)["licenses"]
    if not rows:
        return
    agents, now, told = fleet_agents(data_dir), today(), {}
    for lic in rows:
        s, before = state_of(lic, len(found_on(lic, agents)), now), lic.get("told") or {}
        left = s["daysLeft"]
        step = "" if left is None or left > WARN_DAYS[0] else "ended" if left < 0 else f"{min(d for d in WARN_DAYS if left <= d)}:{lic['until']}"
        new = {"end": before.get("end", ""), "over": before.get("over", 0) if s["over"] else 0}
        if step and step != new["end"]:
            key, words = ("itamAlEnded", "The license {name} ended on {date}.") if left < 0 else ("itamAlEnds", "The license {name} ends on {date}.")
            text = fmt_text(lang, key, words, name=lic["name"], date=lic["until"])
            if notify("license_ending", lic["id"], lic["name"], text):
                new["end"] = step
        elif not step:
            new["end"] = ""
        if s["over"] > new["over"] and notify("license_over", lic["id"], lic["name"], fmt_text(lang, "itamAlOver", "{name}: {used} in use, {n} bought.", name=lic["name"], used=s["used"], n=lic["seats"])):
            new["over"] = s["over"]
        if new != {"end": before.get("end", ""), "over": before.get("over", 0)}:
            told[lic["id"]] = new
    if told:
        def run(doc: dict[str, Any]) -> None:
            for lic in doc["licenses"]:
                if lic["id"] in told:
                    lic["told"] = told[lic["id"]]
        change_itam(data_dir, run)


def check_and_tell(data_dir: Path, saved: dict[str, Any], notify: Callable[..., Any]) -> None:
    """check_licenses() with the alerts as they are set up. Each one goes out once, so not in the hours when the phones are silent."""
    from z9_alert_followup import anyone_wants
    from z9_alert_routing import get_alert_routing_config, is_in_quiet_hours
    from z9_page_text import resolve_report_lang
    if not is_in_quiet_hours(get_alert_routing_config(saved)):
        check_licenses(data_dir, lambda *a: notify(*a) or anyone_wants(data_dir, saved, "sslExpiry"), resolve_report_lang(saved))


# ── Pages ──

def licenses_for(data_dir: Path, scope: Any) -> list[dict[str, Any]]:
    from z9_rmm_roles import in_scope
    return [x for x in read_itam(data_dir)["licenses"] if in_scope(scope, x.get("customerId"), "")]


def _mine(req: Any) -> Callable[[dict[str, Any]], bool]:
    from z9_register_rights import customers_of
    from z9_rmm_roles import in_scope
    scope = customers_of(req)
    return lambda x: in_scope(scope, x.get("customerId"), "")


def _find(doc: dict[str, Any], lic_id: Any, mine: Callable[[dict[str, Any]], bool]) -> dict[str, Any]:
    row = next((x for x in doc["licenses"] if x["id"] == str(lic_id or "") and mine(x)), None)
    if row is None:
        raise KeyedError("itamErrGone", "It is no longer there. Somebody else may have deleted it.")
    return row


def _route_list(req: Any) -> None:
    from z9_currency import get_server_currency_info
    from z9_msp_fleet_data import fleet_agents
    from z9_register_rights import customers_of
    scope, now = customers_of(req), today()
    agents, rows = fleet_agents(req.data_dir, scope), []
    for lic in licenses_for(req.data_dir, scope):
        found = found_on(lic, agents)
        rows.append({**{k: v for k, v in lic.items() if k != "told"}, **state_of(lic, len(found), now), "foundCount": len(found), "found": found[:_MOST_FOUND]})
    count: dict[str, int] = {}
    for a in agents:
        for name in set(_programs(a)):
            count[name] = count.get(name, 0) + 1
    req.send(200, {"ok": True, "licenses": rows, "programs": sorted(count, key=lambda n: (-count[n], n.lower()))[:1500], **get_server_currency_info(saved=req.settings())})


def _route_save(req: Any) -> None:
    body, mine = req.body(allow_empty=False), _mine(req)
    programs = body.get("programs") if isinstance(body.get("programs"), list) else []
    new = {"name": line(body.get("name"), 120), "vendor": line(body.get("vendor"), 80), "customerId": line(body.get("customerId"), 64),
           "seats": int(number_between("seats", body.get("seats") or 0, 0, 10_000_000)), "until": day(body.get("until")), "price": number_between("price", body.get("price") or 0, 0, 1_000_000_000),
           "period": body.get("period") if body.get("period") in PERIODS else "once", "supplier": line(body.get("supplier"), 120), "notes": str(body.get("notes") or "").strip()[:4000],
           "programs": list(dict.fromkeys(x for x in (line(p, 160) for p in programs) if x.strip("* ")))[:20]}
    if not new["name"]:
        raise KeyedError("commonErrName", "Enter a name.")
    if not mine(new):
        raise KeyedError("commonErrScope", "Your role is limited to some customers. It can only change what belongs to them.")

    def run(doc: dict[str, Any]) -> str:
        if body.get("id"):
            row = _find(doc, body["id"], mine)
        else:
            if len(doc["licenses"]) >= _MOST:
                raise KeyedError("cmdbErrFull", f"No more than {_MOST} are possible.", {"n": _MOST})
            row = {"id": secrets.token_hex(6), "holders": []}
            doc["licenses"].append(row)
        row.update(new)
        return row["id"]
    req.send(200, {"ok": True, "id": change_itam(req.data_dir, run)})


def _route_holder(req: Any) -> None:
    """{id, person} or {id, key}: gives one to a person or to an item of the CMDB. {id, off}: takes it back."""
    from z9_cmdb_edit import wanted
    from z9_cmdb_items import load_items
    body, mine = req.body(allow_empty=False), _mine(req)
    holder = None
    if not body.get("off"):
        if body.get("key"):
            item = wanted(load_items(req), body["key"])
            holder = {"key": item["key"], "name": item["name"]}
        else:
            holder = {"person": line(body.get("person"), 120), "name": line(body.get("person"), 120)}
            if not holder["name"]:
                raise KeyedError("itamErrWho", "Enter a person, or choose a customer or a place.")

    def run(doc: dict[str, Any]) -> None:
        row = _find(doc, body.get("id"), mine)
        if holder is None:
            row["holders"] = [h for h in row["holders"] if h["id"] != body["off"]]
            return
        same = "key" if "key" in holder else "person"
        if any(str(h.get(same) or "").lower() == holder[same].lower() for h in row["holders"]):
            raise KeyedError("itamErrTwice", f"{holder['name']} already has one.", {"name": holder["name"]})
        if len(row["holders"]) >= _MOST_HOLDERS:
            raise KeyedError("cmdbErrFull", f"No more than {_MOST_HOLDERS} are possible.", {"n": _MOST_HOLDERS})
        row["holders"].append({"id": secrets.token_hex(4), "since": day(body.get("since"), today()), **holder})
    change_itam(req.data_dir, run)
    req.send(200, {"ok": True})


def _route_delete(req: Any) -> None:
    body, mine = req.body(allow_empty=False), _mine(req)
    change_itam(req.data_dir, lambda doc: doc["licenses"].remove(_find(doc, body.get("id"), mine)))
    req.send(200, {"ok": True})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/itam/licenses", _route_list, None, "itam:read"),
    ("POST", "/api/itam/licenses/save", _route_save, None, "itam:write"),
    ("POST", "/api/itam/licenses/holder", _route_holder, None, "itam:write"),
    ("POST", "/api/itam/licenses/delete", _route_delete, None, "itam:write"),
]
