"""Starts flows by their triggers: schedules, devices, endpoints, prices and events, with a limit on the runs."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import socket
import threading
import time
from pathlib import Path
from typing import Any, Callable

from z9_common import first_node_ip, has_address, now_iso, read_json, write_json
from z9_flow_engine import execute_flow
from z9_flows import list_flows

_SCHED_STATE: dict[str, Any] = {
    "running": False,
    "lastTickAt": "",
    "ticks": 0,
    "autoRuns": 0,
    "lastError": "",
    "lastAutoRun": {},
    "recentEvents": [],
    "runTimestamps": {},  # flowId (or flowId:node for a Flap Guard block) -> list[float] for circuit-breaker / cooldown
    "startedAt": 0.0,
}
_SCHED_LOCK = threading.Lock()


def get_scheduler_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v50Scheduler")
    cfg = raw if isinstance(raw, dict) else {}
    with _SCHED_LOCK:
        st = {
            "running": _SCHED_STATE["running"],
            "lastTickAt": _SCHED_STATE["lastTickAt"],
            "ticks": _SCHED_STATE["ticks"],
            "autoRuns": _SCHED_STATE["autoRuns"],
            "lastError": _SCHED_STATE["lastError"],
            "lastAutoRun": dict(_SCHED_STATE["lastAutoRun"]),
            "recentEvents": list(_SCHED_STATE["recentEvents"][:20]),
        }
    return {
        "ok": True,
        "enabled": bool(cfg.get("enabled", False)),
        "intervalSec": max(30, min(3600, int(cfg.get("intervalSec") or 60))),
        "maxRunsPerHour": max(1, min(60, int(cfg.get("maxRunsPerHour") or 3))),
        "cooldownSec": max(60, min(86400, int(cfg.get("cooldownSec") or 300))),
        "state": st,
    }


def save_scheduler_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v50Scheduler")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    if "enabled" in body:
        cfg["enabled"] = bool(body.get("enabled"))
    if "intervalSec" in body:
        cfg["intervalSec"] = max(30, min(3600, int(body.get("intervalSec") or 60)))
    if "maxRunsPerHour" in body:
        cfg["maxRunsPerHour"] = max(1, min(60, int(body.get("maxRunsPerHour") or 3)))
    if "cooldownSec" in body:
        cfg["cooldownSec"] = max(60, min(86400, int(body.get("cooldownSec") or 300)))
    saved["v50Scheduler"] = cfg
    return get_scheduler_config(saved)


def check_circuit_breaker(flow_id: str, max_per_hour: int = 3, cooldown_sec: int = 300) -> tuple[bool, str]:
    now = time.time()
    with _SCHED_LOCK:
        runs = _SCHED_STATE["runTimestamps"].get(flow_id, [])
        if runs and (now - runs[-1]) < cooldown_sec:
            rem = int(cooldown_sec - (now - runs[-1]))
            return False, f"Cooldown active ({rem}s remaining)"
        arr = [ts for ts in runs if (now - ts) < 3600]
        if len(arr) >= max_per_hour:
            return False, f"Circuit-breaker tripped ({len(arr)}/{max_per_hour} runs in last hour)"
        return True, f"Allowed ({len(arr)}/{max_per_hour} runs in last hour)"


def record_circuit_run(flow_id: str) -> None:
    now = time.time()
    with _SCHED_LOCK:
        arr = [ts for ts in _SCHED_STATE["runTimestamps"].get(flow_id, []) if (now - ts) < 3600]
        _SCHED_STATE["runTimestamps"][flow_id] = [*arr, now]


def normalize_cron(expr: Any) -> str:
    """A 5-field cron (minute hour day month weekday), or "" if it cannot be one. Quartz-style 6/7-field forms that AI
    models often write ("0 0 7 * * *", "0 0 7 ? * MON-FRI 2027") lose their seconds (and year) field, "?" becomes "*"."""
    parts = str(expr or "").strip().split()
    if len(parts) == 7:
        parts = parts[1:6]
    elif len(parts) == 6:
        parts = parts[1:]
    parts = ["*" if t == "?" else t for t in parts]
    if len(parts) != 5 or not all(re.fullmatch(r"[0-9A-Za-z*/,\-]+", t) for t in parts):
        return ""
    return " ".join(parts)


def _cron_expr(cfg: Any) -> str:
    """The schedule of a cron trigger node: its "cron" setting, or the names models use for it."""
    cfg = cfg if isinstance(cfg, dict) else {}
    return normalize_cron(next((cfg.get(k) for k in ("cron", "schedule", "cronExpression", "expression") if cfg.get(k)), ""))


_CRON_NAMES = {**{d: i for i, d in enumerate(("sun", "mon", "tue", "wed", "thu", "fri", "sat"))},
               **{m: i + 1 for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"))}}


def _cron_field_matches(tok: str, val: int, lo: int, hi: int, weekday: bool = False) -> bool:
    """One cron field: *, */n, n, a-b, a-b/n, comma lists of those, and day/month names. Weekday 7 is Sunday too."""
    def num(t: str) -> int:
        t = t.strip().lower()
        n = _CRON_NAMES[t] if t in _CRON_NAMES else int(t)
        return 0 if weekday and n == 7 else n
    for part in tok.split(","):
        rng, _, step_s = part.partition("/")
        step = int(step_s) if step_s else 1
        if step < 1:
            raise ValueError("cron step")
        if rng == "*":
            a, b = lo, hi
        elif "-" in rng:
            a_s, b_s = rng.split("-", 1)
            a, b = num(a_s), num(b_s)
            if weekday and b_s.strip() == "7":
                b = 7
        else:
            a = num(rng)
            b = hi if step_s else a
        if weekday and val == 0 and b == 7 and (7 - a) % step == 0:
            return True
        if a <= val <= b and (val - a) % step == 0:
            return True
    return False


def _cron_matches_now(expr: str, now_dt: _dt.datetime) -> bool:
    parts = normalize_cron(expr).split()
    if len(parts) != 5:
        return False
    checks = [
        (parts[0], now_dt.minute, 0, 59, False),
        (parts[1], now_dt.hour, 0, 23, False),
        (parts[2], now_dt.day, 1, 31, False),
        (parts[3], now_dt.month, 1, 12, False),
        (parts[4], (now_dt.weekday() + 1) % 7, 0, 6, True),
    ]
    try:
        return all(_cron_field_matches(tok, val, lo, hi, wd) for tok, val, lo, hi, wd in checks)
    except (ValueError, KeyError):
        return False


def cron_is_valid(expr: Any) -> bool:
    """Whether each of the five fields can match some time."""
    parts = normalize_cron(expr).split()
    try:
        return len(parts) == 5 and all(any(_cron_field_matches(tok, v, lo, hi, wd) for v in range(lo, hi + 1))
                                       for tok, (lo, hi, wd) in zip(parts, ((0, 59, False), (0, 23, False), (1, 31, False), (1, 12, False), (0, 6, True))))
    except (ValueError, KeyError):
        return False


# Per-trigger memory between scheduler ticks, so a trigger fires once when its condition starts
# (device goes offline, latency crosses the limit, battery drops below the threshold, ...) and not on
# every tick while it lasts. Cron remembers the last minute it checked so no minute is skipped when the
# tick interval is longer than a minute or the loop drifts.
# "handled": for triggers that watch many things (any endpoint, any certificate), those a run was started for and that are still bad.
_TRIG_STATE: dict[str, Any] = {"cronLast": {}, "active": {}, "offlineSince": {}, "seenEvents": {}, "presenceSeen": {}, "waiting": {}, "handled": {}}

# These last for a while: a start that had to wait is dropped when the condition is over before its turn.
_STATE_TRIGGERS = ("trigger_offline", "trigger_latency", "trigger_spot_price", "trigger_ups_battery", "trigger_ssl_expiry", "trigger_rmm_endpoint")

_TRIGGER_FILE = "flow_trigger_state.json"  # the memory above, so that a restart of Z9 does not start flows again
_TRIGGER_SAVED: dict[str, Any] = {"text": "", "at": 0.0}
_CATCH_UP_MIN = 180


def _trigger_state_parts() -> dict[str, Any]:
    now = time.time()
    with _SCHED_LOCK:
        runs = {k: v for k, v in ((k, [ts for ts in v if ts == v[-1] or now - ts < 3600]) for k, v in _SCHED_STATE["runTimestamps"].items()) if v and now - v[-1] < 604800}
        _SCHED_STATE["runTimestamps"] = dict(runs)
    return {**{k: v for k, v in _TRIG_STATE.items() if k != "cronLast"}, "runTimestamps": runs}


def save_trigger_state(data_dir: Path) -> None:
    """Writes the memory when it changed. The minute that schedules were last checked changes all the time: that alone is saved
    every 10 minutes, and a schedule that matched is always saved with its run."""
    parts = _trigger_state_parts()
    text = json.dumps(parts, sort_keys=True)
    if text == _TRIGGER_SAVED["text"] and time.time() - _TRIGGER_SAVED["at"] < 600:
        return
    try:
        write_json(Path(data_dir) / _TRIGGER_FILE, {**parts, "cronLast": {k: v.isoformat() for k, v in _TRIG_STATE["cronLast"].items()}})
        _TRIGGER_SAVED.update(text=text, at=time.time())
    except OSError as exc:
        print(f"[flow scheduler] memory of the triggers not saved: {exc}", flush=True)


def load_trigger_state(data_dir: Path) -> None:
    """After a start. Anything that cannot be read is left out: the flow then starts as if Z9 were new."""
    raw = read_json(Path(data_dir) / _TRIGGER_FILE, {})
    raw = raw if isinstance(raw, dict) else {}

    def _part(name: str, read: Callable[[Any], Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in (raw[name].items() if isinstance(raw.get(name), dict) else ()):
            try:
                out[k] = read(v)
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
        return out

    def _texts(v: Any) -> list[str]:
        if not isinstance(v, list):
            raise ValueError("not a list")
        return [str(x) for x in v]

    _TRIG_STATE["active"] = _part("active", bool)
    _TRIG_STATE["offlineSince"] = _part("offlineSince", float)
    _TRIG_STATE["presenceSeen"] = _part("presenceSeen", str)
    _TRIG_STATE["cronLast"] = _part("cronLast", _dt.datetime.fromisoformat)
    _TRIG_STATE["seenEvents"] = _part("seenEvents", _texts)
    _TRIG_STATE["handled"] = _part("handled", _texts)
    _TRIG_STATE["waiting"] = _part("waiting", lambda v: {nid: (str(r), {str(a): str(b) for a, b in c.items()}) for nid, (r, c) in v.items()})
    with _SCHED_LOCK:
        _SCHED_STATE["runTimestamps"] = _part("runTimestamps", lambda v: [float(x) for x in _texts(v)])


def _forget_removed(flows: list[dict[str, Any]]) -> None:
    keys = {f"{f.get('id') or ''}:{n.get('id') or ''}" for f in flows for n in f.get("nodes") or [] if isinstance(n, dict)}
    fids = {str(f.get("id") or "") for f in flows}
    for part, known in _TRIG_STATE.items():
        for k in [k for k in known if k not in (fids if part == "waiting" else keys)]:
            known.pop(k, None)


def _next_new(key: str, bad: list[Any], name_of: Callable[[Any], str], commit: bool, cache: dict[str, Any]) -> Any:
    """The first one that no run was started for since it went bad, or None. Several at once get their turn one after another."""
    names = {name_of(x) for x in bad}
    handled = [n for n in _TRIG_STATE.setdefault("handled", {}).get(key, []) if n in names]
    if commit:
        _TRIG_STATE["handled"][key] = handled
    new = next((x for x in bad if name_of(x) not in handled), None)
    if new is not None:
        cache.setdefault("started", {})[key] = name_of(new)
    return new


def _edge(key: str, cond: bool, commit: bool) -> bool:
    """True only on the tick where cond turns from False to True."""
    was = bool(_TRIG_STATE["active"].get(key))
    if commit:
        _TRIG_STATE["active"][key] = bool(cond)
    return bool(cond) and not was


def _tcp_rtt_ms(host: str, port: int, timeout: float = 2.0) -> float | None:
    import socket
    t0 = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return (time.monotonic() - t0) * 1000.0
    except OSError:
        return None


def _flow_trigger_reason(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, fid: str, nid: str, nt: str,
                         nc: dict[str, Any], now_dt: "_dt.datetime", commit: bool, cache: dict[str, Any]) -> tuple[str, dict[str, str]]:
    """Return (reason, context) when this trigger node fires now, else ("", {})."""
    key = f"{fid}:{nid}"
    tgt = str(nc.get("target") or "").strip()
    if nt == "trigger_cron":
        expr = _cron_expr(nc)
        cur_min = now_dt.replace(second=0, microsecond=0)
        last = _TRIG_STATE["cronLast"].get(key)
        minutes = [cur_min] if last is None else []
        if last is not None:
            m = max(last + _dt.timedelta(minutes=1), cur_min - _dt.timedelta(minutes=_CATCH_UP_MIN - 1))
            while m <= cur_min:
                minutes.append(m)
                m += _dt.timedelta(minutes=1)
        if commit:
            _TRIG_STATE["cronLast"][key] = cur_min
        hit = next((m for m in minutes if _cron_matches_now(expr, m)), None)
        return (f"Cron matched ({expr} at {hit.strftime('%H:%M')})", {}) if hit else ("", {})
    if nt == "trigger_offline":
        if not tgt:
            return "", {}
        node = next((n for n in (topology.get("nodes") or []) if has_address(n, tgt) or tgt in (str(n.get("id") or ""), str(n.get("label") or ""))), None)
        if node and node.get("mobileDevice"):
            if commit:
                _TRIG_STATE["offlineSince"].pop(key, None)
            return "", {}  # mobile devices away from the premises do not fire offline flows
        off = bool(node) and (node.get("online") is False or str(node.get("status") or "").lower() == "offline")
        if node and not off and node.get("online") is None and not node.get("status"):
            return "", {}  # not checked yet, as after a start: neither gone nor back
        since = _TRIG_STATE["offlineSince"].get(key)
        if off and since is None and commit:
            _TRIG_STATE["offlineSince"][key] = since = time.time()
        if not off and commit:
            _TRIG_STATE["offlineSince"].pop(key, None)
        need = max(0.0, float(nc.get("offlineMin") or 0)) * 60.0
        long_enough = off and since is not None and (time.time() - since) >= need
        ctx = {"node.ip": first_node_ip(node or {}) or tgt, "node.label": str((node or {}).get("label") or tgt)}
        return (f"{ctx['node.label']} offline for {int(need // 60)}+ min", ctx) if _edge(key, long_enough, commit) else ("", {})
    if nt == "trigger_latency":
        if not tgt:
            return "", {}
        limit = float(nc.get("ms") or 150)
        port = int(nc.get("port") or 0)
        rtt = None
        for pt in ([port] if port else [443, 80, 22, 53]):
            rtt = _tcp_rtt_ms(tgt, pt)
            if rtt is not None:
                break
        high = rtt is None or rtt > limit
        ctx = {"node.ip": tgt, "node.label": tgt, "prev.output": "unreachable" if rtt is None else f"{rtt:.0f}"}
        return (f"{tgt} latency {'unreachable' if rtt is None else f'{rtt:.0f} ms'} > {limit:.0f} ms", ctx) if _edge(key, high, commit) else ("", {})
    if nt == "trigger_spot_price":
        try:
            if "spot" not in cache:
                from z9_spot_price import get_spot_price_summary
                cache["spot"] = get_spot_price_summary(saved, topology, data_dir)
            if cache["spot"]["source"] in ("offline_fallback", "disabled", "unavailable") or cache["spot"].get("currentTotalCents") is None:
                return "", {}  # the fixed rate of the settings or a missing hour is not a market price
            cents = float(cache["spot"]["currentTotalCents"])
        except Exception:
            return "", {}  # no price is not a low price
        thresh = float(nc.get("centsKwh") or 25.0)
        return (f"Spot price {cents} >= {thresh} c/kWh", {"spot.cents": str(cents)}) if _edge(key, cents >= thresh, commit) else ("", {})
    if nt == "trigger_ups_battery":
        thresh = float(nc.get("thresholdPct") or 20)
        host = tgt or str(((saved.get("integrations") or {}).get("upsHost")) or "")
        if not host:
            return "", {}
        try:
            from z9_ups import fetch_nut_ups
            ck = f"ups:{host}"
            if ck not in cache:
                cache[ck] = fetch_nut_ups(host, int(nc.get("port") or 3493), str(nc.get("upsName") or "ups"))
            u = cache[ck] or {}
            charge = u.get("chargePct")
            charge = None if charge is None else float(charge)
        except Exception:
            return "", {}
        if charge is None:
            return "", {}  # no answer is not a full battery
        low = charge <= thresh
        return (f"UPS {host} battery {charge:.0f}% <= {thresh:.0f}%", {"node.ip": host, "prev.output": str(charge)}) if _edge(key, low, commit) else ("", {})
    if nt == "trigger_ssl_expiry":
        days = int(nc.get("daysLeft") or 14)
        items = [x for x in (saved.get("trackedDomainsCerts") or []) if isinstance(x, dict)]
        soon = [x for x in items if isinstance(x.get("daysLeft"), (int, float)) and x["daysLeft"] <= days and (not tgt or tgt in str(x.get("target") or ""))]
        new = _next_new(key, soon, lambda x: str(x.get("target") or ""), commit, cache)
        if new is None:
            return "", {}
        ctx = {"node.label": str(new.get("target") or ""), "prev.output": ", ".join(f"{x.get('target')} {x.get('daysLeft')}d" for x in soon[:5])}
        return f"{new.get('target')}: certificate or domain expires in {new.get('daysLeft')} days", ctx
    if nt == "trigger_presence":
        want = str(nc.get("event") or "arrived").lower()
        try:
            if "presence" not in cache:
                from z9_presence import get_presence_dashboard
                cache["presence"] = get_presence_dashboard(saved, topology, data_dir)
            evs = cache["presence"].get("events") or []
        except Exception:
            return "", {}
        seen = _TRIG_STATE["presenceSeen"].get(key)
        sig = lambda e: f"{e.get('date')} {e.get('ts')} {e.get('memberId')} {e.get('event')}"
        new_evs = []
        for e in evs:
            if seen is not None and sig(e) == seen:
                break
            new_evs.append(e)
        if commit and evs:
            _TRIG_STATE["presenceSeen"][key] = sig(evs[0])
        if seen is None:
            return "", {}  # first tick only records where the log stands
        hit = next((e for e in new_evs if str(e.get("event")) == want and (not tgt or tgt.lower() in str(e.get("name") or "").lower())), None)
        return (f"{hit.get('name')} {want}", {"node.label": str(hit.get("name") or "")}) if hit else ("", {})
    if nt == "trigger_rmm_endpoint":
        try:
            if "agents" not in cache:
                from z9_rmm_agent import list_rmm_agents
                cache["agents"] = list_rmm_agents(data_dir).get("agents") or []
        except Exception:
            return "", {}
        aid = str(nc.get("agentId") or "").strip()
        cond = str(nc.get("condition") or "service_down").strip()
        svc = str(nc.get("serviceName") or "").strip().lower()
        if cond in ("agent_offline", "offline") and time.time() - _SCHED_STATE["startedAt"] < 300:
            return "", {}  # Z9 was off itself: endpoints get time to report again
        hits = []
        for ag in cache["agents"]:
            if aid and aid not in (ag.get("agent_id"), ag.get("hostname")):
                continue
            tel = ag.get("telemetry") or {}
            if cond in ("agent_offline", "offline"):
                bad = not ag.get("online")
            elif cond in ("disk_full", "disk_low"):
                bad = any(float(d.get("used_pct") or 0) >= float(nc.get("thresholdPct") or 90) for d in (tel.get("disks") or []) if isinstance(d, dict))
            elif cond in ("cpu_high",):
                bad = float(tel.get("cpu_pct") or 0) >= float(nc.get("thresholdPct") or 90)
            else:
                from z9_rmm_services import service_key
                want = service_key(svc)
                # Watched services are checked every few minutes; the check-in itself lists only some of the stopped ones.
                bad = (any(service_key(x.get("name")) == want and str(x.get("status") or "").lower() != "running" for x in (tel.get("services") or []) if isinstance(x, dict))
                       or any(service_key(x.get("service")) == want for x in (ag.get("watched_services_down") or []) if isinstance(x, dict)))
            if bad:
                hits.append(ag)
        first = _next_new(key, hits, lambda x: str(x.get("agent_id") or x.get("hostname") or ""), commit, cache)
        if first is None:
            return "", {}
        ctx = {"agent.id": str(first.get("agent_id") or ""), "node.label": str(first.get("hostname") or ""), "node.ip": str(first.get("ip") or first.get("lan_ip") or "")}
        what = f"{cond}{': ' + svc if svc and cond == 'service_down' else ''}"
        return f"RMM {what} on {first.get('hostname')}", ctx
    if nt == "trigger_win_event":
        try:
            from z9_rmm_agent import query_agent_events
            res = query_agent_events(data_dir, agent_id=str(nc.get("agentId") or ""), log_name=str(nc.get("logName") or ""),
                                     level=str(nc.get("level") or ""), event_id=str(nc.get("eventId") or ""), q=str(nc.get("contains") or ""), limit=300)
        except Exception:
            return "", {}
        evs = res.get("events") or []
        sigs = [hashlib.sha256(f"{e.get('agent_id')}|{e.get('ts') or e.get('time')}|{e.get('event_id')}|{str(e.get('message') or '')[:60]}".encode()).hexdigest()[:16] for e in evs]
        seen = _TRIG_STATE["seenEvents"].get(key)
        if commit:
            _TRIG_STATE["seenEvents"][key] = list(dict.fromkeys([*sigs, *(seen or [])]))[:1000]
        if seen is None:
            return "", {}  # first tick only learns the events that already exist
        new = [e for e, sg in zip(evs, sigs) if sg not in seen]
        if not new:
            return "", {}
        e0 = new[0]
        return (f"Event {e0.get('event_id')} on {e0.get('hostname')}" + (f" (the newest of {len(new)} new events)" if len(new) > 1 else ""), {"node.label": str(e0.get("hostname") or ""),
                "agent.id": str(e0.get("agent_id") or ""), "prev.output": f"[{e0.get('log')}] Event {e0.get('event_id')} ({e0.get('source')}): {e0.get('message')}"})
    return "", {}


_RUNNING_FLOWS: set[str] = set()
_TICK_LOCK = threading.Lock()
_LATE_ERRORS: list[str] = []


def start_flow_in_background(flow_id: str, run: Callable[[], Any]) -> bool:
    """Runs a flow in a thread of its own, so that a slow one holds up nothing else. False: this flow is still running."""
    with _SCHED_LOCK:
        if flow_id in _RUNNING_FLOWS:
            return False
        _RUNNING_FLOWS.add(flow_id)

    def _go() -> None:
        try:
            run()
        except Exception as exc:
            print(f"[flows] {flow_id}: {exc}", flush=True)
            with _SCHED_LOCK:
                _LATE_ERRORS.append(f"{flow_id}: {exc}")
        finally:
            with _SCHED_LOCK:
                _RUNNING_FLOWS.discard(flow_id)

    threading.Thread(target=_go, name=f"lannoc-flow-{flow_id}", daemon=True).start()
    return True


def _due_flows(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, force_dry: bool, background: bool,
               errors: list[str]) -> list[tuple[str, str, dict[str, tuple[str, dict[str, str]]]]]:
    """(flow, name, {trigger: (reason, context)}) of the flows to start now."""
    cfg = (saved or {}).get("v50Scheduler") or {}
    max_hr = max(1, min(60, int(cfg.get("maxRunsPerHour") or 3)))
    cool_s = max(60, min(86400, int(cfg.get("cooldownSec") or 300)))
    now_dt = _dt.datetime.now()
    commit = not force_dry  # a test run (force_dry) must not move the trigger state on
    cache: dict[str, Any] = {}
    waiting = _TRIG_STATE.setdefault("waiting", {})  # flow -> {trigger: (reason, context)}, held back by the pause between runs
    due = []
    flows = list_flows(saved)
    if commit:
        _forget_removed(flows)
    for fl in flows:
        fid, fname = str(fl.get("id") or ""), str(fl.get("name") or fl.get("id") or "")
        triggers = [(str(n.get("type") or ""), str(n.get("id") or ""), n) for n in fl.get("nodes") or [] if str(n.get("type") or "").startswith("trigger_")]
        if not fl.get("enabled", True):
            if commit:
                waiting.pop(fid, None)
                for _nt, nid, _nd in triggers:  # turned on again, it must not run for the time it was off
                    _TRIG_STATE["cronLast"].pop(f"{fid}:{nid}", None)
            continue
        fired: dict[str, tuple[str, dict[str, str]]] = {}
        held = waiting.get(fid, {})
        for nt, nid, nd in triggers:
            nc = nd.get("cfg") if isinstance(nd.get("cfg"), dict) else {}
            try:
                r, c = _flow_trigger_reason(saved, topology, data_dir, fid, nid, nt, nc, now_dt, commit, cache)
            except Exception as exc:
                errors.append(f"{fname}: {nd.get('label') or nt}: {exc}")
                continue
            if r:
                fired[nid] = (r, c)
            elif nid in held and (nt not in _STATE_TRIGGERS or _TRIG_STATE["active"].get(f"{fid}:{nid}")):
                fired[nid] = held[nid]
        if commit:
            waiting.pop(fid, None)
        if not fired:
            continue
        ok_cb, _cb_msg = check_circuit_breaker(fid, max_per_hour=max_hr, cooldown_sec=cool_s)
        if commit and (not ok_cb or (background and fid in _RUNNING_FLOWS)):
            waiting[fid] = fired
            continue
        if commit:
            record_circuit_run(fid)
            for nid in fired:
                name = cache.get("started", {}).get(f"{fid}:{nid}")
                if name is not None:
                    _TRIG_STATE["handled"].setdefault(f"{fid}:{nid}", []).append(name)
        due.append((fid, fname, fired))
    return due


def evaluate_scheduled_flows(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, force_dry: bool = False,
                             background: bool = False) -> dict[str, Any]:
    """Starts the flows whose trigger fired. background: each in a thread of its own, without waiting for its end."""
    topology = topology or {}
    triggered: list[dict[str, Any]] = []
    errors: list[str] = []
    with _TICK_LOCK:
        due = _due_flows(saved, topology, data_dir, force_dry, background, errors)
        if not force_dry:
            save_trigger_state(data_dir)  # before the flows run: one of them may restart this computer

    def _run(fid: str, fname: str, fired: dict[str, tuple[str, dict[str, str]]]) -> dict[str, Any]:
        reason, tctx = next(iter(fired.values()))
        try:
            res = execute_flow(saved, topology, data_dir, fid, dry_run=force_dry, initial_ctx=dict(tctx, **{"trigger.reason": reason}),
                               start_at=tuple(fired), record=not force_dry)
        except Exception as exc:
            raise RuntimeError(f"{fname}: {exc}") from exc
        ev = {"ts": time.strftime("%H:%M:%S"), "flowId": fid, "flowName": fname, "reason": reason, "dryRun": force_dry, "steps": len(res.get("trace") or [])}
        if not force_dry:
            with _SCHED_LOCK:
                _SCHED_STATE["autoRuns"] += 1
                _SCHED_STATE["lastAutoRun"][fid] = ev["ts"]
                _SCHED_STATE["recentEvents"] = [ev, *_SCHED_STATE["recentEvents"]][:25]
        return ev

    for fid, fname, fired in due:
        if background and not force_dry:
            if start_flow_in_background(fid, lambda fid=fid, fname=fname, fired=fired: _run(fid, fname, fired)):
                triggered.append({"ts": time.strftime("%H:%M:%S"), "flowId": fid, "flowName": fname, "reason": next(iter(fired.values()))[0], "dryRun": False})
            continue
        try:
            triggered.append(_run(fid, fname, fired))
        except Exception as exc:  # the other flows still get their turn
            errors.append(str(exc))

    if not force_dry:
        with _SCHED_LOCK:
            errors += _LATE_ERRORS
            _LATE_ERRORS.clear()
            _SCHED_STATE["ticks"] += 1
            _SCHED_STATE["lastTickAt"] = now_iso()
            _SCHED_STATE["lastError"] = "; ".join(errors)[:300]
    return {"ok": True, "triggered": triggered, "errors": errors, "ticks": _SCHED_STATE["ticks"]}


def start_flow_scheduler(
    data_dir: Path,
    read_settings_fn: Callable[[], dict[str, Any]],
    load_topology_fn: Callable[[], dict[str, Any]],
) -> None:
    with _SCHED_LOCK:
        if _SCHED_STATE["running"]:
            return
        _SCHED_STATE["running"] = True
        _SCHED_STATE["startedAt"] = time.time()
    load_trigger_state(data_dir)
    from z9_modules import is_module_enabled

    def _loop() -> None:
        while True:
            interval = 60
            try:
                saved = read_settings_fn() or {}
                cfg = saved.get("v50Scheduler") or {}
                interval = max(30, min(3600, int(cfg.get("intervalSec") or 60)))
                if cfg.get("enabled") and is_module_enabled(data_dir, "flows"):
                    evaluate_scheduled_flows(saved, load_topology_fn() or {}, data_dir, background=True)
                else:  # switched on again, it must not run what was due meanwhile
                    _TRIG_STATE["cronLast"].clear()
            except Exception as exc:
                print(f"[flow scheduler] {exc}", flush=True)
                with _SCHED_LOCK:
                    _SCHED_STATE["lastError"] = str(exc)[:300]
            time.sleep(interval)

    th = threading.Thread(target=_loop, name="lannoc-flow-scheduler", daemon=True)
    th.start()


def _route_scheduler_status(req: Any) -> None:
    req.send(200, get_scheduler_config(req.settings()))


def _route_scheduler_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, req.update_settings(lambda cur: save_scheduler_config(cur, body)))


def _route_scheduler_evaluate(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, evaluate_scheduled_flows(req.settings(), req.topology(), req.data_dir, force_dry=bool(body.get("dryRun", True)), background=True))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v50/scheduler/status",   _route_scheduler_status,      None),
    ("POST", "/api/v50/scheduler/config",   _route_scheduler_config_post, None),
    ("POST", "/api/v50/scheduler/evaluate", _route_scheduler_evaluate,    None),
]
