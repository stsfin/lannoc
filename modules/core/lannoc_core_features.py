"""Z9 Control Center core features: config backup schedules, GitHub update checker,
config migration bundle, UI profiles, and Ansible inventory builder.

Compatibility re-exports for features split into dedicated modules:
- modules/integrations/lannoc_device_poll.py
- modules/security/lannoc_syslog_traps.py
- modules/map/lannoc_network_tools.py
- modules/integrations/lannoc_containers.py
- modules/map/lannoc_rack_wol.py
- modules/security/lannoc_net_audit.py
- modules/map/lannoc_health_history.py
- modules/integrations/lannoc_dns_ha_truenas.py
- modules/automation/lannoc_incident_log.py
"""
from __future__ import annotations

import base64
import collections
import concurrent.futures
import datetime
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from lannoc_backup import checked_map
from lannoc_common import (
    SECRET_MASK,
    KeyedError,
    now_iso as _now_iso,
    number_between,
    read_json as _read_json,
    secret_for,
    service_refused,
    to_float,
    write_json as _write_json,
)
import lannoc_config_backup as _cfgstore
from lannoc_noc_features import backup_device_config, diff_config_backups
from lannoc_ops import validate_ipv4

from lannoc_device_poll import (  # noqa: F401
    _mask_secret,
    get_vendor_configs,
    get_vendor_live_state,
    poll_all_vendor_configs,
    save_vendor_configs,
)
from lannoc_syslog_traps import (  # noqa: F401
    _SYSLOG_LOCK,
    _SYSLOG_SEV_NAMES,
    _SYSLOG_STATE,
    _SYSLOG_STOP,
    _SYSLOG_THREADS,
    _append_syslog_event,
    _parse_snmp_trap_packet,
    _parse_syslog_packet,
    clear_syslog_traps,
    emit_test_syslog_trap,
    get_syslog_trap_state,
    start_syslog_trap_listeners,
    stop_syslog_trap_listeners,
)
from lannoc_network_tools import (  # noqa: F401
    analyze_dhcp_and_dns,
    analyze_firmware_eol,
    build_expiry_calendar,
    run_iperf3_test,
    run_mesh_latency,
    trace_node_path,
)
from lannoc_containers import (  # noqa: F401
    _UnixHTTPConnection,
    _fetch_single_docker,
    fetch_docker_containers,
    fetch_k8s_pods,
    fetch_truenas_apps,
)
from lannoc_rack_wol import (  # noqa: F401
    _default_cabinets,
    _rack_file,
    _wol_file,
    evaluate_due_wol_schedules,
    load_rack_cabinets,
    load_wol_config,
    save_rack_cabinets,
    save_wol_config,
)
from lannoc_net_audit import (  # noqa: F401
    NetFlowCollector,
    RISKY_PORTS,
    _extract_node_ports,
    _parse_wg_dump,
    _port_baseline_file,
    _port_lock,
    compute_isp_sla,
    compute_port_diff,
    compute_vlan_and_nat_audit,
    discover_tailscale_peers,
    discover_wireguard_peers,
    get_vpn_overlay,
    save_port_baseline,
)
from lannoc_health_history import (  # noqa: F401
    _ann_file,
    _ann_lock,
    _dev_hist_path,
    _hist_lock,
    _load_dev_hist,
    _save_dev_hist,
    compute_health_score,
    get_device_history,
    load_annotations,
    record_topology_changes,
    save_annotations,
)
from lannoc_dns_ha_truenas import (  # noqa: F401
    _dns_cache,
    _dns_cache_lock,
    _fetch_adguard,
    _fetch_pihole,
    fetch_dns_blocker_stats,
    fetch_ha_power_sensors,
    fetch_truenas_pools,
    ha_url_and_token,
)
from lannoc_incident_log import (  # noqa: F401
    _incidents_file,
    _incidents_lock,
    _load_incidents_raw,
    _parse_iso_ts,
    _save_incidents_raw,
    close_resolved_incidents,
    delete_incident,
    save_incident,
    sync_incidents_from_history,
)

# ---------------------------------------------------------------------------
# 5. Automated Scheduled Config Backups + Drift Alerts
# ---------------------------------------------------------------------------
_SCHEDULES_LOCK = threading.RLock()  # around every change of config_schedules.json, never around a backup
_RUNNING_BACKUPS: set[tuple[str, str]] = set()
_BACKUPS_AT_ONCE = 4
_SCHEDULE_CHECK_SEC = 60
_RETRY_AFTER_SEC = (900, 3600)  # when a device does not answer; then the next try is at its usual time
_SCHEDULE_KINDS = ("routeros_rest", "routeros", "ssh")


def _read_schedules(data_dir: Path) -> list[dict[str, Any]]:
    return [r for r in _read_json(data_dir / "config_schedules.json", [], list) if isinstance(r, dict)]


def _write_schedules(data_dir: Path, rows: list[dict[str, Any]]) -> None:
    _write_json(data_dir / "config_schedules.json", rows)


def _next_backup(r: dict[str, Any]) -> float:
    last, every = to_float(r.get("lastRunTs")) or 0, (to_float(r.get("intervalHours")) or 24) * 3600
    fails = int(to_float(r.get("failCount")) or 0)
    if 0 < fails <= len(_RETRY_AFTER_SEC) and r.get("retrySoon"):
        every = min(every, _RETRY_AFTER_SEC[fails - 1])
    return last + every


def get_config_schedules(data_dir: Path, include_secrets: bool = False) -> list[dict[str, Any]]:
    rows = _read_schedules(data_dir)
    if include_secrets:
        return rows
    out = []
    for r in rows:
        pw = str(r.get("password") or "")
        out.append({**r, "password": "", "hasPassword": bool(pw), "passwordMasked": (pw if pw.startswith("${") else SECRET_MASK) if pw else "",
                    "nextRunTs": int(_next_backup(r)) if r.get("enabled", True) else 0})
    return out


def _checked_schedule(r: dict[str, Any], prev: dict[str, Any]) -> dict[str, Any]:
    """The schedule to save. What r does not name stays as it is in prev."""
    new = {"kind": "routeros_rest", "username": "admin", "port": 22, "intervalHours": 24, "alertOnDrift": True, "enabled": True, **prev,
           **{k: r[k] for k in ("nodeId", "label", "ip", "kind", "username", "port", "intervalHours", "alertOnDrift", "enabled") if k in r}}
    ip = validate_ipv4(str(new.get("ip") or ""))
    if new["kind"] not in _SCHEDULE_KINDS:
        raise ValueError(f"kind must be one of {_SCHEDULE_KINDS}")
    typed = str(r.get("password") or "")
    if r.get("clearPassword") is True:
        typed = ""
    elif not typed:
        typed = secret_for("", prev.get("password"), f"ssh://{ip}", f"ssh://{prev.get('ip')}")
    return {**new, "ip": ip, "password": typed, "id": str(prev.get("id") or r.get("id") or secrets.token_hex(4)),
            "nodeId": str(new.get("nodeId") or ip), "label": str(new.get("label") or "")[:120], "username": str(new.get("username") or "admin"),
            "port": int(number_between("Port", new.get("port") or 22, 1, 65535)),
            "intervalHours": int(number_between("Hours", new["intervalHours"], 1, 720)),
            "alertOnDrift": bool(new["alertOnDrift"]), "enabled": bool(new["enabled"])}


def save_config_schedule(data_dir: Path, r: dict[str, Any]) -> dict[str, Any]:
    """Adds a schedule or changes the one with the same id. A device has one: another for it takes the place of the first."""
    with _SCHEDULES_LOCK:
        rows = _read_schedules(data_dir)
        prev = next((x for x in rows if r.get("id") and x.get("id") == r["id"]), None)
        device = _cfgstore.device_dir_name(str(r.get("nodeId") or r.get("ip") or (prev or {}).get("nodeId") or ""))
        same = [x for x in rows if x is prev or _cfgstore.device_dir_name(str(x.get("nodeId") or x.get("ip") or "")) == device]
        new = _checked_schedule(r, prev or (same[0] if same else {}))
        at = rows.index(same[0]) if same else len(rows)
        rows = [x for x in rows if not any(x is y for y in same)]
        rows.insert(at, new)
        _write_schedules(data_dir, rows)
        return new


def delete_config_schedule(data_dir: Path, schedule_id: str) -> None:
    with _SCHEDULES_LOCK:
        _write_schedules(data_dir, [x for x in _read_schedules(data_dir) if str(x.get("id")) != schedule_id])


def save_config_schedules(data_dir: Path, incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The whole list at once, as scripts use it."""
    with _SCHEDULES_LOCK:
        existing = {str(x["id"]): x for x in _read_schedules(data_dir) if x.get("id")}
        _write_schedules(data_dir, [_checked_schedule(r, existing.get(str(r.get("id") or ""), {})) for r in incoming if isinstance(r, dict)])
    return get_config_schedules(data_dir)


def run_due_config_backups(data_dir: Path, alert_cb: Callable[..., Any] | None = None, only: str = "") -> dict[str, Any]:
    """Runs the backups whose time has come, a few at once, or the one named by only. Answers when they are done."""
    now, home = time.time(), str(Path(data_dir).resolve())
    with _SCHEDULES_LOCK:
        rows = _read_schedules(data_dir)
        due = [r for r in rows if (str(r.get("id")) == only if only else r.get("enabled", True) and _next_backup(r) <= now)]
        if only and not due:
            raise KeyedError("cfgErrGone", "This schedule is no longer there. Open the page again.")
        due = [r for r in due if (home, str(r.get("id"))) not in _RUNNING_BACKUPS]
        _RUNNING_BACKUPS.update((home, str(r.get("id"))) for r in due)
    done: list[str] = []
    if due:
        with concurrent.futures.ThreadPoolExecutor(max_workers=_BACKUPS_AT_ONCE, thread_name_prefix="config-backup") as pool:
            done = list(pool.map(lambda r: _run_schedule(data_dir, home, r, None if only else alert_cb, alert_cb), due))
    return {"ok": True, "ran": len(done) - done.count("failed"), "failed": done.count("failed"), "drifts": done.count("changed")}


def _run_schedule(data_dir: Path, home: str, r: dict[str, Any], alert_failed: Callable[..., Any] | None, alert_changed: Callable[..., Any] | None) -> str:
    """One backup. Only what it found out is written into the schedule, which may have been changed or removed meanwhile."""
    started, name = time.time(), str(r.get("label") or r.get("ip") or r.get("nodeId") or "")
    try:
        try:
            res = backup_device_config(data_dir, str(r.get("nodeId") or ""), str(r.get("ip") or ""), str(r.get("kind") or "routeros_rest"),
                                       str(r.get("username") or "admin"), str(r.get("password") or ""), int(to_float(r.get("port")) or 22))
        except Exception as exc:
            res = KeyedError("v60WrFailed", f"{name} did not answer: {exc}", {"vendor": name, "detail": str(exc)}).refusal()
        found: dict[str, Any] = {"lastRunTs": int(started)}
        changed = False
        if res.get("ok"):
            old = _cfgstore.read_snapshot(data_dir, res["nodeId"], str(r.get("lastFile") or ""))
            new = _cfgstore.read_snapshot(data_dir, res["nodeId"], res["file"]) or ""
            changed = old is not None and _cfgstore.comparable_lines(old) != _cfgstore.comparable_lines(new)
            found.update(lastOkTs=int(started), lastFile=res["file"], lastError=None, failCount=0, retrySoon=False, failAlerted=False)
            if changed:
                found["lastChangeTs"] = int(started)
        with _SCHEDULES_LOCK:
            rows = _read_schedules(data_dir)
            cur = next((x for x in rows if x.get("id") == r.get("id")), None)
            if cur is None:
                return "ok" if res.get("ok") else "failed"
            if not res.get("ok"):
                # Another try with a wrong password could lock the account, so only a device that did not answer is asked again soon.
                soon = res.get("error_key") == "v60WrFailed"
                fails = int(to_float(cur.get("failCount")) or 0) + 1
                tell = bool(alert_failed) and not cur.get("failAlerted") and (fails > 1 or not soon)
                found.update(lastError={k: res[k] for k in ("error", "error_key", "error_params") if k in res}, failCount=fails, retrySoon=soon,
                             failAlerted=bool(cur.get("failAlerted")) or tell)
            cur.update(found)
            cur.pop("lastHash", None)  # of versions up to 5.30: it counted the time of the export as a change
            _write_schedules(data_dir, rows)
        if not res.get("ok"):
            if tell and alert_failed:
                alert_failed("backup_failed", str(r.get("nodeId") or ""), name, f"The configuration backup of {name} failed: {res.get('error')}", _now_iso())
            return "failed"
        if changed and cur.get("alertOnDrift", True) and alert_changed:
            alert_changed("config_changed", str(r.get("nodeId") or ""), name, f"The configuration of {name} changed ({res['file']})", _now_iso())
        return "changed" if changed else "ok"
    finally:
        with _SCHEDULES_LOCK:
            _RUNNING_BACKUPS.discard((home, str(r.get("id"))))


_schedules_started = False


def start_config_backup_scheduler(data_dir: Path, stop: threading.Event, notify: Callable[..., Any] | None = None, log: Callable[[str], None] = print) -> None:
    global _schedules_started
    if _schedules_started:
        return
    _schedules_started = True

    def loop() -> None:
        while not stop.wait(_SCHEDULE_CHECK_SEC):
            try:
                run_due_config_backups(data_dir, notify)
            except Exception as exc:
                log(f"Scheduled configuration backups failed: {exc}")

    threading.Thread(target=loop, name="config-backup-scheduler", daemon=True).start()


# ---------------------------------------------------------------------------
# 5. In-App GitHub Release Update Checker
# ---------------------------------------------------------------------------
_update_cache: dict[str, Any] = {"ts": 0.0, "data": None}


def _parse_semver(tag: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", str(tag or ""))
    return tuple(int(x) for x in nums[:4]) if nums else (0,)


def update_check_failed(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, urllib.error.HTTPError):
        return service_refused("GitHub", exc.code, exc.reason).refusal()
    why = str(getattr(exc, "reason", None) or exc)
    return KeyedError("v60WrFailed", f"GitHub did not answer: {why}", {"vendor": "GitHub", "detail": why}).refusal()


def check_github_update(current_version: str, force: bool = False) -> dict[str, Any]:
    now = time.time()
    if not force and _update_cache["data"] and (now - _update_cache["ts"]) < 1800:
        res = dict(_update_cache["data"])
        res["currentVersion"] = current_version
        res["updateAvailable"] = _parse_semver(res.get("latestVersion", "")) > _parse_semver(current_version)
        return res

    url = "https://api.github.com/repos/stsfin/lannoc/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"LAN-NOC/{current_version}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            rel = json.loads(resp.read().decode("utf-8", errors="replace"))
        tag = str(rel.get("tag_name") or "").lstrip("v")
        assets = rel.get("assets") if isinstance(rel.get("assets"), list) else []
        win_url = ""
        for a in assets:
            # The release also holds the RMM agent as .exe files.
            if isinstance(a, dict) and str(a.get("name") or "").startswith("LAN-NOC-Setup-") and str(a["name"]).endswith(".exe"):
                win_url = str(a.get("browser_download_url") or "")
                break
        data = {
            "ok": True,
            "currentVersion": current_version,
            "latestVersion": tag,
            "updateAvailable": _parse_semver(tag) > _parse_semver(current_version),
            "releaseName": str(rel.get("name") or f"v{tag}"),
            "releaseUrl": str(rel.get("html_url") or "https://github.com/stsfin/lannoc/releases"),
            "publishedAt": str(rel.get("published_at") or ""),
            "notes": str(rel.get("body") or "")[:1500],
            "windowsInstallerUrl": win_url,
        }
        _update_cache["ts"] = now
        _update_cache["data"] = data
        return data
    except Exception as exc:
        return {"currentVersion": current_version, "latestVersion": current_version, "updateAvailable": False, **update_check_failed(exc)}



# ---------------------------------------------------------------------------
# 3. One-Click Config Export / Import Migration Bundle
# ---------------------------------------------------------------------------
SECRET_KEY_TOKENS = ("pass", "password", "secret", "token", "apikey", "api_key", "key", "webhook", "hash", "salt", "community", "credential", "cookie", "dsn")


_SECRET_NAMES = frozenset(("pin", "auth", "authorization", "psk"))
_NOT_SECRET = ("keyword", "keyboard", "hotkey")
_URL_LOGIN = re.compile(r"(?<=://)[^/?#@\s]+@")
_URL_SECRET = re.compile(r"([?&][^=&#\s]*(?:token|key|pass|secret|auth|sig)[^=&#\s]*=)[^&#\s]+", re.IGNORECASE)


def _is_secret(name: Any) -> bool:
    low = str(name).lower()
    return low in _SECRET_NAMES or (any(tok in low for tok in SECRET_KEY_TOKENS) and not any(x in low for x in _NOT_SECRET))


def _clean_text(text: str) -> str:
    """A text without the sign-in details that an address in it may hold."""
    return _URL_SECRET.sub(r"\1", _URL_LOGIN.sub("", text)) if "://" in text else text


def _strip_secrets(obj: Any, secret: bool = False) -> Any:
    """obj without its secrets; secret: obj itself stands under the name of one."""
    if isinstance(obj, dict):
        return {k: _strip_secrets(v, secret or _is_secret(k)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [] if secret else [_strip_secrets(x) for x in obj]
    if isinstance(obj, str):
        return "" if secret else _clean_text(obj)
    return obj


def export_config_bundle(
    app_version: str,
    topo: dict[str, Any],
    settings: dict[str, Any],
    data_dir: Path,
    include_secrets: bool = False,
) -> dict[str, Any]:
    racks_p = Path(data_dir) / "racks.json"
    wol_p = Path(data_dir) / "wol-automation.json"
    racks, wol = _read_json(racks_p, None), _read_json(wol_p, None)
    safe_settings = dict(settings) if include_secrets else _strip_secrets(settings)
    return {
        "ok": True,
        "format": "lan-noc-bundle-v1",
        "version": app_version,
        "exportedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "includesSecrets": bool(include_secrets),
        "topology": topo,
        "settings": safe_settings,
        "racks": racks,
        "wolAutomation": wol,
    }


_ADDRESS = re.compile(r"^(?:host|ip|url|address|server|endpoint|domain|port)$|(?:Host|Ip|IP|Url|URL|Address|Server|Endpoint|Domain|_host|_ip|_url|_address|_server|_endpoint)$")


def _moved(new: dict[str, Any], old: dict[str, Any], secret_name: str = "") -> bool:
    """Whether an address in new is another one than in old. With secret_name only the address that shares its first letters
    counts, as truenasUrl for truenasApiKey: the settings hold many services side by side."""
    for k, v in new.items():
        m = _ADDRESS.search(str(k))
        if not m or isinstance(v, (dict, list, bool)) or v in ("", None) or (secret_name and not (m.start() and secret_name.startswith(str(k)[:m.start()]))):
            continue
        was = old.get(k)
        if was not in ("", None) and str(v) not in (str(was), _clean_text(str(was))):
            return True
    return False


def _fill_secrets(new: Any, old: Any, secret: bool = False, moved: bool = False, top: bool = False) -> Any:
    """new with the secrets that are empty in it taken from old: at any depth, and in lists from the entry with the same id
    or else the same address and name. Never when the address beside a secret is a new one: the file could name any server,
    and the saved password would be sent there."""
    if isinstance(new, dict) and isinstance(old, dict):
        moved = moved or (not top and _moved(new, old))
        out = {}
        for k, v in new.items():
            sec, was = secret or _is_secret(k), old.get(k)
            if sec and v in ("", [], {}):
                out[k] = v if not was or moved or (top and _moved(new, old, str(k))) else was
            else:
                out[k] = _fill_secrets(v, was, sec, moved)
        return out
    if isinstance(new, list) and isinstance(old, list):
        entries = [x for x in old if isinstance(x, dict)]

        def match(item: dict[str, Any]) -> dict[str, Any] | None:
            if item.get("id"):
                return next((x for x in entries if x.get("id") == item["id"]), None)
            who = [item.get(k) for k in ("host", "ip", "url", "target", "name")]
            return next((x for x in entries if any(who) and [x.get(k) for k in ("host", "ip", "url", "target", "name")] == who), None)
        return [_fill_secrets(x, match(x), secret, moved) if isinstance(x, dict) else x for x in new]
    if isinstance(new, str) and isinstance(old, str) and not moved and new != old and new == _clean_text(old):
        return old
    return new


def merge_bundle_settings(current: dict[str, Any], imported: dict[str, Any]) -> None:
    """Puts the settings of a bundle into the current ones. A bundle exported without secrets has them empty: those that are
    saved here stay, except where the bundle names another address for them."""
    for k, v in _fill_secrets(imported, dict(current), top=True).items():
        old = current.get(k)
        if isinstance(v, dict) and isinstance(old, dict):
            current[k] = {**old, **{sk: sv for sk, sv in v.items() if sv != "" or sk not in old or _is_secret(sk)}}
        else:
            current[k] = v


def put_settings_back(current: dict[str, Any], saved: dict[str, Any]) -> None:
    """merge_bundle_settings(), but the Admin PIN of this server stays: the one in the file may be long forgotten."""
    pin = (current.get("security") or {}).get("pinHash")
    merge_bundle_settings(current, saved)
    if pin:
        current["security"] = {**(current.get("security") or {}), "pinHash": pin}


def validate_and_extract_bundle(bundle: Any) -> tuple[dict[str, Any] | None, dict[str, Any] | None, Any, Any]:
    """The map, the settings, the racks and the wake schedules of a bundle; None for what is not in it."""
    if not isinstance(bundle, dict) or not any(isinstance(bundle.get(k), dict) for k in ("topology", "settings")):
        raise KeyedError("bundleErrFile", "This is no bundle from Z9 Control Center.")
    topo = checked_map(bundle["topology"]) if bundle.get("topology") is not None else None
    settings = bundle.get("settings") if isinstance(bundle.get("settings"), dict) else None
    racks = bundle.get("racks") if isinstance(bundle.get("racks"), (dict, list)) else None
    wol = bundle.get("wolAutomation") if isinstance(bundle.get("wolAutomation"), dict) else None
    return topo, settings, racks, wol


# Moved to their own modules; kept importable from here.
from lannoc_ansible import build_ansible_ini, build_ansible_inventory  # noqa: E402,F401
from lannoc_dashboard_profiles import ALL_TABS, load_profiles, save_profiles  # noqa: E402,F401
