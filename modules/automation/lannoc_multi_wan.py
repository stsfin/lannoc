"""Multi-WAN monitor (/api/v55/multi-wan*): are the internet lines up, and has a backup taken over?

While it is on, every uplink's address is checked once a minute. All checks leave through the server's current route, so
uplinks can only be told apart by addresses that only one of them reaches (the ISP's gateway).
"""
from __future__ import annotations

import datetime
import ipaddress
import os
import platform
import re
import secrets
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from lannoc_common import now_iso, to_float
from lannoc_isp_evidence import _load_sla, _ping_target, _SAMPLE_EVERY_SEC, capture_isp_evidence_probe, ping_times

DEFAULT_MULTI_WAN: Dict[str, Any] = {
    "enabled": False,
    "failoverAlert": True,
    "attachReplayClip": False,
    "replayClipHours": 6,
    "isps": [],
    "history": [],
    "lastProbeTs": "",
    "activePrimaryId": "",
    "failoverActive": False,
}
_RESULTS = ("online", "latencyMs", "jitterMs", "lossPct", "slaPct", "checks", "okChecks", "lastCheck", "failedInRow", "downTold")
_TOP = ("history", "lastProbeTs", "activePrimaryId", "failoverActive")
_WATCH_SEC = 60
_SAVE_SEC = 600  # results are kept in memory in between: settings.json need not be rewritten every minute
_DOWN_AFTER = 2  # failed checks in a row before an alert: one lost minute is no outage
_check_lock = threading.Lock()  # one check at a time: two at once would both build on the same earlier results
_live_lock = threading.Lock()
_live: Dict[str, Any] = {}  # {"isps": {id: results}, "top": {...}} newer than the settings file


def _now_iso_wan() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def get_multi_wan_config(settings: Dict[str, Any]) -> Dict[str, Any]:
    raw = settings.get("multiWan") if isinstance(settings.get("multiWan"), dict) else {}
    out = {**DEFAULT_MULTI_WAN, **raw}
    isps, hist = out.get("isps"), out.get("history")
    out["isps"] = [dict(x) for x in isps if isinstance(x, dict)] if isinstance(isps, list) else []
    out["history"] = [x for x in hist if isinstance(x, dict)][-200:] if isinstance(hist, list) else []
    return out


def save_multi_wan_config(settings: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_multi_wan_config(settings)
    for k in ("enabled", "failoverAlert", "attachReplayClip"):
        if k in payload:
            cur[k] = bool(payload[k])
    if "replayClipHours" in payload:
        cur["replayClipHours"] = max(1, min(24, int(to_float(payload["replayClipHours"]) or 6)))
    if isinstance(payload.get("isps"), list):
        cleaned: List[Dict[str, Any]] = []
        used: set[str] = set()
        for idx, item in enumerate(x for x in payload["isps"][:12] if isinstance(x, dict)):
            isp_id = str(item.get("id") or "").strip()[:40]
            if not isp_id or isp_id in used:
                isp_id = f"isp-{secrets.token_hex(3)}"
            used.add(isp_id)
            role = str(item.get("role") or "").strip().lower()
            if role not in ("primary", "backup", "active-active", "lte-5g"):
                role = "primary" if idx == 0 else "backup"
            host = str(item.get("probeHost") or "1.1.1.1").strip()[:120]
            port = max(1, min(65535, int(to_float(item.get("probePort")) or 443)))
            raw_bind = str(item.get("sourceBind") or "").strip()[:64]
            bind = raw_bind if raw_bind and re.fullmatch(r"[A-Za-z0-9._:\-]+", raw_bind) else ""
            if bind and os.name == "nt" and not _is_ip(bind):
                from lannoc_common import KeyedError
                raise KeyedError("mwErrWinBindIp", "On Windows, enter an IP address as the source of an internet line (interface names are not supported).")
            prev = next((x for x in cur["isps"] if x.get("id") == isp_id), {})
            if _path_of(prev) != (host, port, bind):
                prev = {}  # another address or line binding: its past says nothing about this one
            cleaned.append({
                "id": isp_id,
                "name": str(item.get("name") or f"ISP {idx + 1}").strip()[:80],
                "carrier": str(item.get("carrier") or "").strip()[:80],
                "role": role,
                "probeHost": host,
                "probePort": port,
                "sourceBind": bind,
                "site": str(item.get("site") or "").strip()[:80],
                "bandwidth": str(item.get("bandwidth") or "").strip()[:40],
                **{k: prev.get(k) for k in _RESULTS},
            })
        cur["isps"] = cleaned
    settings["multiWan"] = cur
    return cur


def _is_ip(text: str) -> bool:
    try:
        ipaddress.ip_address(text)
        return True
    except ValueError:
        return False


def _tcp_probe_once(host: str, port: int, timeout: float = 1.8, source_bind: str = "") -> Optional[float]:
    t0 = time.perf_counter()
    bind = str(source_bind or "").strip()
    try:
        if not bind:
            socket.create_connection((host, port), timeout=timeout).close()
        elif _is_ip(bind):
            socket.create_connection((host, port), timeout=timeout, source_address=(bind, 0)).close()
        elif hasattr(socket, "SO_BINDTODEVICE"):
            infos = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)
            last_err: Optional[OSError] = None
            connected = False
            for af, socktype, proto, _, sa in infos:
                s = socket.socket(af, socktype, proto)
                try:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, bind.encode("ascii", "ignore") + b"\0")
                    s.settimeout(timeout)
                    s.connect(sa)
                    connected = True
                    break
                except ConnectionRefusedError:
                    connected = True
                    break
                except OSError as exc:
                    last_err = exc
                finally:
                    s.close()
            if not connected:
                raise (last_err or OSError("bind failed"))
        else:
            socket.create_connection((host, port), timeout=timeout).close()
    except ConnectionRefusedError:
        pass  # a gateway that refuses the port has answered: the line works
    except OSError:
        return None
    return round((time.perf_counter() - t0) * 1000.0, 2)


def _ping_cmd(host: str, source_bind: str = "") -> List[str]:
    bind = str(source_bind or "").strip()
    sys_name = platform.system()
    if sys_name == "Windows":
        extra = ["-S", bind] if bind and _is_ip(bind) else []
        return ["ping", "-n", "3", "-w", "1000", *extra, host]
    if sys_name == "Darwin":
        extra = (["-S", bind] if _is_ip(bind) else ["-I", bind]) if bind else []
        return ["ping", "-c", "3", "-W", "1000", *extra, host]
    extra = ["-I", bind] if bind else []
    return ["ping", "-c", "3", "-W", "1", *extra, host]


def _ping_samples(host: str, source_bind: str = "") -> List[float]:
    """Answer times of three pings: a second try for a gateway that drops the port."""
    if _ping_target(host) != host:
        return []
    cmd = _ping_cmd(host, source_bind)
    try:
        return ping_times(subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=8).stdout or "", host)
    except (OSError, subprocess.TimeoutExpired):
        return []


def probe_multi_wan(cfg: Dict[str, Any], probe_fn: Any = None) -> Dict[str, Any]:
    """Checks every uplink (three tries each, for jitter and loss) and works out whether a backup has taken over."""
    fn = probe_fn or _tcp_probe_once
    now = _now_iso_wan()

    def answers(isp: Dict[str, Any]) -> List[float]:
        host, port = str(isp.get("probeHost") or "").strip(), int(isp.get("probePort") or 443)
        bind = str(isp.get("sourceBind") or "").strip()
        call_probe = (lambda: fn(host, port, 1.5, bind)) if (bind and probe_fn is None) else (lambda: fn(host, port, 1.5))
        got = [float(ms) for ms in (call_probe() for _ in range(3 if host else 0)) if ms is not None]
        if got:
            return got
        if host and probe_fn is None:
            return (_ping_samples(host, bind) if bind else _ping_samples(host))[:3]
        return []
    isps = [x for x in cfg.get("isps") or [] if isinstance(x, dict)]
    with ThreadPoolExecutor(max_workers=12) as pool:  # a dead line takes seconds: the others do not wait for it
        found = list(pool.map(answers, isps))
    results: List[Dict[str, Any]] = []
    for isp, samples in zip(isps, found):
        ok = bool(samples)
        checks, ok_checks = int(isp.get("checks") or 0) + 1, int(isp.get("okChecks") or 0) + ok
        results.append({
            **isp,
            "online": ok,
            "latencyMs": round(sum(samples) / len(samples), 1) if ok else None,
            "jitterMs": round(max(samples) - min(samples), 1) if len(samples) > 1 else None,
            "lossPct": round((3 - len(samples)) / 3 * 100.0, 1),
            "checks": checks,
            "okChecks": ok_checks,
            "slaPct": round(ok_checks / checks * 100.0, 2),
            "lastCheck": now,
            "failedInRow": 0 if ok else int(isp.get("failedInRow") or 0) + 1,
        })
    primaries = [x for x in results if x.get("role") == "primary"]
    others = [x for x in results if x.get("role") != "primary"]
    active = next((x["id"] for x in primaries + others if x["online"]), "")
    failover = any(not x["online"] for x in primaries) and any(x["online"] for x in others)
    hist = [*(cfg.get("history") or []), {
        "ts": now, "failover": failover, "upCount": sum(x["online"] for x in results), "total": len(results),
        "latencies": {x["id"]: x["latencyMs"] for x in results}}]
    cfg.update(isps=results, lastProbeTs=now, activePrimaryId=active, failoverActive=failover, history=hist[-200:])
    return {"ok": True, "lastProbeTs": now, "failoverActive": failover, "activePrimaryId": active, "isps": results}


def _at(ts: Any) -> float:
    """A saved time as a number: as text, an hour of checks looks old when the clocks go back."""
    try:
        return datetime.datetime.fromisoformat(str(ts or "").replace("Z", "+00:00")).timestamp()
    except (ValueError, OSError, OverflowError):
        return 0.0


def _path_of(isp: Dict[str, Any]) -> tuple[Any, ...]:
    """What a check of this line measures: with another address or source its results say nothing any more."""
    return isp.get("probeHost"), isp.get("probePort"), str(isp.get("sourceBind") or "")


def _merge(cfg: Dict[str, Any], live: Dict[str, Any]) -> Dict[str, Any]:
    """Results by uplink id into the settings as they are now: an edit made during the check is kept."""
    if live and _at(live["top"].get("lastProbeTs")) >= _at(cfg.get("lastProbeTs")):
        for isp in cfg["isps"]:
            got = live["isps"].get(isp.get("id"))
            if got and got["at"] == _path_of(isp):
                isp.update({k: v for k, v in got.items() if k != "at"})
        cfg.update(live["top"])
    return cfg


def _keep_live(cfg: Dict[str, Any]) -> Dict[str, Any]:
    live = {"isps": {x["id"]: {"at": _path_of(x), **{k: x.get(k) for k in _RESULTS}}
                     for x in cfg["isps"] if x.get("id")},
            "top": {k: cfg.get(k) for k in _TOP}}
    with _live_lock:
        _live.clear()
        _live.update(live)
    return live


def current_multi_wan(settings: Dict[str, Any]) -> Dict[str, Any]:
    with _live_lock:
        return _merge(get_multi_wan_config(settings), dict(_live))


def run_multi_wan_check(settings: Dict[str, Any], save: Optional[Callable[[Any], Any]], notify: Optional[Callable[..., Any]] = None,
                        always_save: bool = True, by_hand: bool = False) -> Dict[str, Any]:
    """One check of all uplinks. The check by the clock alerts on a line that went down or came back.

    Each line remembers in downTold whether its outage was told, so an alert that could not go out is sent by a later
    check. A check by hand shows its results but sends nothing and is no failed minute: the next one by the clock does both."""
    with _check_lock:
        cfg = current_multi_wan(settings)
        before = {x.get("id"): x for x in cfg["isps"]}
        was_failover = cfg["failoverActive"]
        res = probe_multi_wan(cfg)
        changed = cfg["failoverActive"] != was_failover
        backups = ", ".join(x["name"] for x in cfg["isps"] if x.get("online") and x.get("role") != "primary")
        alerts = settings.get("alerts") if isinstance(settings.get("alerts"), dict) else {}
        wanted = bool(cfg["failoverAlert"] and alerts.get("enabled", True))
        for x in cfg["isps"]:
            old = before.get(x["id"]) or {}
            failed, told = int(old.get("failedInRow") or 0), old.get("downTold")
            if told is None:  # saved by an older version, which told at the second failed check
                told = failed >= _DOWN_AFTER
            if by_hand:
                x["failedInRow"] = 0 if x["online"] else failed
            elif x["online"] and told:
                sent = notify("wan_uplink_up", f"uplink-{x['id']}", x["name"], f"Internet uplink {x['name']} is back", now_iso()) if notify and wanted else None
                told = sent is False  # False: too soon after an equal alert, so the next check tries again
            elif x["failedInRow"] >= _DOWN_AFTER and not told and notify and wanted:
                text = f"Internet uplink {x['name']} does not answer ({x['probeHost']})"
                if x.get("role") == "primary" and backups:
                    text += f". Backup still up: {backups}"
                told = notify("wan_uplink_down", f"uplink-{x['id']}", x["name"], text, now_iso()) is not False
            changed = changed or told != bool(old.get("downTold"))
            x["downTold"] = told
        live = _keep_live(cfg)
        if save and (always_save or changed):
            save(lambda cur: cur.__setitem__("multiWan", _merge(get_multi_wan_config(cur), live)))
    return res


def start_wan_watch(data_dir: Path, stop_event: threading.Event, read_settings: Callable[[], Dict[str, Any]],
                    update_settings: Callable[[Any], Any], notify: Optional[Callable[..., Any]] = None,
                    log: Callable[[str], None] = print) -> None:
    """Checks the uplinks every minute and samples the ISP line every ten minutes, each only when it is switched on."""
    def loop() -> None:
        from lannoc_modules import is_module_enabled
        saved_at = sampled_at = 0.0
        while not stop_event.wait(_WATCH_SEC):
            now = time.monotonic()
            try:
                settings = read_settings()
                mw = get_multi_wan_config(settings)
                if mw["enabled"] and mw["isps"]:
                    due = now - saved_at >= _SAVE_SEC
                    run_multi_wan_check(settings, update_settings, notify, always_save=due)
                    saved_at = now if due else saved_at
                if now - sampled_at >= _SAMPLE_EVERY_SEC - 5 and is_module_enabled(data_dir, "stats") and _load_sla(data_dir)["autoSample"]:
                    sampled_at = now
                    capture_isp_evidence_probe(data_dir)
            except Exception as exc:
                log(f"Internet line check failed: {exc}")
    threading.Thread(target=loop, daemon=True, name="wan-watch").start()


def _route_multi_wan_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": current_multi_wan(req.settings())})


def _route_multi_wan_config(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_multi_wan_config(cur, body))})


def _route_multi_wan_probe(req: Any) -> None:
    req.send(200, run_multi_wan_check(req.settings(), req.update_settings, by_hand=True))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v55/multi-wan", _route_multi_wan_get, None),
    ("POST", "/api/v55/multi-wan/config", _route_multi_wan_config, None),
    ("POST", "/api/v55/multi-wan/probe", _route_multi_wan_probe, None),
]
