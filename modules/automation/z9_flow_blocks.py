"""The blocks of a flow, one function for each. The flow engine calls run_block()."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from z9_common import KeyedError, now_iso, url_without_secrets
from z9_flow_conditions import eval_flow_condition
from z9_flow_cmdb_blocks import cmdb_create as _cmdb_create, cmdb_lookup as _cmdb_lookup, cmdb_update as _cmdb_update
from z9_local_ai import get_v51_ai_options
from z9_ping_matrix import _tcp_or_ping_check
from z9_remote_console import parse_max_runtime_sec, run_remote_script
from z9_wake_on_lan import send_wol_magic_packet

MAX_SUBFLOW_DEPTH = 5

# Sounds of flows that ran by themselves, for open pages (GET /api/v49/audio/events)
_FLOW_SOUNDS: list[dict[str, Any]] = []


def recent_flow_sounds() -> list[dict[str, Any]]:
    return list(_FLOW_SOUNDS)


@dataclass
class Block:
    """One block of a running flow. Its function reads the first part and fills in the second."""
    saved: dict[str, Any]
    topology: dict[str, Any]
    data_dir: Path
    flow: dict[str, Any]
    flow_id: str
    nid: str
    node: dict[str, Any]
    ntype: str
    cfg: dict[str, Any]
    ctx: dict[str, Any]  # shared by all blocks of the run
    fill: Callable[..., str]  # puts the values of ctx in place of {{names}}
    dry_run: bool
    call_stack: tuple[str, ...]
    run_flow: Callable[..., dict[str, Any]]

    branch: str = "ok"
    detail: str = ""
    detail_key: str = ""
    detail_params: dict[str, Any] = field(default_factory=dict)
    output: str | None = None  # what the next block reads as {{prev.output}}; without it, the detail
    extra: dict[str, Any] = field(default_factory=dict)
    paused: bool = False

    def say(self, key: str, text: str, **params: Any) -> None:
        self.detail_key = key
        self.detail = text
        self.detail_params = {k: str(v) for k, v in params.items()}


def _in_url(v: str) -> str:
    return urllib.parse.quote(v, safe=":")


def _in_json(v: str) -> str:
    return json.dumps(v, ensure_ascii=False)[1:-1]


def _http_url(url: str) -> str:
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("The address must start with http:// or https://")
    return url


def _trigger(b: Block) -> None:
    """Says what started the flow. A Windows event trigger looks for its events."""
    tgt = str(b.cfg.get("target") or "").strip()
    if tgt and not b.ctx.get("node.ip"):
        b.ctx["node.ip"] = tgt
    if tgt and not b.ctx.get("node.label"):
        b.ctx["node.label"] = tgt
    if b.ntype == "trigger_latency":
        b.detail = f"High latency trigger armed ({tgt or 'target'} > {b.cfg.get('ms') or 150}ms)"
    elif b.ntype == "trigger_ssl_expiry":
        b.detail = f"SSL / Cipher expiry trigger armed (< {b.cfg.get('daysLeft') or 14} days left)"
    elif b.ntype == "trigger_rmm_endpoint":
        svc = str(b.cfg.get("serviceName") or "").strip()
        b.detail = f"RMM Endpoint alert trigger armed ({b.cfg.get('condition') or 'service_down'}{': ' + svc if svc else ''} on {b.cfg.get('agentId') or 'any agent'})"
    elif b.ntype == "trigger_win_event":
        eid = str(b.cfg.get("eventId") or "").strip()
        logn = str(b.cfg.get("logName") or "System").strip()
        lvl = str(b.cfg.get("level") or "").strip()
        aid = str(b.cfg.get("agentId") or "").strip()
        contains = str(b.cfg.get("contains") or "").strip()
        if b.dry_run:
            b.detail = f"Windows Event Viewer trigger armed ({logn} EventID={eid or '*'}{', ' + lvl if lvl else ''})"
        else:
            try:
                from z9_rmm_agent import query_agent_events
                ev_res = query_agent_events(b.data_dir, agent_id=aid, log_name=logn, level=lvl, event_id=eid, q=contains, limit=5)
                hits = ev_res.get("events") or []
                if hits:
                    h0 = hits[0]
                    b.ctx["node.label"] = h0.get("hostname") or aid
                    b.output = f"[{h0.get('log')}] Event {h0.get('event_id')} ({h0.get('source')}): {h0.get('message')}"
                    b.detail = f"Matched {len(hits)} event(s): {h0.get('hostname')} EventID {h0.get('event_id')} ({h0.get('source')})"
                else:
                    b.branch = "fail"
                    b.detail = f"No matching Windows events ({logn} EventID={eid or '*'})"
            except Exception as exc:
                b.branch = "fail"
                b.detail = f"Event query error: {exc}"
    elif b.ntype == "trigger_snmp_trap" and not b.ctx.get("trap.oid"):
        b.detail = (f"SNMP trap trigger armed (OID {b.cfg.get('oidPrefix') or 'any'}, from {b.cfg.get('source') or 'any device'}, "
                  f"severity ≥ {b.cfg.get('minSeverity') or 'info'}); it starts when the trap receiver gets a matching trap")
    elif b.ctx.get("trigger.reason"):
        b.detail = f"Fired: {b.ctx['trigger.reason']}"
    else:
        b.detail = f"Started manually ({tgt or b.cfg.get('cron') or b.cfg.get('centsKwh') or b.cfg.get('thresholdPct') or 'event'})"


def _pull_documentation(b: Block) -> None:
    """No pull from IT Glue or a CMDB exists yet: the block says so."""
    # These blocks never called IT Glue / NetBox / JSM: they used to report "Pulled N items" while copying the
    # first device of the map. Until a real pull exists, say so instead of passing made-up data on.
    what = "IT Glue" if b.ntype == "pull_itglue" else "CMDB / JSM"
    b.branch = "fail"
    b.detail = (f"{what} pull is not available yet: nothing was read. Use the {what} Sync block to push the inventory, "
              "or an HTTP Webhook block to call its API.")


def _pull_rmm(b: Block) -> None:
    """RMM endpoints that are offline and their stopped services."""
    # Z9 Control Center's own RMM agents: offline endpoints and stopped services (Syncro / Datto are not read here).
    try:
        from z9_rmm_agent import list_rmm_agents
        agents = list_rmm_agents(b.data_dir).get("agents") or []
        problems = []
        for ag in agents:
            if not ag.get("online"):
                problems.append(f"{ag.get('hostname')}: offline")
            for sv in ((ag.get("telemetry") or {}).get("services") or []):
                if isinstance(sv, dict) and str(sv.get("status") or "").lower() in ("stopped", "failed"):
                    problems.append(f"{ag.get('hostname')}: {sv.get('name')} {sv.get('status')}")
        b.output = "\n".join(problems[:20])
        if problems:
            b.ctx["item.name"] = problems[0].split(":")[0]
        b.branch = "ok" if problems else "fail"
        b.extra["answer"] = True
        b.detail = f"{len(problems)} RMM alert(s) across {len(agents)} agent(s)" + (f": {problems[0]}" if problems else "")
    except Exception as exc:
        b.branch = "fail"
        b.detail = f"RMM read error: {exc}"


def _pull_tickets(b: Block) -> None:
    """Open tickets of Z9 and of the helpdesk."""
    try:
        from z9_helpdesk import list_psa_tickets
        from z9_tickets import list_tickets
        open_tks = [x for x in list_tickets(b.data_dir)["tickets"] if x.get("status") not in ("resolved", "closed")]
        titles = {str(x.get("title") or "") for x in open_tks}  # one ticket can be in Z9 and in the helpdesk
        open_tks += [x for x in list_psa_tickets(b.data_dir) if x.get("status") == "open" and str(x.get("subject") or "") not in titles]
        b.output = "\n".join(f"{x.get('id')}: {x.get('title') or x.get('subject') or ''}" for x in open_tks[:50])
        b.detail = f"{len(open_tks)} open ticket(s)" + (f": {b.output.splitlines()[0]}" if open_tks else "")
    except Exception as exc:
        b.branch = "fail"
        b.detail = f"Ticket pull error: {exc}"


def _map_fields(b: Block) -> None:
    """Fills the subject and the text that later blocks use."""
    b.ctx["item.subject"] = b.fill(b.cfg.get("mapSubject") or "Integration Alert: {{item.name}}")
    b.ctx["item.body"] = b.fill(b.cfg.get("mapBody") or "Host {{item.name}} ({{item.ip}}) — {{prev.output}}")
    b.detail = f"Mapped fields → subject='{b.ctx['item.subject'][:60]}'"


def _circuit_breaker(b: Block) -> None:
    """Stops when the block ran too often."""
    mx = max(1, int(b.cfg.get("maxPerHour") or 3))
    cd = max(10, int(b.cfg.get("cooldownSec") or 300))
    if b.dry_run:
        b.detail = f"Circuit-breaker OK (limit {mx}/hr, cooldown {cd}s) [dry-run]"
    else:
        try:
            from z9_flow_scheduler import check_circuit_breaker, record_circuit_run
            guard = f"{b.flow_id}:{b.nid}"  # its own count: the scheduler counts the runs of the flow
            ok_cb, msg_cb = check_circuit_breaker(guard, max_per_hour=mx, cooldown_sec=cd)
            b.branch = "ok" if ok_cb else "fail"
            b.detail = msg_cb
            if ok_cb:
                record_circuit_run(guard)
        except Exception as exc:
            b.branch = "fail"
            b.detail = str(exc)


def _approval(b: Block) -> None:
    """Waits for an administrator."""
    pr = b.fill(b.cfg.get("prompt") or "Approve automated recovery action?")
    if b.dry_run:
        b.detail = f"Approval Gate simulated OK: '{pr}'"
    else:
        try:
            from z9_flow_approvals import create_approval_request
            apr = create_approval_request(b.data_dir, b.flow_id, str(b.flow.get("name") or b.flow_id), b.nid, pr, ctx=b.ctx, saved=b.saved)
            b.branch = "paused"  # nothing after it runs before an admin decides
            b.paused = True
            b.detail = f"Paused: waiting for an admin to approve ({apr.get('id')}): {pr}"
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"Approval error: {exc}"


def _quarantine(b: Block) -> None:
    """Puts a device on the quarantine list and, when the block says so, blocks it on UniFi or RouterOS."""
    tgt = b.fill(b.cfg.get("target") or b.ctx.get("node.ip") or "")
    rsn = b.fill(b.cfg.get("reason") or "Automated Flow quarantine")
    enforce = _yes(b.cfg.get("enforce"))  # a flow from before Z9 could block has no such setting, and still only lists
    if b.dry_run:
        b.detail = f"Dry-run {'block' if enforce else 'quarantine'} host '{tgt or 'target'}' ({rsn})"
        return
    try:
        from z9_quarantine_list import quarantine_host
        res = quarantine_host(b.saved, b.data_dir, tgt, reason=rsn, enforce=enforce, topology=b.topology, actor="flow")
    except Exception as exc:
        b.branch, b.detail = "fail", f"Quarantine error: {exc}"
        return
    if res["blocked"]:
        b.detail = f"{tgt} is blocked on {', '.join(e['host'] for e in res['record']['enforcement'])} ({rsn})"
        return
    b.branch = "fail"  # so that a flow never goes on as if the device were cut off
    why = "; ".join(f"{e['host']}: {e['error']}" for e in res["errors"]) or ("no UniFi console or MikroTik router in the settings can block it" if enforce else "blocking is off in this block")
    b.detail = f"{tgt} added to the quarantine list ({rsn}), but not blocked: {why}"


def _jsm_assets_sync(b: Block) -> None:
    """Compares the devices with Atlassian JSM Assets."""
    if b.dry_run:
        b.detail = "Dry-run comparison with Atlassian JSM Assets"
    else:
        try:
            from z9_jsm_assets import compare_jsm_assets
            b.detail = compare_jsm_assets(b.saved, b.topology)["summary"]
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"JSM Assets error: {exc}"


def _ai_analyze(b: Block) -> None:
    """Lets the local AI sort or summarise a text."""
    mode = str(b.cfg.get("mode") or "triage")
    instr = b.fill(b.cfg.get("instruction") or "Classify severity and summarize")
    inp = b.fill(b.cfg.get("input") or b.ctx.get("prev.output") or b.ctx.get("item.body") or "")
    if not get_v51_ai_options(b.saved)["enableFlowTriage"]:
        b.branch = "fail"
        b.detail = "The AI step is turned off in Settings (Local AI & Copilot)"
    elif b.dry_run:
        b.ctx["ai.summary"] = f"[Dry-Run AI {mode}] {inp[:120]}"
        b.ctx["ai.severity"] = "warn"
        b.detail = f"Dry-run Local AI ({mode}): {instr[:80]}"
    else:
        try:
            from z9_ai_reports import ai_triage_for_flow
            r = ai_triage_for_flow(b.saved, inp, mode=mode, instruction=instr)
            b.branch = str(r.get("branch") or "ok")
            b.ctx["ai.summary"] = str(r.get("summary") or "")
            b.ctx["ai.severity"] = str(r.get("severity") or "warn")
            if r.get("ok"):
                b.extra["answer"] = True  # "ignore" takes the red connection, but the step did its work
                b.detail = f"AI ({r.get('source')}, {b.ctx['ai.severity']}): {b.ctx['ai.summary'][:160]}"
            else:
                b.detail = f"Nothing was analysed. {r.get('reason') or ''}".strip()
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"AI error: {exc}"


def _plugin_block(b: Block) -> None:
    """Runs a plugin."""
    pid = str(b.cfg.get("pluginId") or "").strip()
    bid = str(b.cfg.get("blockId") or "").strip()
    inp = b.fill(b.cfg.get("input") or b.ctx.get("prev.output") or "")
    if not pid:
        b.branch = "fail"
        b.detail = "Plugin ID is required"
    elif b.dry_run:
        b.ctx["plugin.output"] = f"[Dry-Run Plugin {pid}/{bid or 'default'}]"
        b.detail = f"Dry-run Plugin Block: {pid} ({bid or 'poll'})"
    else:
        try:
            from z9_plugins import run_plugin_action
            r = run_plugin_action(b.data_dir, pid, action="flow_block" if bid else "poll", params={"blockId": bid, "input": inp}, topology=b.topology)
            b.branch = "ok" if r.get("ok") else "fail"
            out_txt = json.dumps(r.get("result"), ensure_ascii=False) if r.get("ok") else str(r.get("error") or "Plugin failed")
            b.ctx["plugin.output"] = out_txt[:400]
            b.detail = f"Plugin {pid}: {out_txt[:180]}"
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"Plugin error: {exc}"


def _subflow(b: Block) -> None:
    """Runs another flow."""
    sub_id = str(b.cfg.get("flowId") or "").strip()
    if not sub_id:
        b.branch = "fail"
        b.detail = "Sub-flow ID is required"
    elif sub_id in b.call_stack:
        b.branch = "fail"
        b.detail = f"Sub-flow cycle blocked ('{sub_id}' is already in call chain)"
    elif len(b.call_stack) > MAX_SUBFLOW_DEPTH:
        b.branch = "fail"
        b.detail = f"Max sub-flow depth ({MAX_SUBFLOW_DEPTH}) reached"
    elif b.dry_run:
        b.detail = f"Dry-run Sub-Flow '{sub_id}' (depth {len(b.call_stack)}/{MAX_SUBFLOW_DEPTH})"
    else:
        try:
            sr = b.run_flow(
                b.saved,
                b.topology,
                b.data_dir,
                sub_id,
                dry_run=b.dry_run,
                initial_ctx=b.ctx,
                _call_stack=b.call_stack,
            )
            sub_trace = sr.get("trace") or []
            if sr.get("paused"):
                b.branch = "fail"
                b.detail = f"Sub-Flow '{sub_id}' waits for an approval. Approving finishes the sub-flow, not this flow."
            elif sr.get("failed"):
                b.branch = "fail"
                b.detail = f"Sub-Flow '{sub_id}' failed: {sr['failed']}"
            else:
                b.detail = f"Sub-Flow '{sub_id}' completed ({len(sub_trace)} steps, depth {len(b.call_stack)}/{MAX_SUBFLOW_DEPTH})"
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"Sub-Flow error: {exc}"


def _yes(value: Any) -> bool:
    """A yes/no value of a block. It may come as text, from JSON or an older flow: "false" means no."""
    return str(value).strip().lower() not in ("", "0", "false", "no", "off", "none", "null")


def _if(b: Block) -> None:
    """One condition."""
    fld = str(b.cfg.get("field") or "prev.output")
    op = str(b.cfg.get("op") or "contains")
    val = b.cfg.get("value", "")
    neg = _yes(b.cfg.get("negate", False))
    ok_c, desc_c = eval_flow_condition(b.ctx, fld, op, val)
    if neg:
        ok_c = not ok_c
    b.branch = "ok" if ok_c else "fail"
    b.detail = f"IF {'NOT ' if neg else ''}{desc_c} → {'IF (ok)' if ok_c else 'ELSE (fail)'}"


def _and_or(b: Block) -> None:
    """Several conditions."""
    mode = str(b.cfg.get("mode") or "AND").strip().upper()
    if mode not in ("AND", "OR"):
        mode = "AND"
    neg = _yes(b.cfg.get("negate", False))
    rules = b.cfg.get("rules") if isinstance(b.cfg.get("rules"), list) else []
    if not rules:
        b.branch = "ok" if not neg else "fail"
        b.detail = f"{mode} gate (no rules configured)"
    else:
        evals = [eval_flow_condition(b.ctx, r.get("field", "prev.output"), r.get("op", "=="), r.get("value", "")) for r in rules[:6] if isinstance(r, dict)]
        res_b = all(x[0] for x in evals) if mode == "AND" else any(x[0] for x in evals)
        if neg:
            res_b = not res_b
        b.branch = "ok" if res_b else "fail"
        summary = f" {mode} ".join(x[1] for x in evals)
        b.detail = f"{'NOT ' if neg else ''}({summary}) → {'TRUE (ok)' if res_b else 'FALSE (fail)'}"


def _maint(b: Block) -> None:
    """Is a maintenance window running for the device?"""
    # Running windows from the one maintenance store that cover the target (name, room, IP, ID, CIDR or all).
    import z9_maintenance as _mw
    tgt = b.fill(b.cfg.get("target")).strip()
    n_ip, n_label = str(b.ctx.get("node.ip") or ""), str(b.ctx.get("node.label") or "")
    hit = _mw.active_window_for_device(Path(b.data_dir), ip=tgt or n_ip, node_id=tgt, label=tgt or n_label, room=tgt)
    shown = tgt or n_ip or n_label
    b.branch = "fail" if hit else "ok"
    b.detail = (f"Skipped: maintenance window '{hit.get('name') or hit.get('scope_id') or 'all'}' is running" if hit
              else f"No maintenance window running{' for ' + shown if shown else ''}")


def _time_window(b: Block) -> None:
    """Is it between two times of day?"""
    now_hm = time.strftime("%H:%M")
    s_hm = str(b.cfg.get("startHHMM") or "07:00")[:5]
    e_hm = str(b.cfg.get("endHHMM") or "22:00")[:5]
    inside = (s_hm <= now_hm <= e_hm) if s_hm <= e_hm else (now_hm >= s_hm or now_hm <= e_hm)
    b.branch = "ok" if inside else "fail"
    b.detail = f"Current {now_hm} is {'inside' if inside else 'outside'} window {s_hm}–{e_hm}"


def _delay(b: Block) -> None:
    """Waits."""
    sec = max(1, int(b.cfg.get("delaySec") or 5))
    if not b.dry_run:
        time.sleep(sec)
    b.detail = f"Waited {sec}s" + (" (simulated)" if b.dry_run else "")


def _ping(b: Block) -> None:
    """Does a device answer?"""
    host = b.fill(b.cfg.get("host") or b.cfg.get("target") or b.ctx.get("node.ip")).strip()
    port = int(b.cfg.get("port") or 0)
    wait = int(b.cfg.get("delaySec") or 0)
    shown = f"{host}:{port}" if port else host
    if b.dry_run:
        b.detail = f"Dry-run check of {shown}" + (f" after {wait}s" if wait else "")
    elif not re.fullmatch(r"[A-Za-z0-9:][A-Za-z0-9._:%-]*", host):
        b.branch = "fail"
        b.detail = "Ping check has no valid host"
    else:
        time.sleep(wait)
        if port:
            up = _tcp_or_ping_check(host, port)
        else:
            from z9_ping_matrix import probe
            up = probe(host) is not None
        b.branch = "ok" if up else "fail"
        b.detail = f"{shown} {'answers' if up else 'does not answer'}"


def _http_check(b: Block) -> None:
    """Does a web address answer with the expected status?"""
    url = b.fill(b.cfg.get("url"), _in_url).strip()
    exp = int(b.cfg.get("expectStatus") or 200)
    if b.dry_run:
        b.detail = f"Dry-run HTTP check {url_without_secrets(url) or '(no URL)'} (expect {exp})"
    else:
        try:
            try:
                with urllib.request.urlopen(urllib.request.Request(_http_url(url), method="GET"), timeout=6) as resp:
                    status, b.output = resp.status, resp.read(65536).decode("utf-8", errors="replace")[:8000]
            except urllib.error.HTTPError as exc:  # 404 and the like can be what is expected
                status = exc.code
            b.branch = "ok" if status == exp else "fail"
            b.detail = f"HTTP {status} (expected {exp})"
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"HTTP check failed: {exc}"


def _http_webhook(b: Block) -> None:
    """Calls a web address."""
    url = b.fill(b.cfg.get("url"), _in_url).strip()
    shown = url_without_secrets(url)  # the address of a webhook often holds its key
    method = str(b.cfg.get("method") or "POST").upper()
    body_txt = b.fill(b.cfg.get("body") or "{}", _in_json)
    if b.dry_run:
        b.detail = f"Dry-run HTTP {method} → {shown or '(no URL)'}"
    else:
        try:
            data = body_txt.encode("utf-8") if method in ("POST", "PUT", "PATCH") else None
            req = urllib.request.Request(_http_url(url), data=data, method=method, headers={"Content-Type": "application/json"} if data is not None else {})
            with urllib.request.urlopen(req, timeout=8) as resp:
                b.output = resp.read(65536).decode("utf-8", errors="replace")[:8000]
                b.detail = f"HTTP {method} {shown} → {resp.status}"
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"Webhook error: {exc}"


def _ticket(b: Block) -> None:
    """Opens a ticket in Z9 and in the helpdesk."""
    subj = b.fill(b.cfg.get("subject") or b.node.get("label") or "Z9 Control Center Flow Incident")
    desc = b.fill(b.cfg.get("description") or b.ctx.get("prev.output") or "")
    prio = str(b.cfg.get("priority") or "high")
    node_ip = b.fill(b.cfg.get("target") or b.ctx.get("node.ip") or "")
    if b.dry_run:
        b.detail = f"Dry-run create helpdesk ticket: '{subj}' ({prio})"
    else:
        notes, problems = [], []
        try:
            from z9_tickets import create_ticket as _create_lite_ticket
            lr = _create_lite_ticket(b.data_dir, {
                "subject": subj,
                "description": desc,
                "priority": prio,
                "node_ip": node_ip,
                "source": "flow",
                "checklist": b.fill(b.cfg.get("checklist") or ""),
            })
            if lr.get("checklist_missing"):
                problems.append(f"no checklist template '{lr['checklist_missing']}'")
            if lr.get("ok") and lr.get("ticket"):
                notes.append(f"Internal #{lr['ticket'].get('id')}")
            else:
                problems.append(str(lr.get("error") or "not created"))
        except Exception as exc:
            problems.append(str(exc))
        try:
            from z9_helpdesk import create_psa_ticket as create_ticket
            r = create_ticket(b.saved, b.data_dir, subj, desc, node_ip=node_ip, priority=prio, source="flow")
            tk = r.get("ticket") or {}
            notes.append(f"PSA {tk.get('id')} ({tk.get('note') or 'created'})")
        except Exception as exc:
            problems.append(str(exc))
        b.branch = "ok" if notes else "fail"
        b.detail = ("Ticket created: " + " · ".join(notes) if notes else "No ticket was created") + (f" ({'; '.join(problems)})" if problems else "")


def _email(b: Block) -> None:
    """Sends an e-mail through the mail account of the server."""
    to_addr = b.fill(b.cfg.get("to") or "").strip()
    subj = b.fill(b.cfg.get("subject") or b.node.get("label") or "Z9 Control Center Flow Alert")
    body = b.fill(b.cfg.get("body") or b.cfg.get("message") or b.ctx.get("prev.output") or "")
    from z9_mail_account import to_reports
    rep_cfg = to_reports(b.saved) if isinstance(b.saved, dict) else {}
    provider = str(rep_cfg.get("provider") or "smtp").strip().lower()
    if not to_addr:
        to_addr = str(rep_cfg.get("to") or "").strip()
    if b.dry_run:
        prov_label = provider or "unconfigured"
        b.detail = f"Dry-run email via {prov_label} to '{to_addr or '(default recipient)'}': '{subj}'"
    else:
        # Never send direct MX mail from Z9 Control Center: require configured Google Workspace, M365, or external SMTP relay
        from z9_mail_sender import mail_ready
        has_relay = mail_ready(rep_cfg)
        if not has_relay:
            b.branch = "fail"
            b.detail = "Email relay not configured: configure Google Workspace (Gmail), Microsoft 365, or External SMTP in Settings → Email (direct sending is disabled)."
        else:
            try:
                from z9_mail_sender import send_report_email
                mail_cfg = dict(rep_cfg)
                if to_addr:
                    mail_cfg["to"] = to_addr
                res = send_report_email(mail_cfg, subj, body or subj, [])
                if res.get("ok"):
                    b.detail = f"Email sent via {res.get('provider')} to {', '.join(res.get('recipients') or [])}"
                else:
                    b.branch = "fail"
                    b.detail = f"Email failed: {res.get('error') or 'unknown error'}"
            except Exception as exc:
                b.branch = "fail"
                b.detail = f"Email error: {exc}"


def _postmortem(b: Block) -> None:
    """Writes a post-mortem."""
    title = b.fill(b.cfg.get("title") or "Automated Incident Post-Mortem")
    if b.dry_run:
        b.detail = f"Dry-run generate Post-Mortem: '{title}'"
    else:
        try:
            from z9_postmortems import generate_postmortem
            r = generate_postmortem(b.saved, b.topology, b.data_dir, {"title": title, "nodeId": b.fill(b.cfg.get("target")), "durationMin": int(b.cfg.get("durationMin") or 15)})
            b.detail = f"Generated Post-Mortem {(r.get('postmortem') or {}).get('id')}"
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"Post-Mortem error: {exc}"


def _itglue_sync(b: Block) -> None:
    """Sends the devices to IT Glue."""
    if b.dry_run:
        b.detail = "Dry-run IT Glue MSP Documentation Sync"
    else:
        try:
            from z9_itglue import sync_itglue
            r = sync_itglue(b.saved, b.topology, b.data_dir, dry_run=False)
            b.branch = "ok" if r.get("ok") else "fail"
            b.detail = f"IT Glue synced {r.get('syncedCount')}/{r.get('deviceCount')} devices"
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"IT Glue sync error: {exc}"


def _cmdb_sync(b: Block) -> None:
    """Compares the devices with NetBox or Snipe-IT."""
    if b.dry_run:
        b.detail = "Dry-run NetBox / Snipe-IT comparison"
    else:
        try:
            from z9_cmdb import compare_cmdb
            r = compare_cmdb(b.saved, b.topology)
            b.branch = "ok" if r.get("ok") else "fail"
            b.detail = str(r.get("summary") or "")
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"CMDB error: {exc}"


def _notify_audio(b: Block) -> None:
    """Plays a sound on open pages."""
    kind = str(b.cfg.get("kind") or "alert")
    msg = b.fill(b.cfg.get("message") or b.node.get("label") or "Z9 Control Center Alert")
    b.extra["audioEvent"] = {"kind": kind, "message": msg}
    if b.ctx.get("trigger.reason") and not b.dry_run:  # nobody clicked Run, so open pages must ask for it
        _FLOW_SOUNDS.insert(0, {"ts": now_iso(), "nodeId": b.nid, "label": msg, "kind": "flow", "detail": kind})
        del _FLOW_SOUNDS[20:]
    b.detail = f"Audio {kind}: {msg}" + (" [dry-run]" if b.dry_run else "")


def _remote_script(b: Block) -> None:
    """Runs a script on another computer."""
    mode = "bash_ssh" if b.ntype == "act_bash_ssh" else str(b.cfg.get("psMode") or "powershell_ssh")
    host = b.fill(b.cfg.get("host")).strip()
    max_rt = parse_max_runtime_sec(b.cfg)
    if b.dry_run:
        b.detail = f"Dry-run {mode} on {host or '?'} ({len(str(b.cfg.get('script') or ''))} chars, max {max_rt}s)"
    else:
        try:
            res = run_remote_script(
                b.data_dir,
                host=host,
                script=str(b.cfg.get("script") or ""),
                mode=mode,
                user=str(b.cfg.get("user") or "root"),
                port=int(b.cfg.get("port") or 22),
                key_id=str(b.cfg.get("keyId") or ""),
                timeout=max_rt,
            )
            b.branch = "ok" if res.get("ok") else "fail"
            if res.get("exitCode") is not None:
                b.ctx["prev.exit_code"] = str(res["exitCode"])
            b.output = str(res.get("stdout") or res.get("stderr") or "").strip()[-8000:]
            b.ctx["prev.stderr"] = str(res.get("stderr") or "").strip()[-2000:]
            out_snip = (res.get("stdout") or res.get("stderr") or "").strip().splitlines()
            b.detail = f"Exit {res.get('exitCode')} ({res.get('durationMs')}ms): {(out_snip[0] if out_snip else 'done')[:120]}"
        except KeyedError as exc:
            b.branch = "fail"
            b.detail = f"Timed out after {max_rt}s: {exc}" if exc.key == "errScriptTimeout" else f"Script error: {exc}"
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"Script error: {exc}"


def _ansible(b: Block) -> None:
    """Runs a playbook."""
    pb = str(b.cfg.get("playbook") or "").strip()
    max_rt = parse_max_runtime_sec(b.cfg)
    if b.dry_run:
        b.detail = f"Dry-run Ansible playbook '{pb or '?'}' (max {max_rt}s)"
    elif not pb:
        b.branch = "fail"
        b.detail = "Ansible block has no playbook"
    else:
        try:
            from z9_ansible import run_playbook_async, wait_for_job
            r = run_playbook_async(b.data_dir, b.topology, pb, limit_target=b.fill(b.cfg.get("limit")), timeout=max_rt)
            if r.get("ok"):
                job = wait_for_job(str(r["job"]["id"]))
                out = str(job.get("output") or "").strip()
                b.ctx["prev.output"] = out[-2000:]
                b.branch = "ok" if job["status"] == "success" else "fail"
                b.detail = f"Playbook {pb}: exit {job.get('exitCode')}" + (f": {out.splitlines()[-1][:160]}" if b.branch == "fail" and out else "")
            else:
                b.branch, b.detail = "fail", str(r.get("error") or "Failed")
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"Ansible error: {exc}"


def _rmm_wait(b: Block) -> None:
    """Waits until a service of an RMM endpoint runs."""
    from z9_flow_endpoint_blocks import wait_for_service
    try:
        b.branch, b.detail = wait_for_service(b.data_dir, b.cfg, b.ctx, b.dry_run)
    except Exception as exc:
        b.branch = "fail"
        b.detail = f"RMM check error: {exc}"


def _endpoint(b: Block) -> None:
    """The blocks that work on an RMM endpoint (z9_flow_endpoint_blocks)."""
    import z9_flow_endpoint_blocks as _ep_blocks
    try:
        b.branch, b.detail = _ep_blocks.run(b.data_dir, b.ntype, b.cfg, b.ctx, b.dry_run)
    except Exception as exc:
        b.branch = "fail"
        b.detail = f"Endpoint block error: {exc}"


def _rmm_script(b: Block) -> None:
    """Sends a signed script to an RMM endpoint."""
    aid = str(b.cfg.get("agentId") or "").strip()
    shell = str(b.cfg.get("shell") or "bash").strip()
    script = str(b.cfg.get("script") or "").strip()
    if b.dry_run:
        b.detail = f"Dry-run signed RMM {shell} script on {aid or 'agent'} ({len(script)} chars)"
    else:
        try:
            from z9_rmm_agent import dispatch_signed_command
            r = dispatch_signed_command(b.data_dir, aid, script, shell=shell, script_name="Flow Remediation", actor="flow")
            b.branch = "ok" if r.get("ok") else "fail"
            b.detail = f"Queued signed command {r.get('command', {}).get('cmd_id')}" if r.get("ok") else str(r.get("error") or "Failed")
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"RMM script error: {exc}"


def _semaphore(b: Block) -> None:
    """Starts a template of Semaphore or AWX."""
    tid = str(b.cfg.get("templateId") or "").strip()
    if b.dry_run:
        b.detail = f"Dry-run Semaphore/AWX Template #{tid or '?'}"
    else:
        try:
            from z9_ansible_bridge import trigger_bridge_template
            r = trigger_bridge_template(b.saved, tid)
            b.detail = f"Triggered {r.get('provider')} template #{tid}"
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"Semaphore error: {exc}"


def _wol(b: Block) -> None:
    """Wakes a computer."""
    mac = b.fill(b.cfg.get("mac")).strip()
    if b.dry_run:
        b.detail = f"Dry-run WoL Magic Packet → {mac or 'AA:BB:CC:DD:EE:FF'}"
    else:
        try:
            send_wol_magic_packet(mac)
            b.detail = f"Sent WoL Magic Packet to {mac}"
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"WoL error: {exc}"


def _plug(b: Block) -> None:
    """Switches a smart plug off and on."""
    # These three used to report success in a live run without doing anything.
    tgt = b.fill(b.cfg.get("target") or b.cfg.get("plug") or "").strip()
    off = int(b.cfg.get("offSec") or 10)
    kind = str(b.cfg.get("kind") or "shelly")
    ha_max_off = parse_max_runtime_sec(b.cfg, default=30, min_sec=3, max_sec=600)
    if kind == "ha" and off > ha_max_off:
        b.branch = "fail"
        b.detail = f"A plug in Home Assistant can be off for {ha_max_off} seconds at most: Z9 has to switch it on again itself. Raise Max runtime (up to 600), or use a Shelly plug, which does that alone."
    elif b.dry_run:
        b.detail = f"Dry-run power-cycle smart plug '{tgt or 'plug'}' ({off}s off)"
    else:
        try:
            from z9_smart_plugs import power_cycle_plug
            r = power_cycle_plug(b.saved, {"kind": kind, "target": tgt, "delaySec": off}, max_off=ha_max_off if kind == "ha" else 600)
            b.branch = "ok" if r.get("ok") else "fail"
            b.detail = f"Power-cycled {tgt} ({off}s)" if r.get("ok") else f"Smart plug failed: {r.get('error') or 'unknown error'}"
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"Smart plug error: {exc}"


def _docker(b: Block) -> None:
    """Starts, stops or restarts a container."""
    cont = b.fill(b.cfg.get("container") or "").strip()
    act = str(b.cfg.get("action") or "restart").strip().lower()
    if b.dry_run:
        b.detail = f"Dry-run Docker {act} '{cont or 'container'}'"
    elif not cont:
        b.branch = "fail"
        b.detail = "Docker block has no container name or ID"
    else:
        try:
            from z9_docker_actions import run_docker_quick_action
            r = run_docker_quick_action(cont, act, host=b.fill(b.cfg.get("host") or ""), port=int(b.cfg.get("port") or 2375))
            b.branch = "ok" if r.get("ok") else "fail"
            b.detail = f"Docker {act} {cont}: {'done' if r.get('ok') else r.get('error') or 'failed'}"
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"Docker error: {exc}"


def _proxmox(b: Block) -> None:
    """Starts, stops or restarts a virtual machine."""
    vmid = b.fill(b.cfg.get("vmid") or "").strip()
    act = str(b.cfg.get("action") or "reboot").strip().lower()
    if b.dry_run:
        b.detail = f"Dry-run Proxmox {act} VM/CT {vmid or '?'}"
    elif not vmid or not str(b.cfg.get("node") or "").strip():
        b.branch = "fail"
        b.detail = "Proxmox block needs the node name and VM/CT ID"
    else:
        try:
            from z9_proxmox import run_proxmox_quick_action
            r = run_proxmox_quick_action(b.saved, str(b.cfg.get("node")), str(b.cfg.get("vmtype") or "qemu"), vmid, act)
            b.branch = "ok" if r.get("ok") else "fail"
            b.detail = f"Proxmox {act} {vmid}: {'done' if r.get('ok') else r.get('error') or 'failed'}"
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"Proxmox error: {exc}"


def _notify_alert(b: Block) -> None:
    """Sends an alert through the alert routing."""
    msg = b.fill(b.cfg.get("message") or b.node.get("label") or "Z9 Control Center flow alert")
    title = b.fill(b.cfg.get("title") or str(b.flow.get("name") or "Z9 Control Center Flow"))
    if b.dry_run:
        b.detail = f"Dry-run routed alert: '{msg[:80]}'"
    else:
        try:
            from z9_alert_routing import send_routed_alert
            r = send_routed_alert(b.saved, title, msg, severity=str(b.cfg.get("severity") or "warning"))
            b.branch = "ok" if r.get("ok") else "fail"
            b.detail = f"Alert sent: {msg[:80]}" if r.get("ok") else f"Alert not sent: {r.get('error') or r.get('reason') or 'alert routing not configured'}"
        except Exception as exc:
            b.branch = "fail"
            b.detail = f"Alert error: {exc}"


# The function of each block type
BLOCKS: dict[str, Callable[[Block], None]] = {
    "pull_itglue": _pull_documentation,
    "pull_cmdb": _pull_documentation,
    "pull_rmm": _pull_rmm,
    "pull_tickets": _pull_tickets,
    "logic_map_fields": _map_fields,
    "logic_circuit_breaker": _circuit_breaker,
    "logic_approval": _approval,
    "act_quarantine": _quarantine,
    "act_jsm_assets_sync": _jsm_assets_sync,
    "act_ai_analyze": _ai_analyze,
    "act_plugin_block": _plugin_block,
    "act_subflow": _subflow,
    "logic_if": _if,
    "logic_and_or": _and_or,
    "logic_maint": _maint,
    "logic_time_window": _time_window,
    "logic_delay": _delay,
    "logic_ping": _ping,
    "logic_http_check": _http_check,
    "act_http_webhook": _http_webhook,
    "act_ticket": _ticket,
    "rmm_open_ticket": _ticket,
    "act_email": _email,
    "act_postmortem": _postmortem,
    "act_itglue_sync": _itglue_sync,
    "act_cmdb_sync": _cmdb_sync,
    "cmdb_lookup": _cmdb_lookup,
    "cmdb_create": _cmdb_create,
    "cmdb_update": _cmdb_update,
    "notify_audio": _notify_audio,
    "act_bash_ssh": _remote_script,
    "act_powershell": _remote_script,
    "act_ansible": _ansible,
    "logic_rmm_wait": _rmm_wait,
    "act_rmm_script": _rmm_script,
    "act_semaphore": _semaphore,
    "act_wol": _wol,
    "act_plug": _plug,
    "act_docker": _docker,
    "act_proxmox": _proxmox,
    "notify_alert": _notify_alert,
}


def run_block(b: Block) -> None:
    fn = BLOCKS.get(b.ntype)
    if fn is None and b.ntype.startswith("trigger_"):
        fn = _trigger
    elif fn is None and b.ntype.startswith("rmm_"):
        fn = _endpoint
    if fn is None:
        b.branch = "fail"
        b.detail = f"Unknown block type '{b.ntype}': nothing was done"
    else:
        fn(b)
