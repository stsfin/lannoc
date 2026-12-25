"""Runs a flow block by block."""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from lannoc_automation_locks import block_lock
from lannoc_common import KeyedError, now_iso, number_between, NumberError, url_without_secrets
from lannoc_flows import _record_flow_history, list_flows
from lannoc_local_ai import get_v51_ai_options
from lannoc_ping_matrix import _tcp_or_ping_check
from lannoc_remote_console import parse_max_runtime_sec, run_remote_script
from lannoc_wake_on_lan import send_wol_magic_packet


def result_within(seconds: float, fn: Callable[[], Any]) -> Any:
    """What fn returns or raises, or None when it takes longer: it then goes on by itself, and the caller is not kept waiting."""
    out: dict[str, Any] = {}

    def _run() -> None:
        try:
            out["value"] = fn()
        except Exception as exc:  # raised again where the answer is waited for
            out["error"] = exc

    th = threading.Thread(target=_run, daemon=True)
    th.start()
    th.join(seconds)
    if "error" in out:
        raise out["error"]
    return out.get("value")


# Sounds of flows that ran by themselves, for open pages (GET /api/v49/audio/events)
_FLOW_SOUNDS: list[dict[str, Any]] = []


def recent_flow_sounds() -> list[dict[str, Any]]:
    return list(_FLOW_SOUNDS)


def _eval_flow_condition(ctx: dict[str, Any], field: str, op: str, expected: Any) -> tuple[bool, str]:
    """Evaluate a single IF/AND/OR condition against flow ctx (stdout, exit_code, JSON keys, metrics)."""
    import re as _re
    aliases = {
        "stdout": "prev.output",
        "output": "prev.output",
        "stderr": "prev.stderr",
        "exit_code": "prev.exit_code",
        "exitCode": "prev.exit_code",
    }
    key = aliases.get(str(field or "").strip(), str(field or "").strip())
    actual = ctx.get(key)
    if actual is None and key and isinstance(ctx.get("prev.output"), str):
        raw_out = ctx["prev.output"].strip()
        if raw_out.startswith("{"):
            try:
                jobj = json.loads(raw_out)
                cur = jobj
                for part in key.split("."):
                    if isinstance(cur, dict) and part in cur:
                        cur = cur[part]
                    else:
                        cur = None
                        break
                actual = cur
            except Exception:
                pass
    act_str = "" if actual is None else str(actual)
    exp_str = "" if expected is None else str(expected)
    op_n = str(op or "==").strip().lower()

    def _to_num(v: str) -> float | None:
        try:
            return float(v.strip())
        except Exception:
            return None

    matched = False
    if op_n in ("==", "eq", "equals"):
        matched = act_str.strip().lower() == exp_str.strip().lower()
    elif op_n in ("!=", "ne", "not_equals"):
        matched = act_str.strip().lower() != exp_str.strip().lower()
    elif op_n == "contains":
        matched = exp_str.lower() in act_str.lower()
    elif op_n == "not_contains":
        matched = exp_str.lower() not in act_str.lower()
    elif op_n == "regex":
        try:
            matched = bool(_re.search(exp_str, act_str, _re.I))
        except Exception:
            matched = False
    elif op_n in (">", "<", ">=", "<="):
        an, en = _to_num(act_str), _to_num(exp_str)
        if an is not None and en is not None:
            matched = (an > en) if op_n == ">" else ((an < en) if op_n == "<" else ((an >= en) if op_n == ">=" else (an <= en)))
    return matched, f"{key} ({act_str[:48]!r}) {op_n} {exp_str[:48]!r} => {'TRUE' if matched else 'FALSE'}"


# Settings of a block that must be numbers, and what they can be.
_BLOCK_NUMBERS = {"port": (1, 65535), "delaySec": (0, 600), "expectStatus": (100, 599), "maxPerHour": (1, 1000), "cooldownSec": (0, 604800),
                  "offSec": (2, 600), "durationMin": (0, 525600), "timeoutSec": (0, 86400)}


def _with_numbers(cfg: dict[str, Any], fill: Callable[[Any], str]) -> dict[str, Any]:
    """The block's settings with its numbers as numbers. NumberError when one is not."""
    nums = {k: int(number_between(k, fill(cfg[k]), *lim)) for k, lim in _BLOCK_NUMBERS.items() if str(cfg.get(k) or "").strip()}
    return {**cfg, **nums}


def _http_url(url: str) -> str:
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("The address must start with http:// or https://")
    return url


def execute_flow(
    saved: dict[str, Any],
    topology: dict[str, Any],
    data_dir: Path,
    flow_id: str,
    dry_run: bool = True,
    initial_ctx: dict[str, Any] | None = None,
    start_after: str = "",
    start_branch: str = "ok",
    start_at: tuple[str, ...] = (),
    record: bool = True,
    _call_stack: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Run a flow. initial_ctx carries what fired it (trigger device, webhook payload, ...); start_at names the triggers that
    fired, and without it every trigger starts. start_after resumes after a node on start_branch (an Approval Gate that an
    admin decided). record=False keeps the run out of the history."""
    MAX_SUBFLOW_DEPTH = 5
    call_stack = tuple(_call_stack) + (str(flow_id),)
    flows = list_flows(saved)
    flow = next((f for f in flows if str(f.get("id")) == str(flow_id)), None)
    if not flow:
        raise ValueError("Flow not found")

    node_map = {str(n.get("id")): n for n in (flow.get("nodes") or []) if n.get("id")}
    edges = flow.get("edges") or []
    incoming = {str(e.get("to")) for e in edges}
    roots = [nid for nid, n in node_map.items() if str(n.get("type", "")).startswith("trigger_")]
    if not roots:
        roots = [nid for nid in node_map if nid not in incoming]

    trace: list[dict[str, Any]] = []
    visited: set[str] = set()
    queue = [str(n) for n in start_at if str(n) in node_map] or list(roots)
    if start_after:
        if start_after not in node_map:
            raise ValueError("Resume point is no longer in this flow")
        visited.add(start_after)
        queue = [str(e.get("to")) for e in edges if str(e.get("from")) == start_after and str(e.get("branch") or "ok") in (start_branch, "any", "next")]
    t_start = time.monotonic()
    ctx: dict[str, str] = {
        "node.ip": "",
        "node.label": "",
        "prev.output": "",
        "item.name": "Device",
        "item.ip": "",
        "item.subject": "Z9 Control Center Integration Alert",
        "item.body": "",
        "spot.cents": "",
    }
    for k, v in (initial_ctx or {}).items():
        ctx[str(k)] = "" if v is None else str(v)

    def _rv(val: Any, quoted: Callable[[str], str] = str) -> str:
        s = str(val or "")
        for k, v in ctx.items():
            s = s.replace("{{" + k + "}}", quoted(str(v)))
        return s

    def _in_url(v: str) -> str:
        return urllib.parse.quote(v, safe=":")

    def _in_json(v: str) -> str:
        return json.dumps(v, ensure_ascii=False)[1:-1]

    paused = False
    while queue:  # every block runs once, so this ends
        nid = queue.pop(0)
        if nid in visited or nid not in node_map:
            continue
        visited.add(nid)
        node = node_map[nid]
        ntype = str(node.get("type") or "")
        cfg = node.get("cfg") if isinstance(node.get("cfg"), dict) else {}
        ts = time.strftime("%H:%M:%S")
        branch = "ok"
        detail = ""
        extra: dict[str, Any] = {}
        output: str | None = None  # what the next block reads as {{prev.output}}; without it, the detail
        bad_number = ""
        try:
            cfg = _with_numbers(cfg, _rv)
        except NumberError as exc:
            bad_number = str(exc)
        is_action = ntype.startswith(("act_", "rmm_")) and ntype != "rmm_branch"
        if is_action:
            ctx.pop("prev.exit_code", None)

        locked = block_lock(data_dir, topology, str(flow.get("name") or flow_id), ntype, cfg, ctx, _rv) if is_action and not dry_run else None
        if bad_number:
            branch = "fail"
            detail = bad_number
            extra = {"badSetting": True}
        elif locked:
            branch = "fail"
            detail = f"Skipped: {locked['error']}"
            extra = {"skipped": True}
        elif ntype.startswith("trigger_"):
            tgt = str(cfg.get("target") or "").strip()
            if tgt and not ctx.get("node.ip"):
                ctx["node.ip"] = tgt
            if tgt and not ctx.get("node.label"):
                ctx["node.label"] = tgt
            if ntype == "trigger_latency":
                detail = f"High latency trigger armed ({tgt or 'target'} > {cfg.get('ms') or 150}ms)"
            elif ntype == "trigger_ssl_expiry":
                detail = f"SSL / Cipher expiry trigger armed (< {cfg.get('daysLeft') or 14} days left)"
            elif ntype == "trigger_rmm_endpoint":
                svc = str(cfg.get("serviceName") or "").strip()
                detail = f"RMM Endpoint alert trigger armed ({cfg.get('condition') or 'service_down'}{': ' + svc if svc else ''} on {cfg.get('agentId') or 'any agent'})"
            elif ntype == "trigger_win_event":
                eid = str(cfg.get("eventId") or "").strip()
                logn = str(cfg.get("logName") or "System").strip()
                lvl = str(cfg.get("level") or "").strip()
                aid = str(cfg.get("agentId") or "").strip()
                contains = str(cfg.get("contains") or "").strip()
                if dry_run:
                    detail = f"Windows Event Viewer trigger armed ({logn} EventID={eid or '*'}{', ' + lvl if lvl else ''})"
                else:
                    try:
                        from lannoc_rmm_agent import query_agent_events
                        ev_res = query_agent_events(data_dir, agent_id=aid, log_name=logn, level=lvl, event_id=eid, q=contains, limit=5)
                        hits = ev_res.get("events") or []
                        if hits:
                            h0 = hits[0]
                            ctx["node.label"] = h0.get("hostname") or aid
                            output = f"[{h0.get('log')}] Event {h0.get('event_id')} ({h0.get('source')}): {h0.get('message')}"
                            detail = f"Matched {len(hits)} event(s): {h0.get('hostname')} EventID {h0.get('event_id')} ({h0.get('source')})"
                        else:
                            branch = "fail"
                            detail = f"No matching Windows events ({logn} EventID={eid or '*'})"
                    except Exception as exc:
                        branch = "fail"
                        detail = f"Event query error: {exc}"
            elif ntype == "trigger_snmp_trap" and not ctx.get("trap.oid"):
                detail = (f"SNMP trap trigger armed (OID {cfg.get('oidPrefix') or 'any'}, from {cfg.get('source') or 'any device'}, "
                          f"severity ≥ {cfg.get('minSeverity') or 'info'}); it starts when the trap receiver gets a matching trap")
            elif ctx.get("trigger.reason"):
                detail = f"Fired: {ctx['trigger.reason']}"
            else:
                detail = f"Started manually ({tgt or cfg.get('cron') or cfg.get('centsKwh') or cfg.get('thresholdPct') or 'event'})"
        elif ntype in ("pull_itglue", "pull_cmdb"):
            # These blocks never called IT Glue / NetBox / JSM: they used to report "Pulled N items" while copying the
            # first device of the map. Until a real pull exists, say so instead of passing made-up data on.
            what = "IT Glue" if ntype == "pull_itglue" else "CMDB / JSM"
            branch = "fail"
            detail = (f"{what} pull is not available yet: nothing was read. Use the {what} Sync block to push the inventory, "
                      "or an HTTP Webhook block to call its API.")
        elif ntype == "pull_rmm":
            # Z9 Control Center's own RMM agents: offline endpoints and stopped services (Syncro / Datto are not read here).
            try:
                from lannoc_rmm_agent import list_rmm_agents
                agents = list_rmm_agents(data_dir).get("agents") or []
                problems = []
                for ag in agents:
                    if not ag.get("online"):
                        problems.append(f"{ag.get('hostname')}: offline")
                    for sv in ((ag.get("telemetry") or {}).get("services") or []):
                        if isinstance(sv, dict) and str(sv.get("status") or "").lower() in ("stopped", "failed"):
                            problems.append(f"{ag.get('hostname')}: {sv.get('name')} {sv.get('status')}")
                output = "\n".join(problems[:20])
                if problems:
                    ctx["item.name"] = problems[0].split(":")[0]
                branch = "ok" if problems else "fail"
                extra["answer"] = True
                detail = f"{len(problems)} RMM alert(s) across {len(agents)} agent(s)" + (f": {problems[0]}" if problems else "")
            except Exception as exc:
                branch = "fail"
                detail = f"RMM read error: {exc}"
        elif ntype == "pull_tickets":
            try:
                from lannoc_helpdesk import list_psa_tickets
                from lannoc_tickets import list_tickets
                open_tks = [x for x in list_tickets(data_dir)["tickets"] if x.get("status") not in ("resolved", "closed")]
                titles = {str(x.get("title") or "") for x in open_tks}  # one ticket can be in Z9 and in the helpdesk
                open_tks += [x for x in list_psa_tickets(data_dir) if x.get("status") == "open" and str(x.get("subject") or "") not in titles]
                output = "\n".join(f"{x.get('id')}: {x.get('title') or x.get('subject') or ''}" for x in open_tks[:50])
                detail = f"{len(open_tks)} open ticket(s)" + (f": {output.splitlines()[0]}" if open_tks else "")
            except Exception as exc:
                branch = "fail"
                detail = f"Ticket pull error: {exc}"
        elif ntype == "logic_map_fields":
            ctx["item.subject"] = _rv(cfg.get("mapSubject") or "Integration Alert: {{item.name}}")
            ctx["item.body"] = _rv(cfg.get("mapBody") or "Host {{item.name}} ({{item.ip}}) — {{prev.output}}")
            detail = f"Mapped fields → subject='{ctx['item.subject'][:60]}'"
        elif ntype == "logic_circuit_breaker":
            mx = max(1, int(cfg.get("maxPerHour") or 3))
            cd = max(10, int(cfg.get("cooldownSec") or 300))
            if dry_run:
                detail = f"Circuit-breaker OK (limit {mx}/hr, cooldown {cd}s) [dry-run]"
            else:
                try:
                    from lannoc_flow_scheduler import check_circuit_breaker, record_circuit_run
                    guard = f"{flow_id}:{nid}"  # its own count: the scheduler counts the runs of the flow
                    ok_cb, msg_cb = check_circuit_breaker(guard, max_per_hour=mx, cooldown_sec=cd)
                    branch = "ok" if ok_cb else "fail"
                    detail = msg_cb
                    if ok_cb:
                        record_circuit_run(guard)
                except Exception as exc:
                    branch = "fail"
                    detail = str(exc)
        elif ntype == "logic_approval":
            pr = _rv(cfg.get("prompt") or "Approve automated recovery action?")
            if dry_run:
                detail = f"Approval Gate simulated OK: '{pr}'"
            else:
                try:
                    from lannoc_flow_approvals import create_approval_request
                    apr = create_approval_request(data_dir, flow_id, str(flow.get("name") or flow_id), nid, pr, ctx=ctx)
                    branch = "paused"  # nothing after it runs before an admin decides
                    paused = True
                    detail = f"Paused: waiting for an admin to approve ({apr.get('id')}): {pr}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Approval error: {exc}"
        elif ntype == "act_quarantine":
            tgt = _rv(cfg.get("target") or ctx.get("node.ip") or "")
            rsn = _rv(cfg.get("reason") or "Automated Flow quarantine")
            if dry_run:
                detail = f"Dry-run quarantine host '{tgt or 'target'}' ({rsn})"
            else:
                try:
                    from lannoc_quarantine_list import quarantine_host
                    quarantine_host(saved, data_dir, target=tgt, reason=rsn)
                    branch = "fail"  # so that a flow never goes on as if the device were cut off
                    detail = f"{tgt} added to the quarantine list ({rsn}), but not blocked: Z9 can't block a device on the router or switch yet"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Quarantine error: {exc}"
        elif ntype == "act_jsm_assets_sync":
            if dry_run:
                detail = "Dry-run comparison with Atlassian JSM Assets"
            else:
                try:
                    from lannoc_jsm_assets import compare_jsm_assets
                    detail = compare_jsm_assets(saved, topology)["summary"]
                except Exception as exc:
                    branch = "fail"
                    detail = f"JSM Assets error: {exc}"
        elif ntype == "act_ai_analyze":
            mode = str(cfg.get("mode") or "triage")
            instr = _rv(cfg.get("instruction") or "Classify severity and summarize")
            inp = _rv(cfg.get("input") or ctx.get("prev.output") or ctx.get("item.body") or "")
            if not get_v51_ai_options(saved)["enableFlowTriage"]:
                branch = "fail"
                detail = "The AI step is turned off in Settings (Local AI & Copilot)"
            elif dry_run:
                ctx["ai.summary"] = f"[Dry-Run AI {mode}] {inp[:120]}"
                ctx["ai.severity"] = "warn"
                detail = f"Dry-run Local AI ({mode}): {instr[:80]}"
            else:
                try:
                    from lannoc_ai_reports import ai_triage_for_flow
                    r = ai_triage_for_flow(saved, inp, mode=mode, instruction=instr)
                    branch = str(r.get("branch") or "ok")
                    ctx["ai.summary"] = str(r.get("summary") or "")
                    ctx["ai.severity"] = str(r.get("severity") or "warn")
                    if r.get("ok"):
                        extra["answer"] = True  # "ignore" takes the red connection, but the step did its work
                        detail = f"AI ({r.get('source')}, {ctx['ai.severity']}): {ctx['ai.summary'][:160]}"
                    else:
                        detail = f"Nothing was analysed. {r.get('reason') or ''}".strip()
                except Exception as exc:
                    branch = "fail"
                    detail = f"AI error: {exc}"
        elif ntype == "act_plugin_block":
            pid = str(cfg.get("pluginId") or "").strip()
            bid = str(cfg.get("blockId") or "").strip()
            inp = _rv(cfg.get("input") or ctx.get("prev.output") or "")
            if not pid:
                branch = "fail"
                detail = "Plugin ID is required"
            elif dry_run:
                ctx["plugin.output"] = f"[Dry-Run Plugin {pid}/{bid or 'default'}]"
                detail = f"Dry-run Plugin Block: {pid} ({bid or 'poll'})"
            else:
                try:
                    from lannoc_plugins import run_plugin_action
                    r = run_plugin_action(data_dir, pid, action="flow_block" if bid else "poll", params={"blockId": bid, "input": inp}, topology=topology)
                    branch = "ok" if r.get("ok") else "fail"
                    out_txt = json.dumps(r.get("result"), ensure_ascii=False) if r.get("ok") else str(r.get("error") or "Plugin failed")
                    ctx["plugin.output"] = out_txt[:400]
                    detail = f"Plugin {pid}: {out_txt[:180]}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Plugin error: {exc}"
        elif ntype == "act_subflow":
            sub_id = str(cfg.get("flowId") or "").strip()
            if not sub_id:
                branch = "fail"
                detail = "Sub-flow ID is required"
            elif sub_id in call_stack:
                branch = "fail"
                detail = f"Sub-flow cycle blocked ('{sub_id}' is already in call chain)"
            elif len(call_stack) > MAX_SUBFLOW_DEPTH:
                branch = "fail"
                detail = f"Max sub-flow depth ({MAX_SUBFLOW_DEPTH}) reached"
            elif dry_run:
                detail = f"Dry-run Sub-Flow '{sub_id}' (depth {len(call_stack)}/{MAX_SUBFLOW_DEPTH})"
            else:
                try:
                    sr = execute_flow(
                        saved,
                        topology,
                        data_dir,
                        sub_id,
                        dry_run=dry_run,
                        initial_ctx=ctx,
                        _call_stack=call_stack,
                    )
                    sub_trace = sr.get("trace") or []
                    if sr.get("paused"):
                        branch = "fail"
                        detail = f"Sub-Flow '{sub_id}' waits for an approval. Approving finishes the sub-flow, not this flow."
                    elif sr.get("failed"):
                        branch = "fail"
                        detail = f"Sub-Flow '{sub_id}' failed: {sr['failed']}"
                    else:
                        detail = f"Sub-Flow '{sub_id}' completed ({len(sub_trace)} steps, depth {len(call_stack)}/{MAX_SUBFLOW_DEPTH})"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Sub-Flow error: {exc}"
        elif ntype == "logic_if":
            fld = str(cfg.get("field") or "prev.output")
            op = str(cfg.get("op") or "contains")
            val = cfg.get("value", "")
            neg = bool(cfg.get("negate", False))
            ok_c, desc_c = _eval_flow_condition(ctx, fld, op, val)
            if neg:
                ok_c = not ok_c
            branch = "ok" if ok_c else "fail"
            detail = f"IF {'NOT ' if neg else ''}{desc_c} → {'IF (ok)' if ok_c else 'ELSE (fail)'}"
        elif ntype == "logic_and_or":
            mode = str(cfg.get("mode") or "AND").strip().upper()
            if mode not in ("AND", "OR"):
                mode = "AND"
            neg = bool(cfg.get("negate", False))
            rules = cfg.get("rules") if isinstance(cfg.get("rules"), list) else []
            if not rules:
                branch = "ok" if not neg else "fail"
                detail = f"{mode} gate (no rules configured)"
            else:
                evals = [_eval_flow_condition(ctx, r.get("field", "prev.output"), r.get("op", "=="), r.get("value", "")) for r in rules[:6] if isinstance(r, dict)]
                res_b = all(x[0] for x in evals) if mode == "AND" else any(x[0] for x in evals)
                if neg:
                    res_b = not res_b
                branch = "ok" if res_b else "fail"
                summary = f" {mode} ".join(x[1] for x in evals)
                detail = f"{'NOT ' if neg else ''}({summary}) → {'TRUE (ok)' if res_b else 'FALSE (fail)'}"
        elif ntype == "logic_maint":
            # Running windows from the one maintenance store that cover the target (name, room, IP, ID, CIDR or all).
            import lannoc_maintenance as _mw
            tgt = _rv(cfg.get("target")).strip()
            n_ip, n_label = str(ctx.get("node.ip") or ""), str(ctx.get("node.label") or "")
            hit = _mw.active_window_for_device(Path(data_dir), ip=tgt or n_ip, node_id=tgt, label=tgt or n_label, room=tgt)
            shown = tgt or n_ip or n_label
            branch = "fail" if hit else "ok"
            detail = (f"Skipped: maintenance window '{hit.get('name') or hit.get('scope_id') or 'all'}' is running" if hit
                      else f"No maintenance window running{' for ' + shown if shown else ''}")
        elif ntype == "logic_time_window":
            now_hm = time.strftime("%H:%M")
            s_hm = str(cfg.get("startHHMM") or "07:00")[:5]
            e_hm = str(cfg.get("endHHMM") or "22:00")[:5]
            inside = (s_hm <= now_hm <= e_hm) if s_hm <= e_hm else (now_hm >= s_hm or now_hm <= e_hm)
            branch = "ok" if inside else "fail"
            detail = f"Current {now_hm} is {'inside' if inside else 'outside'} window {s_hm}–{e_hm}"
        elif ntype == "logic_delay":
            sec = max(1, int(cfg.get("delaySec") or 5))
            if not dry_run:
                time.sleep(sec)
            detail = f"Waited {sec}s" + (" (simulated)" if dry_run else "")
        elif ntype == "logic_ping":
            host = _rv(cfg.get("host") or cfg.get("target") or ctx.get("node.ip")).strip()
            port = int(cfg.get("port") or 0)
            wait = int(cfg.get("delaySec") or 0)
            shown = f"{host}:{port}" if port else host
            if dry_run:
                detail = f"Dry-run check of {shown}" + (f" after {wait}s" if wait else "")
            elif not re.fullmatch(r"[A-Za-z0-9:][A-Za-z0-9._:%-]*", host):
                branch = "fail"
                detail = "Ping check has no valid host"
            else:
                time.sleep(wait)
                if port:
                    up = _tcp_or_ping_check(host, port)
                else:
                    from lannoc_ping_matrix import probe
                    up = probe(host) is not None
                branch = "ok" if up else "fail"
                detail = f"{shown} {'answers' if up else 'does not answer'}"
        elif ntype == "logic_http_check":
            url = _rv(cfg.get("url"), _in_url).strip()
            exp = int(cfg.get("expectStatus") or 200)
            if dry_run:
                detail = f"Dry-run HTTP check {url_without_secrets(url) or '(no URL)'} (expect {exp})"
            else:
                try:
                    try:
                        with urllib.request.urlopen(urllib.request.Request(_http_url(url), method="GET"), timeout=6) as resp:
                            status, output = resp.status, resp.read(65536).decode("utf-8", errors="replace")[:8000]
                    except urllib.error.HTTPError as exc:  # 404 and the like can be what is expected
                        status = exc.code
                    branch = "ok" if status == exp else "fail"
                    detail = f"HTTP {status} (expected {exp})"
                except Exception as exc:
                    branch = "fail"
                    detail = f"HTTP check failed: {exc}"
        elif ntype == "act_http_webhook":
            url = _rv(cfg.get("url"), _in_url).strip()
            shown = url_without_secrets(url)  # the address of a webhook often holds its key
            method = str(cfg.get("method") or "POST").upper()
            body_txt = _rv(cfg.get("body") or "{}", _in_json)
            if dry_run:
                detail = f"Dry-run HTTP {method} → {shown or '(no URL)'}"
            else:
                try:
                    data = body_txt.encode("utf-8") if method in ("POST", "PUT", "PATCH") else None
                    req = urllib.request.Request(_http_url(url), data=data, method=method, headers={"Content-Type": "application/json"} if data is not None else {})
                    with urllib.request.urlopen(req, timeout=8) as resp:
                        output = resp.read(65536).decode("utf-8", errors="replace")[:8000]
                        detail = f"HTTP {method} {shown} → {resp.status}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Webhook error: {exc}"
        elif ntype in ("act_ticket", "rmm_open_ticket"):
            subj = _rv(cfg.get("subject") or node.get("label") or "Z9 Control Center Flow Incident")
            desc = _rv(cfg.get("description") or ctx.get("prev.output") or "")
            prio = str(cfg.get("priority") or "high")
            node_ip = _rv(cfg.get("target") or ctx.get("node.ip") or "")
            if dry_run:
                detail = f"Dry-run create helpdesk ticket: '{subj}' ({prio})"
            else:
                notes, problems = [], []
                try:
                    from lannoc_tickets import create_ticket as _create_lite_ticket
                    lr = _create_lite_ticket(data_dir, {
                        "subject": subj,
                        "description": desc,
                        "priority": prio,
                        "node_ip": node_ip,
                        "source": "flow",
                    })
                    if lr.get("ok") and lr.get("ticket"):
                        notes.append(f"Internal #{lr['ticket'].get('id')}")
                    else:
                        problems.append(str(lr.get("error") or "not created"))
                except Exception as exc:
                    problems.append(str(exc))
                try:
                    from lannoc_helpdesk import create_psa_ticket as create_ticket
                    r = create_ticket(saved, data_dir, subj, desc, node_ip=node_ip, priority=prio, source="flow")
                    tk = r.get("ticket") or {}
                    notes.append(f"PSA {tk.get('id')} ({tk.get('note') or 'created'})")
                except Exception as exc:
                    problems.append(str(exc))
                branch = "ok" if notes else "fail"
                detail = ("Ticket created: " + " · ".join(notes) if notes else "No ticket was created") + (f" ({'; '.join(problems)})" if problems else "")
        elif ntype == "act_email":
            to_addr = _rv(cfg.get("to") or "").strip()
            subj = _rv(cfg.get("subject") or node.get("label") or "Z9 Control Center Flow Alert")
            body = _rv(cfg.get("body") or cfg.get("message") or ctx.get("prev.output") or "")
            rep_cfg = dict((saved.get("reports") or {})) if isinstance(saved, dict) else {}
            provider = str(rep_cfg.get("provider") or "smtp").strip().lower()
            if not to_addr:
                to_addr = str(rep_cfg.get("to") or "").strip()
            if dry_run:
                prov_label = provider or "unconfigured"
                detail = f"Dry-run email via {prov_label} to '{to_addr or '(default recipient)'}': '{subj}'"
            else:
                # Never send direct MX mail from Z9 Control Center: require configured Google Workspace, M365, or external SMTP relay
                from report_mailer import mail_ready
                has_relay = mail_ready(rep_cfg)
                if not has_relay:
                    branch = "fail"
                    detail = "Email relay not configured: configure Google Workspace (Gmail), Microsoft 365, or External SMTP in Settings → Scheduled Reports (direct sending is disabled)."
                else:
                    try:
                        from report_mailer import send_report_email
                        mail_cfg = dict(rep_cfg)
                        if to_addr:
                            mail_cfg["to"] = to_addr
                        res = send_report_email(mail_cfg, subj, body or subj, [])
                        if res.get("ok"):
                            detail = f"Email sent via {res.get('provider')} to {', '.join(res.get('recipients') or [])}"
                        else:
                            branch = "fail"
                            detail = f"Email failed: {res.get('error') or 'unknown error'}"
                    except Exception as exc:
                        branch = "fail"
                        detail = f"Email error: {exc}"
        elif ntype == "act_postmortem":
            title = _rv(cfg.get("title") or "Automated Incident Post-Mortem")
            if dry_run:
                detail = f"Dry-run generate Post-Mortem: '{title}'"
            else:
                try:
                    from lannoc_postmortems import generate_postmortem
                    r = generate_postmortem(saved, topology, data_dir, {"title": title, "nodeId": _rv(cfg.get("target")), "durationMin": int(cfg.get("durationMin") or 15)})
                    detail = f"Generated Post-Mortem {(r.get('postmortem') or {}).get('id')}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Post-Mortem error: {exc}"
        elif ntype == "act_itglue_sync":
            if dry_run:
                detail = "Dry-run IT Glue MSP Documentation Sync"
            else:
                try:
                    from lannoc_itglue import sync_itglue
                    r = sync_itglue(saved, topology, data_dir, dry_run=False)
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"IT Glue synced {r.get('syncedCount')}/{r.get('deviceCount')} devices"
                except Exception as exc:
                    branch = "fail"
                    detail = f"IT Glue sync error: {exc}"
        elif ntype == "act_cmdb_sync":
            if dry_run:
                detail = "Dry-run NetBox / Snipe-IT comparison"
            else:
                try:
                    from lannoc_cmdb import compare_cmdb
                    r = compare_cmdb(saved, topology)
                    branch = "ok" if r.get("ok") else "fail"
                    detail = str(r.get("summary") or "")
                except Exception as exc:
                    branch = "fail"
                    detail = f"CMDB error: {exc}"
        elif ntype == "notify_audio":
            kind = str(cfg.get("kind") or "alert")
            msg = _rv(cfg.get("message") or node.get("label") or "Z9 Control Center Alert")
            extra["audioEvent"] = {"kind": kind, "message": msg}
            if ctx.get("trigger.reason") and not dry_run:  # nobody clicked Run, so open pages must ask for it
                _FLOW_SOUNDS.insert(0, {"ts": now_iso(), "nodeId": nid, "label": msg, "kind": "flow", "detail": kind})
                del _FLOW_SOUNDS[20:]
            detail = f"Audio {kind}: {msg}" + (" [dry-run]" if dry_run else "")
        elif ntype == "act_bash_ssh" or ntype == "act_powershell":
            mode = "bash_ssh" if ntype == "act_bash_ssh" else str(cfg.get("psMode") or "powershell_ssh")
            host = _rv(cfg.get("host")).strip()
            max_rt = parse_max_runtime_sec(cfg)
            if dry_run:
                detail = f"Dry-run {mode} on {host or '?'} ({len(str(cfg.get('script') or ''))} chars, max {max_rt}s)"
            else:
                try:
                    res = run_remote_script(
                        data_dir,
                        host=host,
                        script=str(cfg.get("script") or ""),
                        mode=mode,
                        user=str(cfg.get("user") or "root"),
                        port=int(cfg.get("port") or 22),
                        key_id=str(cfg.get("keyId") or ""),
                        timeout=max_rt,
                    )
                    branch = "ok" if res.get("ok") else "fail"
                    if res.get("exitCode") is not None:
                        ctx["prev.exit_code"] = str(res["exitCode"])
                    output = str(res.get("stdout") or res.get("stderr") or "").strip()[-8000:]
                    ctx["prev.stderr"] = str(res.get("stderr") or "").strip()[-2000:]
                    out_snip = (res.get("stdout") or res.get("stderr") or "").strip().splitlines()
                    detail = f"Exit {res.get('exitCode')} ({res.get('durationMs')}ms): {(out_snip[0] if out_snip else 'done')[:120]}"
                except KeyedError as exc:
                    branch = "fail"
                    detail = f"Timed out after {max_rt}s: {exc}" if exc.key == "errScriptTimeout" else f"Script error: {exc}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Script error: {exc}"
        elif ntype == "act_ansible":
            pb = str(cfg.get("playbook") or "").strip()
            max_rt = parse_max_runtime_sec(cfg)
            if dry_run:
                detail = f"Dry-run Ansible playbook '{pb or '?'}' (max {max_rt}s)"
            elif not pb:
                branch = "fail"
                detail = "Ansible block has no playbook"
            else:
                try:
                    from lannoc_ansible import run_playbook_async, wait_for_job
                    r = run_playbook_async(data_dir, topology, pb, limit_target=_rv(cfg.get("limit")), timeout=max_rt)
                    if r.get("ok"):
                        job = wait_for_job(str(r["job"]["id"]))
                        out = str(job.get("output") or "").strip()
                        ctx["prev.output"] = out[-2000:]
                        branch = "ok" if job["status"] == "success" else "fail"
                        detail = f"Playbook {pb}: exit {job.get('exitCode')}" + (f": {out.splitlines()[-1][:160]}" if branch == "fail" and out else "")
                    else:
                        branch, detail = "fail", str(r.get("error") or "Failed")
                except Exception as exc:
                    branch = "fail"
                    detail = f"Ansible error: {exc}"
        elif ntype == "logic_rmm_wait":
            aid = str(cfg.get("agentId") or "").strip()
            svc = str(cfg.get("serviceName") or "").strip()
            tsec = int(cfg.get("timeoutSec") or 60)
            if dry_run:
                detail = f"Dry-run wait up to {tsec}s for '{svc or 'service'}' on {aid or 'agent'} to recover"
            else:
                try:
                    from lannoc_rmm_agent import list_rmm_agents
                    agents = list_rmm_agents(data_dir).get("agents") or []
                    ag = next((a for a in agents if a.get("agent_id") == aid or a.get("hostname") == aid), None)
                    if not ag:
                        branch = "fail"
                        detail = f"RMM agent '{aid}' not found"
                    else:
                        bad_svcs = [s for s in (ag.get("telemetry", {}).get("services") or []) if str(s.get("name") or "").lower() == svc.lower() and str(s.get("status") or "").lower() != "running"]
                        if bad_svcs:
                            branch = "fail"
                            detail = f"Service '{svc}' still unhealthy on {ag.get('hostname')}"
                        else:
                            branch = "ok"
                            detail = f"Service '{svc or 'endpoint'}' healthy on {ag.get('hostname')}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"RMM check error: {exc}"
        elif ntype.startswith("rmm_"):
            import lannoc_flow_endpoint_blocks as _ep_blocks
            try:
                branch, detail = _ep_blocks.run(data_dir, ntype, cfg, ctx, dry_run)
            except Exception as exc:
                branch = "fail"
                detail = f"Endpoint block error: {exc}"
        elif ntype == "act_rmm_script":
            aid = str(cfg.get("agentId") or "").strip()
            shell = str(cfg.get("shell") or "bash").strip()
            script = str(cfg.get("script") or "").strip()
            if dry_run:
                detail = f"Dry-run signed RMM {shell} script on {aid or 'agent'} ({len(script)} chars)"
            else:
                try:
                    from lannoc_rmm_agent import dispatch_signed_command
                    r = dispatch_signed_command(data_dir, aid, script, shell=shell, script_name="Flow Remediation", actor="flow")
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Queued signed command {r.get('command', {}).get('cmd_id')}" if r.get("ok") else str(r.get("error") or "Failed")
                except Exception as exc:
                    branch = "fail"
                    detail = f"RMM script error: {exc}"
        elif ntype == "act_semaphore":
            tid = str(cfg.get("templateId") or "").strip()
            if dry_run:
                detail = f"Dry-run Semaphore/AWX Template #{tid or '?'}"
            else:
                try:
                    from lannoc_ansible import trigger_bridge_template
                    r = trigger_bridge_template(saved, tid)
                    detail = f"Triggered {r.get('provider')} template #{tid}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Semaphore error: {exc}"
        elif ntype == "act_wol":
            mac = _rv(cfg.get("mac")).strip()
            if dry_run:
                detail = f"Dry-run WoL Magic Packet → {mac or 'AA:BB:CC:DD:EE:FF'}"
            else:
                try:
                    send_wol_magic_packet(mac)
                    detail = f"Sent WoL Magic Packet to {mac}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"WoL error: {exc}"
        elif ntype == "act_plug":
            # These three used to report success in a live run without doing anything.
            tgt = _rv(cfg.get("target") or cfg.get("plug") or "").strip()
            off = int(cfg.get("offSec") or 10)
            kind = str(cfg.get("kind") or "shelly")
            ha_max_off = parse_max_runtime_sec(cfg, default=30, min_sec=3, max_sec=600)
            if kind == "ha" and off > ha_max_off:
                branch = "fail"
                detail = f"A plug in Home Assistant can be off for {ha_max_off} seconds at most: Z9 has to switch it on again itself. Raise Max runtime (up to 600), or use a Shelly plug, which does that alone."
            elif dry_run:
                detail = f"Dry-run power-cycle smart plug '{tgt or 'plug'}' ({off}s off)"
            else:
                try:
                    from lannoc_smart_plugs import power_cycle_plug
                    r = power_cycle_plug(saved, {"kind": kind, "target": tgt, "delaySec": off}, max_off=ha_max_off if kind == "ha" else 600)
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Power-cycled {tgt} ({off}s)" if r.get("ok") else f"Smart plug failed: {r.get('error') or 'unknown error'}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Smart plug error: {exc}"
        elif ntype == "act_docker":
            cont = _rv(cfg.get("container") or "").strip()
            act = str(cfg.get("action") or "restart").strip().lower()
            if dry_run:
                detail = f"Dry-run Docker {act} '{cont or 'container'}'"
            elif not cont:
                branch = "fail"
                detail = "Docker block has no container name or ID"
            else:
                try:
                    from lannoc_docker_actions import run_docker_quick_action
                    r = run_docker_quick_action(cont, act, host=_rv(cfg.get("host") or ""), port=int(cfg.get("port") or 2375))
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Docker {act} {cont}: {'done' if r.get('ok') else r.get('error') or 'failed'}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Docker error: {exc}"
        elif ntype == "act_proxmox":
            vmid = _rv(cfg.get("vmid") or "").strip()
            act = str(cfg.get("action") or "reboot").strip().lower()
            if dry_run:
                detail = f"Dry-run Proxmox {act} VM/CT {vmid or '?'}"
            elif not vmid or not str(cfg.get("node") or "").strip():
                branch = "fail"
                detail = "Proxmox block needs the node name and VM/CT ID"
            else:
                try:
                    from lannoc_proxmox import run_proxmox_quick_action
                    r = run_proxmox_quick_action(saved, str(cfg.get("node")), str(cfg.get("vmtype") or "qemu"), vmid, act)
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Proxmox {act} {vmid}: {'done' if r.get('ok') else r.get('error') or 'failed'}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Proxmox error: {exc}"
        elif ntype == "notify_alert":
            msg = _rv(cfg.get("message") or node.get("label") or "Z9 Control Center flow alert")
            title = _rv(cfg.get("title") or str(flow.get("name") or "Z9 Control Center Flow"))
            if dry_run:
                detail = f"Dry-run routed alert: '{msg[:80]}'"
            else:
                try:
                    from lannoc_alert_routing import send_routed_alert
                    r = send_routed_alert(saved, title, msg, severity=str(cfg.get("severity") or "warning"))
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Alert sent: {msg[:80]}" if r.get("ok") else f"Alert not sent: {r.get('error') or r.get('reason') or 'alert routing not configured'}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Alert error: {exc}"
        else:
            branch = "fail"
            detail = f"Unknown block type '{ntype}': nothing was done"

        ctx["prev.output"] = detail if output is None else output
        if is_action:  # what "exit_code" in a condition reads: the step's own code, else 0 for success and 1 for failure
            ctx.setdefault("prev.exit_code", "0" if branch == "ok" else "1")
        step_rec = {
            "ts": ts,
            "nodeId": nid,
            "label": str(node.get("label") or ntype),
            "type": ntype,
            "branch": branch,
            "detail": detail,
        }
        if extra:
            step_rec.update(extra)
        trace.append(step_rec)

        for e in edges:
            if str(e.get("from")) == nid:
                eb = str(e.get("branch") or "ok")
                if branch != "paused" and eb in (branch, "any", "next"):
                    queue.append(str(e.get("to")))

    dur_ms = int((time.monotonic() - t_start) * 1000)
    # A condition or a check that says no is an answer, not a failure
    fails = [x for x in trace if x["branch"] == "fail" and (x.get("badSetting") or not (x["type"].startswith("logic_") or x["type"] == "rmm_branch" or x.get("answer")))]
    # For whoever started the flow: a failure with a red connection was planned for, and the flow went on along it.
    planned = {str(e.get("from")) for e in edges if str(e.get("branch") or "ok") in ("fail", "any", "next")}
    said = [f"{x['label']}: {x['detail']}"[:240] for x in fails if x["nodeId"] not in planned]
    if record:
        _record_flow_history(data_dir, {
            "ts": now_iso(),
            "flowId": flow_id,
            "flowName": str(flow.get("name") or flow_id),
            "dryRun": dry_run,
            "steps": len(trace),
            "status": "paused" if paused else ("warn" if fails else "ok"),
            "failed": f"{fails[0]['label']}: {fails[0]['detail']}"[:240] if fails else "",
            "durationMs": dur_ms,
        })

    return {"ok": True, "flowId": flow_id, "dryRun": dry_run, "durationMs": dur_ms, "paused": paused, "failed": said[0] if said else "", "trace": trace}


def _route_flows_run(req: Any) -> None:
    body = req.body(allow_empty=False)
    cur = req.settings()
    req.send(200, execute_flow(cur, req.topology(), req.data_dir, str(body.get("id") or ""), dry_run=bool(body.get("dryRun", True))))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("POST", "/api/v41/flows/run",          _route_flows_run,             None),
]
