"""Blocklist audit: is the public address or a mail host on a DNS blocklist, and did the provider (ASN) change."""
from __future__ import annotations

import datetime
import ipaddress
import json
import re
import secrets
import socket
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError, now_iso as _now_iso, open_url, read_json as _read_json, write_json as _write_json
from lannoc_external_lookups import lookup_allowed

_LOCK = threading.Lock()


DNSBL_ZONES = [
    "zen.spamhaus.org",
    "bl.spamcop.net",
    "b.barracudacentral.org",
]


def _dnsbl_cfg_path(data_dir: Path) -> Path:
    return data_dir / "dnsbl_audit_config.json"


def _dnsbl_state_path(data_dir: Path) -> Path:
    return data_dir / "dnsbl_audit_state.json"


def get_dnsbl_audit_config(data_dir: Path, redact: bool = True) -> dict[str, Any]:
    cfg = _read_json(_dnsbl_cfg_path(data_dir), {"domains": [], "mxtoolbox_api_key": "", "alert_on_listed": True, "schedule_hours": 0})
    if not isinstance(cfg, dict):
        cfg = {"domains": [], "mxtoolbox_api_key": "", "alert_on_listed": True, "schedule_hours": 0}
    try:
        sched_h = max(0, min(168, int(cfg.get("schedule_hours") or 0)))
    except (TypeError, ValueError):
        sched_h = 0
    out = {
        "domains": list(cfg.get("domains") or []),
        "alert_on_listed": bool(cfg.get("alert_on_listed", True)),
        "schedule_hours": sched_h,
        "mxtoolbox_configured": bool(str(cfg.get("mxtoolbox_api_key") or "").strip()),
    }
    if not redact:
        out["mxtoolbox_api_key"] = str(cfg.get("mxtoolbox_api_key") or "")
    return out


def _domain(raw: Any) -> str:
    """The name as DNS writes it, or a KeyedError."""
    typed = str(raw or "").strip().lower().rstrip(".")
    try:
        name = typed.encode("idna").decode("ascii")
    except UnicodeError:
        name = ""
    if len(name) > 253 or not re.fullmatch(r"[a-z0-9_]([a-z0-9_-]*[a-z0-9])?(\.[a-z0-9_]([a-z0-9_-]*[a-z0-9])?)*", name):
        raise KeyedError("dnsblErrDomain", f"{typed[:80]} is not a domain name. Enter it without https:// and without a path.", {"name": typed[:80]})
    return name


def save_dnsbl_audit_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        prev = _read_json(_dnsbl_cfg_path(data_dir), {"domains": [], "mxtoolbox_api_key": "", "alert_on_listed": True})
        if not isinstance(prev, dict):
            prev = {}
        raw_doms = payload.get("domains")
        if isinstance(raw_doms, str):
            raw_doms = [x.strip() for x in re.split(r"[\s,;]+", raw_doms) if x.strip()]
        if isinstance(raw_doms, list):
            prev["domains"] = list(dict.fromkeys(_domain(d) for d in raw_doms if str(d or "").strip()))[:50]
        if "mxtoolbox_api_key" in payload:
            key_s = str(payload.get("mxtoolbox_api_key") or "").strip()
            if key_s != "__KEEP__":
                prev["mxtoolbox_api_key"] = key_s
        if "alert_on_listed" in payload:
            prev["alert_on_listed"] = payload.get("alert_on_listed") is True
        if "schedule_hours" in payload:
            try:
                prev["schedule_hours"] = max(0, min(168, int(payload.get("schedule_hours") or 0)))
            except (TypeError, ValueError):
                prev["schedule_hours"] = 0
        _write_json(_dnsbl_cfg_path(data_dir), prev)
    return {"ok": True, "config": get_dnsbl_audit_config(data_dir, redact=True)}


# "There is no such name" is a blocklist's way to say "not listed". Any other failure says nothing.
_NOT_LISTED = {getattr(socket, n) for n in ("EAI_NONAME", "EAI_NODATA") if hasattr(socket, n)} | {11001, 11004}


def lookup_dnsbl(ip_str: str, zone: str) -> tuple[bool | None, str]:
    """(listed, answer): None when the list did not answer, or refused to (127.255.x: it blocks big public DNS servers)."""
    try:
        ans = socket.gethostbyname(".".join(reversed(ip_str.split("."))) + "." + zone)
    except OSError as exc:
        return (False if getattr(exc, "errno", None) in _NOT_LISTED else None), ""
    return (ans.startswith("127.") if not ans.startswith("127.255.") else None), ans


def _check_ip_dnsbls(ip_str: str) -> list[dict[str, Any]]:
    try:
        ip = str(ipaddress.IPv4Address(ip_str))
    except ValueError:
        return []
    rows = []
    for zone in DNSBL_ZONES:
        listed, ans = lookup_dnsbl(ip, zone)
        rows.append({"zone": zone, "listed": bool(listed), "checked": listed is not None, "result": ans})
    return rows


def _dns_name(pkt: bytes, at: int) -> tuple[str, int]:
    """(name, position after it). Names in an answer point back to earlier ones."""
    parts: list[str] = []
    after = -1
    for _ in range(64):  # a name that points to itself ends here
        n = pkt[at]
        if n == 0:
            return ".".join(parts).lower(), after if after >= 0 else at + 1
        if n & 0xC0 == 0xC0:
            after = after if after >= 0 else at + 2
            at = (n & 0x3F) << 8 | pkt[at + 1]
        else:
            parts.append(pkt[at + 1:at + 1 + n].decode("ascii", "replace"))
            at += n + 1
    raise ValueError("a name without an end")


def _mx_names(pkt: bytes) -> list[str]:
    """The mail servers in a DNS answer, the preferred one first."""
    found: list[tuple[int, str]] = []
    try:
        at = _dns_name(pkt, 12)[1] + 4
        for _ in range(int.from_bytes(pkt[6:8], "big")):
            at = _dns_name(pkt, at)[1]
            typ, size = int.from_bytes(pkt[at:at + 2], "big"), int.from_bytes(pkt[at + 8:at + 10], "big")
            at += 10
            if typ == 15 and at + size <= len(pkt):
                found.append((int.from_bytes(pkt[at:at + 2], "big"), _dns_name(pkt, at + 2)[0]))
            at += size
    except (IndexError, ValueError):
        pass
    return [name for _, name in sorted(found) if name]


def mail_servers(domain: str) -> list[str]:
    """The mail servers (MX) of a domain, asked from a public DNS server: Python has no such lookup of its own."""
    head = secrets.token_bytes(2)
    ask = head + b"\x01\x00\x00\x01" + bytes(6) + b"".join(bytes([len(p)]) + p for p in domain.encode("ascii").split(b".")) + b"\x00\x00\x0f\x00\x01"
    for server in ("1.1.1.1", "8.8.8.8"):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(2.0)
            try:
                s.connect((server, 53))
                s.send(ask)
                pkt = s.recv(4096)
            except OSError:
                continue
        if pkt[:2] == head and len(pkt) >= 12 and pkt[3] & 15 in (0, 3):
            return _mx_names(pkt)[:5]
    return []


def _query_mxtoolbox_blacklist(target: str, api_key: str) -> dict[str, Any]:
    url = f"https://api.mxtoolbox.com/api/v1/Lookup/blacklist/{urllib.parse.quote(target)}"
    req = urllib.request.Request(url, headers={"Authorization": api_key, "Accept": "application/json", "User-Agent": "Z9-Control-Center"})
    try:
        with open_url(req, timeout=8.0) as resp:  # the key stays with MXToolbox: no redirects
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        failed = data.get("Failed") if isinstance(data.get("Failed"), list) else []
        passed = data.get("Passed") if isinstance(data.get("Passed"), list) else []
        timeouts = data.get("Timeouts") if isinstance(data.get("Timeouts"), list) else []
        return {
            "ok": True,
            "failed_count": len(failed),
            "passed_count": len(passed),
            "timeout_count": len(timeouts),
            "listed_on": [str(f.get("Name") or f.get("Info") or "Unknown") for f in failed[:20] if isinstance(f, dict)],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


RETRY_AFTER_ERROR_SEC = 900


def _parse_iso_epoch(ts: str) -> float:
    if not ts:
        return 0.0
    try:
        return datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _maybe_send_listed_alert(
    results: list[dict[str, Any]],
    prev_state: dict[str, Any],
    *,
    alert_on_listed: bool,
    notify_fn: Callable[..., Any] | None = None,
    settings: dict[str, Any] | None = None,
    log: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """An alert when something is listed that the last alert did not name, and once a day for as long as it stays listed. A list that
    does not answer now and then does not start it again."""
    listed_rows = [r for r in results if r.get("listed")]
    told, told_at = prev_state.get("alerted_hits"), str(prev_state.get("alerted_at") or "")
    told = [str(x) for x in told] if isinstance(told, list) and 0 <= time.time() - _parse_iso_epoch(told_at) < 86400 else []
    hits = {f"{r['target']} {zone}" for r in listed_rows for zone in r.get("listed_zones") or []}
    if not alert_on_listed or not hits - set(told):
        return {"alerted": False, "alerted_hits": told, "alerted_at": told_at}

    lines = [
        f"{r['target']} ({r.get('resolved_ip') or '?'}): {', '.join(r.get('listed_zones') or [])}"
        for r in listed_rows[:10]
    ]
    detail = "Blocklist hit(s) detected:\n" + "\n".join(lines)
    sent_any = False
    if notify_fn is not None:
        try:
            if notify_fn("dnsbl_listed", "dnsbl", "DNSBL Blocklist", detail):
                sent_any = True
        except Exception as exc:
            if log:
                log(f"DNSBL alert notify failed: {exc}")
    if isinstance(settings, dict):
        from lannoc_alert_routing import get_alert_routing_config, is_waiting, send_routed_alert
        try:
            rcfg = get_alert_routing_config(settings, mask_secret=False)
            if rcfg.get("enabled") and str(rcfg.get("url") or "").strip():
                res = send_routed_alert(settings, "DNSBL Blocklist Alert", detail, severity="critical")
                if res.get("ok") and not res.get("suppressed"):
                    sent_any = True
        except Exception as exc:
            sent_any = sent_any or is_waiting("DNSBL Blocklist Alert", detail)  # it is sent by itself later
            if log:
                log(f"DNSBL routed alert failed: {type(exc).__name__}")  # the text of the error may hold the address
    return {"alerted": sent_any, "alerted_hits": sorted(hits | set(told)) if sent_any else told, "alerted_at": _now_iso() if sent_any else told_at}


def run_dnsbl_and_domain_audit(
    data_dir: Path,
    extra_targets: list[str] | None = None,
    public_ip: str = "",
    asn_info: str = "",
    *,
    notify_fn: Callable[..., Any] | None = None,
    settings: dict[str, Any] | None = None,
    log: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    if not lookup_allowed(settings, "dnsbl"):
        raise KeyedError("cliErrOff", "DNSBL is switched off in Settings.", {"name": "DNSBL"})
    cfg = get_dnsbl_audit_config(data_dir, redact=False)
    mxt_key = str(cfg.get("mxtoolbox_api_key") or "").strip()
    domains = list(dict.fromkeys([*(cfg.get("domains") or []), *(_domain(t) for t in (extra_targets or [])[:50] if str(t or "").strip())]))
    if public_ip:
        try:
            ipaddress.ip_address(str(public_ip).strip())
        except ValueError:
            raise KeyedError("v63ErrAddress", f"{public_ip} is not an IP address.", {"ip": str(public_ip)[:60]}) from None

    wan_ip = str(public_ip or "").strip()
    wan_asn = str(asn_info or "").strip()
    if not wan_ip:
        try:
            from lannoc_net_intel import check_public_net_intel
            ni = check_public_net_intel(settings)
            if isinstance(ni, dict):
                wan_ip = str(ni.get("ipv4") or ni.get("ipv6") or "").strip()
                wan_asn = str(ni.get("asn") or ni.get("org") or "").strip()
        except Exception:
            pass

    if not wan_ip and not domains:
        raise KeyedError("dnsblErrNothing", "There is nothing to check: the public IP address could not be found out and no domain is entered.")

    prev_state = _read_json(_dnsbl_state_path(data_dir), {})
    prev_state = prev_state if isinstance(prev_state, dict) else {}
    prev_asn = str(prev_state.get("last_asn") or "")
    asn_changed = bool(prev_asn and wan_asn and prev_asn != wan_asn)

    def check(row: tuple[str, str]) -> dict[str, Any]:
        kind, target = row
        ip = target
        if kind != "wan_ip":
            try:
                ip = socket.gethostbyname(target)
            except (OSError, UnicodeError):
                ip = ""
        rows = _check_ip_dnsbls(ip) if ip else []
        listed = [r["zone"] for r in rows if r["listed"]]
        # These lists know IPv4 addresses only: another address was not checked, which is not the same as clean.
        unchecked = [r["zone"] for r in rows if not r["checked"]] if rows or not ip else list(DNSBL_ZONES)
        mxt = _query_mxtoolbox_blacklist(target, mxt_key) if mxt_key else None
        if mxt:
            listed += [f"MXToolbox:{z}" for z in mxt.get("listed_on") or []]
            unchecked += [] if mxt.get("ok") else ["MXToolbox"]
        return {"kind": kind, "target": target, "resolved_ip": ip, "listed": bool(listed), "listed_zones": listed,
                "dnsbl_checked": sum(1 for r in rows if r["checked"]), "unchecked_zones": unchecked, "mxtoolbox": mxt}

    with ThreadPoolExecutor(max_workers=8) as pool:
        # A domain sends its mail from its mail servers, not from the address of its website.
        mail = dict.fromkeys(m for found in pool.map(mail_servers, domains) for m in found if m not in domains)
        results = list(pool.map(check, [*([("wan_ip", wan_ip)] if wan_ip else []), *(("domain", d) for d in domains), *(("mail", m) for m in mail)]))
    total_listed = sum(1 for r in results if r["listed"])

    alert_meta = _maybe_send_listed_alert(
        results,
        prev_state,
        alert_on_listed=bool(cfg.get("alert_on_listed", True)),
        notify_fn=notify_fn,
        settings=settings,
        log=log,
    )
    state_out = {
        "ok": True,
        "checked_at": _now_iso(),
        "wan_ip": wan_ip,
        "wan_asn": wan_asn,
        "prev_asn": prev_asn,
        "asn_changed": asn_changed,
        "mxtoolbox_configured": bool(mxt_key),
        "total_listed": total_listed,
        "results": results,
        "last_asn": wan_asn or prev_asn,
        "alerted": alert_meta["alerted"],
        "alerted_hits": alert_meta["alerted_hits"],
        "alerted_at": alert_meta["alerted_at"],
    }
    _write_json(_dnsbl_state_path(data_dir), state_out)
    return state_out


def maybe_run_scheduled_dnsbl_audit(
    data_dir: Path,
    *,
    settings_getter: Callable[[], dict[str, Any]] | None = None,
    notify_fn: Callable[..., Any] | None = None,
    log: Callable[[str], None] | None = None,
    now_epoch: float | None = None,
) -> dict[str, Any] | None:
    """Run a scheduled DNSBL audit if schedule_hours > 0 and enough time has elapsed since the last check."""
    cfg = get_dnsbl_audit_config(data_dir, redact=False)
    sched_h = int(cfg.get("schedule_hours") or 0)
    if sched_h <= 0:
        return None
    st = _read_json(_dnsbl_state_path(data_dir), {})
    last_epoch = _parse_iso_epoch(str(st.get("checked_at") or "")) if isinstance(st, dict) else 0.0
    now = time.time() if now_epoch is None else float(now_epoch)
    if last_epoch and 0 <= now - last_epoch < sched_h * 3600:
        return None
    saved = settings_getter() if settings_getter is not None else None
    if not lookup_allowed(saved, "dnsbl"):
        return None
    return run_dnsbl_and_domain_audit(data_dir, notify_fn=notify_fn, settings=saved, log=log)


def start_dnsbl_scheduler(
    data_dir: Path,
    stop_event: threading.Event,
    *,
    enabled: Callable[[], bool] | None = None,
    settings_getter: Callable[[], dict[str, Any]] | None = None,
    notify_fn: Callable[..., Any] | None = None,
    log: Callable[[str], None] | None = None,
    poll_seconds: float = 60.0,
) -> threading.Thread:
    """Background daemon that checks every poll_seconds whether a scheduled DNSBL audit is due."""
    def _loop() -> None:
        not_before = 0.0
        while not stop_event.wait(poll_seconds):
            if time.monotonic() < not_before:
                continue
            try:
                if enabled is not None and not enabled():
                    continue
                maybe_run_scheduled_dnsbl_audit(
                    data_dir,
                    settings_getter=settings_getter,
                    notify_fn=notify_fn,
                    log=log,
                )
            except Exception as exc:
                not_before = time.monotonic() + RETRY_AFTER_ERROR_SEC  # nothing was saved, so it would be due again at once
                if log:
                    log(f"Scheduled DNSBL audit error: {exc}")

    t = threading.Thread(target=_loop, daemon=True, name="dnsbl-audit-scheduler")
    t.start()
    return t


def get_last_dnsbl_audit(data_dir: Path) -> dict[str, Any]:
    st = _read_json(_dnsbl_state_path(data_dir), {})
    cfg = get_dnsbl_audit_config(data_dir, redact=True)
    if not isinstance(st, dict) or not st.get("checked_at"):
        return {"ok": True, "checked_at": "", "results": [], "total_listed": 0, "config": cfg}
    return {**st, "config": cfg}


# --- routes --------------------------------------------------------------------------------------------------------

def _route_last(req: Any) -> None:
    req.send(200, get_last_dnsbl_audit(req.data_dir))


def _route_config(req: Any) -> None:
    req.send_result(save_dnsbl_audit_config(req.data_dir, req.body()))


def _route_run(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send_result(run_dnsbl_and_domain_audit(
        req.data_dir,
        extra_targets=body.get("targets") if isinstance(body.get("targets"), list) else None,
        public_ip=str(body.get("public_ip") or ""),
        asn_info=str(body.get("asn_info") or ""),
        notify_fn=req.service("alerts").notify,
        settings=req.settings(),
        log=req.service("log"),
    ))


ROUTES = [
    ("GET", "/api/v59/dnsbl-audit",        _route_last, "audit"),
    ("POST", "/api/v59/dnsbl-audit/config", _route_config, "audit"),
    ("POST", "/api/v59/dnsbl-audit/run",    _route_run, "audit"),
]
