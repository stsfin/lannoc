"""Probes of your own: an SNMP value, or the answer time of a port or web page, read every minute. One that stays past its limit opens a ticket."""
from __future__ import annotations

import math
import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError, to_float
from lannoc_noc_store import _LOCK, _for_everybody, _load, _now_iso, _save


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
            same_device = (prev.get("host"), prev.get("kind")) == (host, kind)  # the community is a password: it stays with its device
            rec["state"] = prev.get("state", "ok")
            rec["breach_started_epoch"] = float(prev.get("breach_started_epoch") or 0.0)
            rec["community"] = rec["community"] or (str(prev.get("community") or "") if same_device else "")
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
        import lannoc_alert_tickets as _psa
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
        import lannoc_alert_tickets as _psa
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


def _snmpv2c_get_numeric(host: str, community: str, oid: str, port: int = 161, timeout: float = 2.0) -> float | None:
    """The number an OID holds. None: no answer. NaN: the device answered, but with no number (unknown OID, text)."""
    from snmp_client import snmp_get
    try:
        value = next(iter(snmp_get(host, [oid], community=community, port=port, timeout=timeout, raw_octets=True).values()), None)
    except (KeyedError, OSError):  # a host that is none, or no answer
        return None
    except (RuntimeError, ValueError):  # it answered with an error, or with something else than SNMP
        return math.nan
    if isinstance(value, bytes):  # some devices put a number in a text
        value = to_float(value.decode("ascii", errors="ignore").strip())
    return float(value) if isinstance(value, (int, float)) else math.nan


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


def _route_probes_save(req: Any) -> None:
    if not _for_everybody(req):
        return
    req.send_result(save_custom_probe(req.data_dir, req.body()))


def _route_probes_delete(req: Any) -> None:
    if not _for_everybody(req):
        return
    req.send_result(delete_custom_probe(req.data_dir, str(req.body().get("id") or "")), 404)


def _route_poll_custom_probes(req: Any) -> None:
    req.send(200, poll_all_custom_probes(req.data_dir))


ROUTES = [
    ("POST", "/api/v56/noc/probes/save",       _route_probes_save,       "rmm"),
    ("POST", "/api/v56/noc/probes/delete",     _route_probes_delete,     "rmm"),
    ("POST", "/api/v81/noc-pro/probes/poll-now", _route_poll_custom_probes, None),
]
