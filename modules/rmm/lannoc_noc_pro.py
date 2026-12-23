#!/usr/bin/env python3
"""Rules, probes and Quick Jobs of the RMM (/api/v56/noc/*).

Rules give endpoints a policy folder and services to watch, when they check in. Probes read an SNMP value or the answer
time of a port or web page every minute and open a ticket. Quick Jobs run one script on several endpoints; an endpoint
that is offline runs it at its next check-in.
"""
from __future__ import annotations

import math
import re
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError, read_json, to_float, write_json

_LOCK = threading.RLock()


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "z9_noc_pro.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _load(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_store_path(data_dir), {})
    return {"auto_rules": [], "custom_probes": [], "quick_jobs": [], "rule_given": {}, **(raw if isinstance(raw, dict) else {})}


def _save(data_dir: Path, st: dict[str, Any]) -> None:
    write_json(_store_path(data_dir), st)


# ── 28.3 Rule-Based Auto-Assignment & Dynamic Service Templates ──────────────
def save_auto_rule(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:96]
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
    folder = str(body.get("target_policy_folder_id") or "").strip()[:48]
    services = [str(x).strip()[:80] for x in (body.get("add_watched_services") or []) if str(x).strip()][:20]
    if not name or not conds or not (folder or services):
        return KeyedError("v89RuleNeeds", "Enter a name, a value and a policy folder or services to watch.").refusal()
    if folder:
        import lannoc_policies as _pol
        if not any(f.get("id") == folder for f in _pol.list_policies(data_dir)["folders"]):
            return KeyedError("v84ErrPolicyNotFound", "Policy folder not found.").refusal()
    rid = str(body.get("id") or "").strip()[:48] or f"ar_{secrets.token_hex(5)}"
    rec = {
        "id": rid,
        "name": name,
        "enabled": bool(body.get("enabled", True)),
        "conditions": conds,
        "target_policy_folder_id": folder,
        "add_watched_services": services,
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
    _RULES_CHECKED.clear()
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

    if fld == "ip_prefix":  # "10.1" is no part of 110.1.0.5
        op = "startswith"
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
    """Gives the endpoint what the rules say. The last matching rule names the policy folder. A folder somebody gave the
    endpoint by hand stays, and a service somebody took off its watch list does not come back."""
    aid = str(agent.get("agent_id") or "").strip()
    if not aid:
        return {"ok": False, "matched_rules": []}
    import lannoc_policies as _pol
    from lannoc_rmm_agent import _STATE_LOCK, _load_state, _save_state
    with _LOCK:
        st = _load(data_dir)
        matched = [r for r in st["auto_rules"] if r.get("enabled", True) and all(_match_condition(agent, c) for c in r.get("conditions") or [])]
        services = list(dict.fromkeys(s for r in matched for s in r.get("add_watched_services") or []))
        folder = next((r["target_policy_folder_id"] for r in reversed(matched) if r.get("target_policy_folder_id")), "")
        given = dict(st["rule_given"].get(aid) or {})
        now_in = str(_pol._load(data_dir)["agent_assignments"].get(aid) or "")
        if folder and folder != now_in and now_in in ("", given.get("folder")):
            if _pol.assign_agent_policy(data_dir, aid, folder).get("ok"):
                now_in = folder
        if folder and now_in == folder:
            given["folder"] = folder
        new = [s for s in services if s not in (given.get("services") or [])]
        if new:
            with _STATE_LOCK:
                state = _load_state(data_dir)
                ag = (state.get("agents") or {}).get(aid)
                if isinstance(ag, dict):
                    cur = [str(x) for x in ag.get("watched_services") or []]
                    ag["watched_services"] = (cur + [s for s in new if s.lower() not in {c.lower() for c in cur}])[:200]
                    _save_state(data_dir, state)
            given["services"] = [*(given.get("services") or []), *new]
        if given != (st["rule_given"].get(aid) or {}):
            st["rule_given"][aid] = given
            _save(data_dir, st)
    return {"ok": True, "agent_id": aid, "matched_rules": [{"id": r["id"], "name": r["name"]} for r in matched],
            "assigned_policy": now_in if folder else "", "watched_services": services}


_RULES_EVERY_SEC = 300
_RULES_CHECKED: dict[tuple[str, str], float] = {}


def apply_rules_at_check_in(data_dir: Path, agent: dict[str, Any]) -> None:
    """The rules for an endpoint that just checked in, at most every five minutes."""
    key, now = (str(data_dir), str(agent.get("agent_id") or "")), time.time()
    if now - _RULES_CHECKED.get(key, 0.0) < _RULES_EVERY_SEC:
        return
    _RULES_CHECKED[key] = now
    with _LOCK:
        any_rule = bool(_load(data_dir)["auto_rules"])
    if any_rule:
        evaluate_auto_rules_for_agent(data_dir, agent)


# ── 28.4 Custom SNMP OID & Sustained-Duration Monitoring Probes ──────────────
def save_custom_probe(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:96]
    host = str(body.get("host") or "").strip()[:240]
    kind = str(body.get("kind") or "snmp_oid").strip().lower()
    if kind == "tcp" and body.get("port") and _host_port(host) is None:
        host = f"[{host}]:{body['port']}" if ":" in host else f"{host}:{body['port']}"
    if (not name or not host or re.search(r"\s", host) or kind not in ("snmp_oid", "tcp", "http")
            or (kind == "tcp" and _host_port(host) is None)):
        return KeyedError("v89ProbeHost", "Enter a name and an address. A TCP probe needs the port too: host:port.").refusal()
    oid = str(body.get("oid") or "").strip().lstrip(".")[:120]
    if kind == "snmp_oid" and not re.fullmatch(r"[0-2](\.\d{1,10}){2,}", oid):
        return KeyedError("v89ProbeOid", "Enter an SNMP OID in numbers, for example 1.3.6.1.2.1.1.3.0.").refusal()
    comp = str(body.get("comparator") or "gt").strip().lower()
    if comp not in ("gt", "lt"):
        comp = "gt"
    limits = [to_float(body.get(k)) for k in ("warn_threshold", "crit_threshold")]  # none: only a missing answer counts
    minutes = to_float(body.get("sustained_min") or 5)
    if minutes is None or any(v is None and body.get(k) not in (None, "") for v, k in zip(limits, ("warn_threshold", "crit_threshold"))):
        return KeyedError("errNotANumber", "A number in the request is not valid.").refusal()
    pid = str(body.get("id") or "").strip()[:48] or f"cp_{secrets.token_hex(5)}"
    rec = {
        "id": pid,
        "name": name,
        "host": host,
        "kind": kind,
        "oid": oid,
        "community": str(body.get("community") or "").strip()[:64],
        "comparator": comp,
        "warn_threshold": limits[0],
        "crit_threshold": limits[1],
        "sustained_min": max(1, min(1440, int(minutes))),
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
            rec["community"] = rec["community"] or str(prev.get("community") or "")
            items[idx] = rec
        else:
            items.append(rec)
        _save(data_dir, st)
    return {"ok": True, "probe": _probe_shown(rec)}


def _probe_shown(probe: dict[str, Any]) -> dict[str, Any]:
    """Without the SNMP community, which is a password."""
    return {k: v for k, v in probe.items() if k != "community"}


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

    value None means the probe got no answer (host down, port closed, no SNMP reply) and NaN an answer without a
    number: both count as critical, with their own text.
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
        w_t, c_t = to_float(p.get("warn_threshold")), to_float(p.get("crit_threshold"))
        if value is None or math.isnan(float(value)):
            v = None
            is_crit, is_warn = True, False
        else:
            v = float(value)
            is_crit, is_warn = (lim is not None and ((v >= lim) if comp == "gt" else (v <= lim)) for lim in (c_t, w_t))
        p["last_value"] = v
        p["unreachable"] = value is None
        p["no_number"] = v is None and value is not None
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
        elif probe.get("no_number"):
            key, params = "v90ProbeAlertNoNum", {"name": name, "host": str(probe.get("host") or "")}
            title = f"Probe {name}: {params['host']} answered, but the OID gives no number"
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
    """The number an OID holds. None: no answer. NaN: the device answered, but with no number (unknown OID, text)."""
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
        value = _decode_snmp_numeric_response(data)
        return math.nan if value is None else value
    except Exception:
        return None
    finally:
        sock.close()


def _host_port(text: str) -> tuple[str, int] | None:
    """host:port, 192.0.2.1:22 or [2001:db8::1]:443."""
    m = re.fullmatch(r"(?:\[([0-9A-Fa-f:.]+)\]|([^:\s/\[\]]+)):(\d{1,5})", text.strip())
    return (m[1] or m[2], int(m[3])) if m and 1 <= int(m[3]) <= 65535 else None


def _probe_tcp_ms(host: str, timeout: float = 2.0) -> float | None:
    import socket
    where = _host_port(host) or (host.strip(), 80)  # probes saved before the port was asked for
    t0 = time.perf_counter()
    try:
        with socket.create_connection(where, timeout=timeout):
            return round((time.perf_counter() - t0) * 1000.0, 2)
    except (OSError, ValueError):
        return None


def _probe_http_ms(url_or_host: str, timeout: float = 5.0) -> float | None:
    """Answer time of a web page. Any answer below 500 counts: a sign-in page (401) is up too. The certificate is not
    checked, because nothing secret is sent and most devices at home have their own."""
    import urllib.error
    import urllib.request
    from lannoc_common import make_ssl_ctx
    u = url_or_host.strip()
    if not u.lower().startswith(("http://", "https://")):
        u = "http://" + u
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Z9-Probe/1.0"}), timeout=timeout, context=make_ssl_ctx(True)):
            pass
    except urllib.error.HTTPError as exc:
        exc.close()
        if exc.code >= 500:
            return None
    except Exception:
        return None
    return round((time.perf_counter() - t0) * 1000.0, 2)


def _read_probe(p: dict[str, Any], snmp_fn: Any, tcp_fn: Any, http_fn: Any) -> float | None:
    host, kind = str(p.get("host") or "").strip(), str(p.get("kind") or "snmp_oid").lower()
    try:
        if kind == "tcp":
            return (tcp_fn or _probe_tcp_ms)(host)
        if kind == "http":
            return (http_fn or _probe_http_ms)(host)
        return (snmp_fn or _snmpv2c_get_numeric)(host, str(p.get("community") or "public"), str(p.get("oid") or ""))
    except Exception:  # one odd probe must not stop the others
        return None


def poll_all_custom_probes(
    data_dir: Path,
    snmp_fn: Callable[[str, str, str], float | None] | None = None,
    tcp_fn: Callable[[str], float | None] | None = None,
    http_fn: Callable[[str], float | None] | None = None,
    now_epoch: float | None = None,
) -> dict[str, Any]:
    """Reads every probe, several at a time: one that does not answer takes seconds."""
    with _LOCK:
        probes = [p for p in _load(data_dir)["custom_probes"] if p.get("id") and str(p.get("host") or "").strip()]
    updated: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=16) as pool:
        for p, val in zip(probes, pool.map(lambda x: _read_probe(x, snmp_fn, tcp_fn, http_fn), probes)):
            res = evaluate_sustained_probe(data_dir, str(p["id"]), val, now_epoch=now_epoch)
            if res.get("ok"):
                updated.append(_probe_shown(res["probe"]))
    return {"ok": True, "polled": len(probes), "updated": len(updated), "probes": updated}


_POLL_EVERY_SEC = 60
_last_poll = 0.0


def poll_probes_if_due(data_dir: Path) -> None:
    global _last_poll
    now = time.monotonic()
    if _last_poll and now - _last_poll < _POLL_EVERY_SEC - 5:  # the caller looks about every 30 seconds
        return
    _last_poll = now
    poll_all_custom_probes(data_dir)


# ── 28.5 Ad-Hoc Quick Jobs with Offline Queueing & Live Status Matrix ────────
# A command id whose command has left the RMM command history can no longer be followed.
_UNTRACKABLE_AFTER_SEC = 24 * 3600
_JOB_ENDPOINTS, _JOB_SCRIPT = 200, 20000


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


def _sent(res: dict[str, Any]) -> dict[str, Any]:
    ok = bool(res.get("ok"))
    return {"status": "running" if ok else "failed", "command_id": _dispatched_cmd_id(res) if ok else "", "updated_at": _now_iso(),
            **({} if ok else {"error": str(res.get("error") or "")[:300]})}


def create_quick_job(
    data_dir: Path,
    name: str,
    script: str,
    shell: str,
    target_agent_ids: list[str],
    agents_by_id: dict[str, dict[str, Any]],
    queue_offline: bool = True,
    dispatch_fn: Callable[[str, str, str], dict[str, Any]] | None = None,
    created_by: str = "",
) -> dict[str, Any]:
    nm = str(name or "").strip()[:96]
    scr = str(script or "").strip()
    target_agent_ids = list(dict.fromkeys(target_agent_ids))
    if not nm or not scr or not target_agent_ids or any(a not in agents_by_id for a in target_agent_ids):
        return KeyedError("v89JobNeeds", "Enter a name and a script, and pick endpoints from the list.").refusal()
    if len(target_agent_ids) > _JOB_ENDPOINTS or len(scr) > _JOB_SCRIPT:
        return KeyedError("v89JobLimit", f"One job holds at most {_JOB_ENDPOINTS} endpoints and {_JOB_SCRIPT} characters of script.",
                          {"n": _JOB_ENDPOINTS, "m": _JOB_SCRIPT}).refusal()
    sh = shell if shell in ("powershell", "bash", "sh") else "bash"
    jid = f"qj_{secrets.token_hex(5)}"
    targets: dict[str, dict[str, Any]] = {}
    for aid in target_agent_ids:
        ag = agents_by_id[aid]
        hn = str(ag.get("hostname") or aid)
        online = bool(ag.get("online"))
        if online:
            targets[aid] = {"agent_id": aid, "hostname": hn, **_sent(dispatch_fn(aid, scr, sh) if dispatch_fn else {"ok": True})}
        elif queue_offline:
            targets[aid] = {"agent_id": aid, "hostname": hn, "status": "queued_offline", "command_id": "", "updated_at": _now_iso()}
        else:
            targets[aid] = {"agent_id": aid, "hostname": hn, "status": "skipped_offline", "command_id": "", "updated_at": _now_iso()}
    rec = {
        "id": jid,
        "name": nm,
        "shell": sh,
        "script": scr,
        "created_by": str(created_by or "")[:80],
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
    dispatch_fn: Callable[[str, dict[str, Any]], dict[str, Any]],
) -> int:
    """Sends the Quick Jobs that waited for this endpoint: dispatch_fn(agent id, job)."""
    flushed = 0
    with _LOCK:
        st = _load(data_dir)
        for job in reversed(st["quick_jobs"]):  # the oldest first
            tgt = (job.get("targets") or {}).get(agent_id)
            if tgt and tgt.get("status") == "queued_offline":
                tgt.update(_sent(dispatch_fn(agent_id, job)))
                flushed += 1
        if flushed:
            _save(data_dir, st)
    return flushed


def quick_job_targets(data_dir: Path, job_id: str) -> list[str]:
    with _LOCK:
        return next((list(j.get("targets") or {}) for j in _load(data_dir)["quick_jobs"] if j.get("id") == job_id), [])


def cancel_quick_job(data_dir: Path, job_id: str) -> dict[str, Any]:
    """Endpoints that still wait for the job will not run it."""
    with _LOCK:
        st = _load(data_dir)
        job = next((j for j in st["quick_jobs"] if j.get("id") == job_id), {})
        waiting = [t for t in (job.get("targets") or {}).values() if t.get("status") == "queued_offline"]
        for t in waiting:
            t.update(status="cancelled", updated_at=_now_iso())
        if waiting:
            _save(data_dir, st)
    return {"ok": True, "cancelled": len(waiting)}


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
        "custom_probes": [_probe_shown(p) for p in st.get("custom_probes", [])],
        "quick_jobs": [_summarize_job(j) for j in st.get("quick_jobs", [])[:30]],
    }


# ---------------------------------------------------------------------------
# API routes (served by modules/core/lannoc_router.py)
# ---------------------------------------------------------------------------

def _agents(req: Any) -> list[dict[str, Any]]:
    from lannoc_rmm_agent import list_rmm_agents
    return [a for a in list_rmm_agents(req.data_dir).get("agents") or [] if not a.get("revoked")]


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
        created_by=who,
    )
    req.send_result(res)


def _route_quick_jobs_cancel(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import allowed
    job_id = str(req.body().get("id") or "")
    if allowed(req, "rmm_scripting", quick_job_targets(req.data_dir, job_id)):
        req.send_result(cancel_quick_job(req.data_dir, job_id))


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
    ("POST", "/api/v56/noc/quick-jobs/cancel", _route_quick_jobs_cancel, "rmm"),
    ("POST", "/api/v81/noc-pro/probes/poll-now", _route_poll_custom_probes, None),
]
