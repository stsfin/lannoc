#!/usr/bin/env python3
"""Z9 Control Center Phase 28.3 / 28.4 / 28.5 — Rule-Based Auto-Assignment,
Custom SNMP OID & Sustained-Duration Probes, and Ad-Hoc Quick Jobs with Offline Queueing.
"""
from __future__ import annotations

import json
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

_LOCK = threading.RLock()


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "z9_noc_pro.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _load(data_dir: Path) -> dict[str, Any]:
    p = _store_path(data_dir)
    base: dict[str, Any] = {
        "auto_rules": [],
        "custom_probes": [],
        "quick_jobs": [],
    }
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                base.update(raw)
        except Exception:
            pass
    return base


def _save(data_dir: Path, st: dict[str, Any]) -> None:
    p = _store_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


# ── 28.3 Rule-Based Auto-Assignment & Dynamic Service Templates ──────────────
def save_auto_rule(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:96]
    if not name:
        return {"ok": False, "error": "Rule name is required"}
    raw_conds = body.get("conditions") if isinstance(body.get("conditions"), list) else []
    conds = []
    for c in raw_conds[:10]:
        if not isinstance(c, dict):
            continue
        fld = str(c.get("field") or "os").strip().lower()
        op = str(c.get("op") or "contains").strip().lower()
        val = str(c.get("value") or "").strip()[:120]
        if fld in ("os", "hostname", "software", "service", "ip_prefix", "role") and op in ("contains", "equals", "startswith") and val:
            conds.append({"field": fld, "op": op, "value": val})
    if not conds:
        return {"ok": False, "error": "At least one valid condition is required"}
    rid = str(body.get("id") or "").strip()[:48] or f"ar_{secrets.token_hex(5)}"
    rec = {
        "id": rid,
        "name": name,
        "enabled": bool(body.get("enabled", True)),
        "conditions": conds,
        "target_policy_folder_id": str(body.get("target_policy_folder_id") or "").strip()[:48],
        "add_watched_services": [str(x).strip()[:80] for x in (body.get("add_watched_services") or []) if str(x).strip()][:20],
        "updated_at": _now_iso(),
    }
    with _LOCK:
        st = _load(data_dir)
        items = st.setdefault("auto_rules", [])
        idx = next((i for i, x in enumerate(items) if x.get("id") == rid), -1)
        if idx >= 0:
            items[idx] = rec
        else:
            items.append(rec)
        _save(data_dir, st)
    return {"ok": True, "rule": rec}


def delete_auto_rule(data_dir: Path, rule_id: str) -> dict[str, Any]:
    rid = str(rule_id or "").strip()
    with _LOCK:
        st = _load(data_dir)
        kept = [x for x in st.get("auto_rules", []) if x.get("id") != rid]
        if len(kept) == len(st.get("auto_rules", [])):
            return {"ok": False, "error": "Rule not found"}
        st["auto_rules"] = kept
        _save(data_dir, st)
    return {"ok": True, "deleted": rid}


def _match_condition(agent: dict[str, Any], cond: dict[str, str]) -> bool:
    fld = cond["field"]
    op = cond["op"]
    want = cond["value"].lower()
    # Agent records keep telemetry under "telemetry", the OS version at the top level, the role as "device_role"
    # and installed software under inventory.software; the old keys are still read for older records.
    tel = agent.get("telemetry") if isinstance(agent.get("telemetry"), dict) else (
        agent.get("last_telemetry") if isinstance(agent.get("last_telemetry"), dict) else {})
    inv = agent.get("inventory") if isinstance(agent.get("inventory"), dict) else {}
    haystacks: list[str] = []
    if fld == "os":
        haystacks = [str(agent.get("os") or ""), str(agent.get("os_version") or ""), str(tel.get("os_version") or ""),
                     str(tel.get("os_pretty") or ""), str(inv.get("os_build") or "")]
    elif fld == "hostname":
        haystacks = [str(agent.get("hostname") or "")]
    elif fld == "role":
        haystacks = [str(agent.get("device_role") or agent.get("role") or "")]
    elif fld == "ip_prefix":
        haystacks = [str(agent.get("ip") or agent.get("source_ip") or tel.get("ip") or "")]
    elif fld == "software":
        sw = inv.get("software") or tel.get("software") or agent.get("installed_software") or []
        haystacks = [str(s.get("name") if isinstance(s, dict) else s) for s in sw]
    elif fld == "service":
        svcs = (agent.get("service_inventory") or {}).get("services") or tel.get("services") or []
        haystacks = [str(s.get("name") if isinstance(s, dict) else s) for s in svcs]

    for h in haystacks:
        hl = h.lower()
        if op == "equals" and hl == want:
            return True
        if op == "startswith" and hl.startswith(want):
            return True
        if op == "contains" and want in hl:
            return True
    return False


def evaluate_auto_rules_for_agent(data_dir: Path, agent: dict[str, Any]) -> dict[str, Any]:
    aid = str(agent.get("agent_id") or "").strip()
    if not aid:
        return {"ok": False, "matched_rules": []}
    with _LOCK:
        rules = [r for r in _load(data_dir).get("auto_rules", []) if r.get("enabled", True)]
    matched: list[dict[str, Any]] = []
    assigned_policy = ""
    watched_added: list[str] = []
    for r in rules:
        if all(_match_condition(agent, c) for c in (r.get("conditions") or [])):
            matched.append({"id": r["id"], "name": r["name"]})
            if r.get("target_policy_folder_id"):
                assigned_policy = r["target_policy_folder_id"]
                try:
                    import lannoc_policies as _pol
                    _pol.assign_agent_policy(data_dir, aid, assigned_policy)
                except Exception:
                    pass
            for s in (r.get("add_watched_services") or []):
                if s not in watched_added:
                    watched_added.append(s)
    if watched_added:
        # The rule's services used to be computed and then dropped; add them to the endpoint's own watch list.
        try:
            from lannoc_rmm_agent import _STATE_LOCK, _load_state, _save_state
            with _STATE_LOCK:
                st = _load_state(data_dir)
                ag = (st.get("agents") or {}).get(aid)
                if isinstance(ag, dict):
                    cur = [str(x) for x in (ag.get("watched_services") or [])]
                    new = cur + [s for s in watched_added if s.lower() not in {c.lower() for c in cur}]
                    if new != cur:
                        ag["watched_services"] = new[:200]
                        _save_state(data_dir, st)
        except Exception:
            pass
    return {"ok": True, "agent_id": aid, "matched_rules": matched, "assigned_policy": assigned_policy, "watched_services": watched_added}


# ── 28.4 Custom SNMP OID & Sustained-Duration Monitoring Probes ──────────────
def save_custom_probe(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:96]
    host = str(body.get("host") or "").strip()[:120]
    if not name or not host:
        return {"ok": False, "error": "Probe name and host are required"}
    kind = str(body.get("kind") or "snmp_oid").strip().lower()
    if kind not in ("snmp_oid", "tcp", "http", "metric"):
        kind = "snmp_oid"
    comp = str(body.get("comparator") or "gt").strip().lower()
    if comp not in ("gt", "lt"):
        comp = "gt"
    try:
        warn_t = float(body.get("warn_threshold") if body.get("warn_threshold") is not None else 80.0)
        crit_t = float(body.get("crit_threshold") if body.get("crit_threshold") is not None else 95.0)
        sustained = max(1, min(1440, int(body.get("sustained_min") or 5)))
    except (TypeError, ValueError):
        return {"ok": False, "error": "Invalid threshold or sustained_min"}
    pid = str(body.get("id") or "").strip()[:48] or f"cp_{secrets.token_hex(5)}"
    rec = {
        "id": pid,
        "name": name,
        "host": host,
        "kind": kind,
        "oid": str(body.get("oid") or "").strip()[:120],
        "community": str(body.get("community") or "public").strip()[:64],
        "comparator": comp,
        "warn_threshold": warn_t,
        "crit_threshold": crit_t,
        "sustained_min": sustained,
        "state": "ok",
        "last_value": None,
        "breach_started_epoch": 0.0,
        "last_checked_at": "",
    }
    with _LOCK:
        st = _load(data_dir)
        items = st.setdefault("custom_probes", [])
        idx = next((i for i, x in enumerate(items) if x.get("id") == pid), -1)
        if idx >= 0:
            prev = items[idx]
            rec["state"] = prev.get("state", "ok")
            rec["breach_started_epoch"] = float(prev.get("breach_started_epoch") or 0.0)
            items[idx] = rec
        else:
            items.append(rec)
        _save(data_dir, st)
    return {"ok": True, "probe": rec}


def delete_custom_probe(data_dir: Path, probe_id: str) -> dict[str, Any]:
    pid = str(probe_id or "").strip()
    with _LOCK:
        st = _load(data_dir)
        kept = [x for x in st.get("custom_probes", []) if x.get("id") != pid]
        if len(kept) == len(st.get("custom_probes", [])):
            return {"ok": False, "error": "Probe not found"}
        st["custom_probes"] = kept
        _save(data_dir, st)
    _close_probe_tickets(data_dir, pid, "Probe deleted")
    return {"ok": True, "deleted": pid}


def evaluate_sustained_probe(data_dir: Path, probe_id: str, value: float | None, now_epoch: float | None = None) -> dict[str, Any]:
    """Evaluate a probe reading with sustained-duration anti-flapping window.

    value None means the probe got no answer (host down, port closed, no SNMP reply): that counts as critical.
    A probe that has passed a threshold for its sustained minutes opens a PSA ticket, which closes once it is OK.
    """
    now = float(now_epoch if now_epoch is not None else time.time())
    with _LOCK:
        st = _load(data_dir)
        p = next((x for x in st.get("custom_probes", []) if x.get("id") == probe_id), None)
        if not p:
            return {"ok": False, "error": "Probe not found"}
        prev_state = str(p.get("state") or "ok")
        comp = p.get("comparator", "gt")
        w_t = float(p.get("warn_threshold", 80.0))
        c_t = float(p.get("crit_threshold", 95.0))
        if value is None:
            v = None
            is_crit, is_warn = True, False
        else:
            v = float(value)
            is_crit = (v >= c_t) if comp == "gt" else (v <= c_t)
            is_warn = (v >= w_t) if comp == "gt" else (v <= w_t)
        p["last_value"] = v
        p["unreachable"] = v is None
        p["last_checked_at"] = _now_iso()

        if not is_warn and not is_crit:
            p["breach_started_epoch"] = 0.0
            p["state"] = "ok"
        else:
            if not p.get("breach_started_epoch"):
                p["breach_started_epoch"] = now
            elapsed_min = (now - float(p["breach_started_epoch"])) / 60.0
            if elapsed_min >= float(p.get("sustained_min") or 5):
                p["state"] = "critical" if is_crit else "warning"
            else:
                p["state"] = "pending_breach"
        _save(data_dir, st)
        out = dict(p)
    if out["state"] != prev_state:
        _probe_alert_transition(data_dir, out, prev_state)
    return {"ok": True, "probe": out, "prev_state": prev_state}


def _fmt_probe_value(v: Any) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return ""
    return str(int(f)) if f == int(f) else f"{f:.2f}".rstrip("0").rstrip(".")


def _close_probe_tickets(data_dir: Path, probe_id: str, reason: str) -> None:
    try:
        import lannoc_psa_ext as _psa
        for st_name in ("warning", "critical"):
            _psa.resolve_alert_autoclose(data_dir, f"probe:{probe_id}:{st_name}", reason=reason)
    except Exception:
        pass


def _probe_alert_transition(data_dir: Path, probe: dict[str, Any], prev_state: str) -> None:
    """Open a deduplicated PSA ticket when a probe turns warning / critical; close it when the probe is OK again."""
    pid = str(probe.get("id") or "")
    new = str(probe.get("state") or "ok")
    if new == "ok":
        if prev_state in ("warning", "critical", "pending_breach"):
            _close_probe_tickets(data_dir, pid, "Probe back to OK")
        return
    if new not in ("warning", "critical"):
        return
    try:
        import lannoc_psa_ext as _psa
        other = "warning" if new == "critical" else "critical"
        _psa.resolve_alert_autoclose(data_dir, f"probe:{pid}:{other}", reason=f"Probe is now {new}")
        name = str(probe.get("name") or pid)
        if probe.get("unreachable"):
            key, params = "v88ProbeAlertDown", {"name": name, "host": str(probe.get("host") or "")}
            title = f"Probe {params['name']} got no answer from {params['host']}"
        else:
            params = {"name": name, "value": _fmt_probe_value(probe.get("last_value"))}
            key = "v88ProbeAlertCrit" if new == "critical" else "v88ProbeAlertWarn"
            title = f"Probe {name} passed its {new} threshold ({params['value']})"
        _psa.ingest_alert_dedup(data_dir, f"probe:{pid}:{new}", title, "critical" if new == "critical" else "normal",
                                i18n={"title_key": key, "title_params": params})
    except Exception:
        pass


def _ber_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    out = bytearray()
    while n > 0:
        out.append(n & 0xFF)
        n >>= 8
    out.reverse()
    return bytes([0x80 | len(out)]) + bytes(out)


def _ber_tlv(tag: int, val: bytes) -> bytes:
    return bytes([tag]) + _ber_len(len(val)) + val


def _encode_oid(oid_str: str) -> bytes:
    parts = [int(p) for p in oid_str.strip().lstrip(".").split(".") if p.strip()]
    if len(parts) < 2:
        raise ValueError("Invalid OID")
    out = bytearray([40 * parts[0] + parts[1]])
    for p in parts[2:]:
        if p == 0:
            out.append(0)
            continue
        chunks = []
        while p > 0:
            chunks.append(p & 0x7F)
            p >>= 7
        chunks.reverse()
        for i, c in enumerate(chunks):
            out.append(c | (0x80 if i < len(chunks) - 1 else 0))
    return _ber_tlv(0x06, bytes(out))


def _decode_snmp_numeric_response(pkt: bytes) -> float | None:
    """Extract the first numeric varbind value (INTEGER/Counter32/Gauge32/TimeTicks/Counter64) from SNMPv2c response."""
    def _read_len(buf: bytes, idx: int) -> tuple[int, int]:
        b = buf[idx]
        idx += 1
        if b < 0x80:
            return b, idx
        nbytes = b & 0x7F
        val = int.from_bytes(buf[idx:idx + nbytes], "big")
        return val, idx + nbytes

    try:
        # Walk SEQUENCE -> version, community, GetResponse-PDU -> reqId, errStat, errIdx, varbindList -> varbind -> (oid, val)
        idx = 0
        if pkt[idx] != 0x30:
            return None
        _, idx = _read_len(pkt, idx + 1)
        # skip version (0x02) + community (0x04)
        for _ in range(2):
            l, idx = _read_len(pkt, idx + 1)
            idx += l
        # PDU (0xA2 = GetResponse)
        if pkt[idx] != 0xA2:
            return None
        _, idx = _read_len(pkt, idx + 1)
        # skip request-id, error-status, error-index
        for _ in range(3):
            l, idx = _read_len(pkt, idx + 1)
            idx += l
        # varbind list (0x30) -> first varbind (0x30)
        for _ in range(2):
            if pkt[idx] != 0x30:
                return None
            _, idx = _read_len(pkt, idx + 1)
        # skip OID (0x06)
        if pkt[idx] != 0x06:
            return None
        l, idx = _read_len(pkt, idx + 1)
        idx += l
        vtag = pkt[idx]
        vl, idx = _read_len(pkt, idx + 1)
        vbytes = pkt[idx:idx + vl]
        if vtag == 0x02:  # INTEGER (signed)
            return float(int.from_bytes(vbytes, "big", signed=True))
        if vtag in (0x41, 0x42, 0x43, 0x46):  # Counter32, Gauge32, TimeTicks, Counter64
            return float(int.from_bytes(vbytes, "big", signed=False))
        if vtag == 0x04:  # OCTET STRING numeric fallback
            return float(vbytes.decode("ascii", errors="ignore").strip())
    except Exception:
        return None
    return None


def _snmpv2c_get_numeric(host: str, community: str, oid: str, port: int = 161, timeout: float = 2.0) -> float | None:
    """Zero-dependency SNMPv2c UDP GetRequest returning a numeric value or None."""
    import socket
    req_id = int(time.time() * 1000) & 0x7FFF_FFFF
    varbind = _ber_tlv(0x30, _encode_oid(oid) + _ber_tlv(0x05, b""))
    vblist = _ber_tlv(0x30, varbind)
    pdu = _ber_tlv(
        0xA0,
        _ber_tlv(0x02, req_id.to_bytes(4, "big"))
        + _ber_tlv(0x02, b"\x00")
        + _ber_tlv(0x02, b"\x00")
        + vblist,
    )
    msg = _ber_tlv(0x30, _ber_tlv(0x02, b"\x01") + _ber_tlv(0x04, community.encode("utf-8")) + pdu)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(msg, (host, port))
        data, _ = sock.recvfrom(4096)
        return _decode_snmp_numeric_response(data)
    except Exception:
        return None
    finally:
        sock.close()


def _probe_tcp_ms(host: str, timeout: float = 2.0) -> float | None:
    import socket
    h = host.strip()
    port = 80
    if ":" in h and not h.startswith("["):
        h, p_str = h.rsplit(":", 1)
        try:
            port = int(p_str)
        except ValueError:
            port = 80
    t0 = time.perf_counter()
    try:
        with socket.create_connection((h, port), timeout=timeout):
            return round((time.perf_counter() - t0) * 1000.0, 2)
    except Exception:
        return None


def _probe_http_ms(url_or_host: str, timeout: float = 3.0) -> float | None:
    import urllib.request
    u = url_or_host.strip()
    if not u.startswith(("http://", "https://")):
        u = "http://" + u
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "Z9-Probe/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status < 500:
                return round((time.perf_counter() - t0) * 1000.0, 2)
    except Exception:
        return None
    return None


def poll_all_custom_probes(
    data_dir: Path,
    snmp_fn: Callable[[str, str, str], float | None] | None = None,
    tcp_fn: Callable[[str], float | None] | None = None,
    http_fn: Callable[[str], float | None] | None = None,
    now_epoch: float | None = None,
) -> dict[str, Any]:
    """Phase 30.1: Actively poll all configured Custom SNMP OID / TCP / HTTP probes."""
    with _LOCK:
        probes = list(_load(data_dir).get("custom_probes", []))
    polled = 0
    updated: list[dict[str, Any]] = []
    for p in probes:
        kind = str(p.get("kind") or "snmp_oid").lower()
        host = str(p.get("host") or "").strip()
        if not host:
            continue
        val: float | None = None
        if kind == "snmp_oid" and p.get("oid"):
            fn = snmp_fn or (lambda h, c, o: _snmpv2c_get_numeric(h, c, o))
            val = fn(host, str(p.get("community") or "public"), str(p.get("oid")))
        elif kind == "tcp":
            fn_t = tcp_fn or _probe_tcp_ms
            val = fn_t(host)
        elif kind == "http":
            fn_h = http_fn or _probe_http_ms
            val = fn_h(host)
        else:
            continue
        polled += 1
        res = evaluate_sustained_probe(data_dir, str(p["id"]), val, now_epoch=now_epoch)
        if res.get("ok"):
            updated.append(res["probe"])
    return {"ok": True, "polled": polled, "updated": len(updated), "probes": updated}


# ── 28.5 Ad-Hoc Quick Jobs with Offline Queueing & Live Status Matrix ────────
# A command id whose command has left the RMM command history can no longer be followed.
_UNTRACKABLE_AFTER_SEC = 24 * 3600


def _dispatched_cmd_id(res: dict[str, Any]) -> str:
    """dispatch_signed_command returns {"ok": True, "command": {"cmd_id": ...}}."""
    cmd = res.get("command") if isinstance(res.get("command"), dict) else {}
    return str(cmd.get("cmd_id") or res.get("cmd_id") or res.get("command_id") or "")


def _iso_age_sec(ts: str) -> float:
    try:
        return time.time() - datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return 0.0


def sync_quick_job_results(
    data_dir: Path,
    command_lookup: Callable[[list[str]], dict[str, dict[str, Any]]],
) -> int:
    """Move `running` Quick Job targets to succeeded/failed from their RMM command's result."""
    changed = 0
    with _LOCK:
        st = _load(data_dir)
        running = [
            t for job in st.get("quick_jobs", []) for t in (job.get("targets") or {}).values()
            if t.get("status") == "running" and t.get("command_id")
        ]
        if not running:
            return 0
        found = command_lookup([t["command_id"] for t in running]) or {}
        for t in running:
            c = found.get(t["command_id"])
            if c is None:
                if _iso_age_sec(t.get("updated_at") or "") > _UNTRACKABLE_AFTER_SEC:
                    t.update(status="failed", error="Command result is no longer in the command history", updated_at=_now_iso())
                    changed += 1
                continue
            cst = str(c.get("status") or "")
            if cst == "completed":
                t.update(status="succeeded", exit_code=c.get("exit_code"), updated_at=_now_iso())
            elif cst in ("failed", "timed_out", "cancelled"):
                t.update(status="failed", exit_code=c.get("exit_code"), error=cst, updated_at=_now_iso())
            else:
                continue
            changed += 1
        if changed:
            _save(data_dir, st)
    return changed


def create_quick_job(
    data_dir: Path,
    name: str,
    script: str,
    shell: str,
    target_agent_ids: list[str],
    agents_by_id: dict[str, dict[str, Any]],
    queue_offline: bool = True,
    dispatch_fn: Callable[[str, str, str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    nm = str(name or "").strip()[:96]
    scr = str(script or "").strip()
    if not nm or not scr or not target_agent_ids:
        return {"ok": False, "error": "name, script, and target_agent_ids are required"}
    sh = shell if shell in ("powershell", "bash", "sh") else "bash"
    jid = f"qj_{secrets.token_hex(5)}"
    targets: dict[str, dict[str, Any]] = {}
    for aid in target_agent_ids[:200]:
        ag = agents_by_id.get(aid) or {}
        hn = str(ag.get("hostname") or aid)
        online = bool(ag.get("online"))
        if online:
            cmd_id = ""
            st_val = "running"
            if dispatch_fn:
                res = dispatch_fn(aid, scr, sh)
                if not res.get("ok"):
                    st_val = "failed"
                else:
                    cmd_id = _dispatched_cmd_id(res)
            targets[aid] = {"agent_id": aid, "hostname": hn, "status": st_val, "command_id": cmd_id, "updated_at": _now_iso()}
        elif queue_offline:
            targets[aid] = {"agent_id": aid, "hostname": hn, "status": "queued_offline", "command_id": "", "updated_at": _now_iso()}
        else:
            targets[aid] = {"agent_id": aid, "hostname": hn, "status": "skipped_offline", "command_id": "", "updated_at": _now_iso()}
    rec = {
        "id": jid,
        "name": nm,
        "shell": sh,
        "script": scr[:20000],
        "queue_offline": bool(queue_offline),
        "created_at": _now_iso(),
        "targets": targets,
    }
    with _LOCK:
        st = _load(data_dir)
        st.setdefault("quick_jobs", []).insert(0, rec)
        st["quick_jobs"] = st["quick_jobs"][:100]
        _save(data_dir, st)
    return {"ok": True, "job": _summarize_job(rec)}


def flush_offline_quick_jobs(
    data_dir: Path,
    agent_id: str,
    dispatch_fn: Callable[[str, str, str], dict[str, Any]] | None = None,
) -> int:
    """Automatically dispatch any `queued_offline` Quick Jobs when an offline laptop checks in."""
    flushed = 0
    with _LOCK:
        st = _load(data_dir)
        for job in st.get("quick_jobs", []):
            tgt = (job.get("targets") or {}).get(agent_id)
            if tgt and tgt.get("status") == "queued_offline":
                st_val = "running"
                cmd_id = ""
                if dispatch_fn:
                    res = dispatch_fn(agent_id, job["script"], job["shell"])
                    if not res.get("ok"):
                        st_val = "failed"
                    else:
                        cmd_id = _dispatched_cmd_id(res)
                tgt["status"] = st_val
                tgt["command_id"] = cmd_id
                tgt["updated_at"] = _now_iso()
                flushed += 1
        if flushed:
            _save(data_dir, st)
    return flushed


def _summarize_job(job: dict[str, Any]) -> dict[str, Any]:
    tgts = list((job.get("targets") or {}).values())
    counts = {
        "total": len(tgts),
        "succeeded": sum(1 for x in tgts if x.get("status") == "succeeded"),
        "running": sum(1 for x in tgts if x.get("status") == "running"),
        "failed": sum(1 for x in tgts if x.get("status") == "failed"),
        "queued_offline": sum(1 for x in tgts if x.get("status") == "queued_offline"),
    }
    return {**job, "counts": counts}


def get_noc_pro_summary(
    data_dir: Path,
    command_lookup: Callable[[list[str]], dict[str, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    if command_lookup:
        sync_quick_job_results(data_dir, command_lookup)
    with _LOCK:
        st = _load(data_dir)
    return {
        "ok": True,
        "auto_rules": st.get("auto_rules", []),
        "custom_probes": st.get("custom_probes", []),
        "quick_jobs": [_summarize_job(j) for j in st.get("quick_jobs", [])[:30]],
    }


# ---------------------------------------------------------------------------
# API routes (served by modules/core/lannoc_router.py)
# ---------------------------------------------------------------------------

def _agents(req: Any) -> list[dict[str, Any]]:
    from lannoc_rmm_agent import list_rmm_agents
    return list_rmm_agents(req.data_dir).get("agents") or []


def _route_pro_summary(req: Any) -> None:
    from lannoc_rmm_agent import get_command_statuses
    from lannoc_rmm_endpoint_tools import scoped_agent_ids
    res, ids = get_noc_pro_summary(req.data_dir, command_lookup=lambda ids: get_command_statuses(req.data_dir, ids)), scoped_agent_ids(req)
    if ids is not None:  # a role limited to some customers
        res["quick_jobs"] = [j for j in res["quick_jobs"] if set(j.get("targets") or {}) <= ids]
    req.send(200, res)


def _for_everybody(req: Any) -> bool:
    """Rules and probes work for every customer: a role limited to some of them cannot change these."""
    from lannoc_rmm_scope_gate import own_customers_only
    return own_customers_only(req, "")


def _route_rules_save(req: Any) -> None:
    if not _for_everybody(req):
        return
    req.send_result(save_auto_rule(req.data_dir, req.body()))


def _route_rules_delete(req: Any) -> None:
    if not _for_everybody(req):
        return
    req.send_result(delete_auto_rule(req.data_dir, str(req.body().get("id") or "")), 404)


def _route_rules_evaluate(req: Any) -> None:
    results = [evaluate_auto_rules_for_agent(req.data_dir, a) for a in _agents(req)]
    req.send(200, {"ok": True, "evaluated": len(results), "matched": sum(1 for r in results if r.get("matched_rules"))})


def _route_probes_save(req: Any) -> None:
    if not _for_everybody(req):
        return
    req.send_result(save_custom_probe(req.data_dir, req.body()))


def _route_probes_delete(req: Any) -> None:
    if not _for_everybody(req):
        return
    req.send_result(delete_custom_probe(req.data_dir, str(req.body().get("id") or "")), 404)


def _route_quick_jobs_create(req: Any) -> None:
    from lannoc_rmm_agent import dispatch_signed_command
    from lannoc_rmm_endpoint_tools import allowed, confirmed_actor
    body = req.body()
    targets = [str(a) for a in body["target_agent_ids"]] if isinstance(body.get("target_agent_ids"), list) else []
    if not allowed(req, "rmm_scripting", targets) or not (who := confirmed_actor(req, body)):  # runs a script, like the terminal
        return
    ags = {a.get("agent_id"): a for a in _agents(req) if a.get("agent_id")}
    res = create_quick_job(
        req.data_dir,
        str(body.get("name") or ""),
        str(body.get("script") or ""),
        str(body.get("shell") or "bash"),
        targets,
        ags,
        queue_offline=bool(body.get("queue_offline", True)),
        dispatch_fn=lambda a_id, scr, sh: dispatch_signed_command(req.data_dir, a_id, scr, shell=sh, script_name=f"[QuickJob] {body.get('name','')}", timeout_sec=60, actor=who),
    )
    req.send_result(res)


def _route_poll_custom_probes(req: Any) -> None:
    req.send(200, poll_all_custom_probes(req.data_dir))


ROUTES = [
    ("GET",  "/api/v56/noc/pro-summary",       _route_pro_summary,       "rmm"),
    ("POST", "/api/v56/noc/rules/save",        _route_rules_save,        "rmm"),
    ("POST", "/api/v56/noc/rules/delete",      _route_rules_delete,      "rmm"),
    ("POST", "/api/v56/noc/rules/evaluate",    _route_rules_evaluate,    "rmm"),
    ("POST", "/api/v56/noc/probes/save",       _route_probes_save,       "rmm"),
    ("POST", "/api/v56/noc/probes/delete",     _route_probes_delete,     "rmm"),
    ("POST", "/api/v56/noc/quick-jobs/create", _route_quick_jobs_create, "rmm"),
    ("POST", "/api/v81/noc-pro/probes/poll-now", _route_poll_custom_probes, None),
]
