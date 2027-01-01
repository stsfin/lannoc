"""The made-up customers, endpoints, tickets and logs of the enterprise demo (z9_demo_map.py).

Everything has an id that begins with "demo-", so it can be taken out again without touching anything real. The demo adds it
only to a server without customers and endpoints of its own. Nobody checks in for these endpoints: is_agent_online() goes by the
time of the last check-in, which lies ahead for those that are shown as online.
"""
from __future__ import annotations

import datetime
import secrets
import time
from pathlib import Path
from typing import Any

import z9_enterprise_store as _desk
import z9_packet_storm as _storm
import z9_rmm_filevault as _filevault
import z9_session_log as _slog
from z9_rmm_store import _load_state, _save_state, _sha256_hex, _STATE_LOCK, os_kind
from z9_rmm_endpoint_tools import _LOCK, _read_json, _write_json

PREFIX = "demo-"
AHEAD_SEC = 10 * 365 * 86400
GB = 2 ** 30

_CUSTOMERS = (("demo-cust-hq", "Example Manufacturing", "HQ Campus"), ("demo-cust-branch", "Example Retail", "Branch Office"))


def _ago(minutes: float) -> str:
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=minutes)).isoformat()


def _is_demo(value: Any) -> bool:
    return str(value or "").startswith(PREFIX)


_PROGRAMS = {
    "windows": (("7-Zip 24.09 (x64)", "24.09", "Igor Pavlov"), ("Git", "2.52.0", "The Git Development Community"), ("Google Chrome", "143.0.7499.110", "Google LLC"),
                ("LibreOffice 25.8", "25.8.3.2", "The Document Foundation"), ("Microsoft Edge", "143.0.3650.80", "Microsoft Corporation"),
                ("Mozilla Firefox", "146.0", "Mozilla"), ("Notepad++ (64-bit x64)", "8.8.8", "Notepad++ Team"), ("VLC media player", "3.0.21", "VideoLAN")),
    "macos": (("Firefox", "146.0", "Mozilla"), ("GIMP", "3.0.6", "The GIMP Team"), ("LibreOffice", "25.8.3", "The Document Foundation")),
    "linux": (("nginx", "1.24.0", "Ubuntu Developers"), ("openssh-server", "9.6p1", "Ubuntu Developers"), ("postgresql-16", "16.11", "Ubuntu Developers")),
}
_SERVICES = {"windows": ("Spooler", "WinDefend", "wuauserv"), "macos": (), "linux": ("cron", "nginx", "ssh")}


def _endpoint(aid: str, hostname: str, customer: int, system: str, ip: str, maker: str, model: str, *, server: bool = False, online: bool = True,
              features: tuple[str, ...] = (), encrypted: bool | None = None, telemetry: dict[str, Any] | None = None, **more: Any) -> dict[str, Any]:
    cid, name, site = _CUSTOMERS[customer]
    now = time.time()
    seen = 1 if online else 3 * 1440
    kind = os_kind(system)
    load = {"cpu_pct": 4.0 + len(aid + model) % 13, "mem_pct": 31.0 + len(hostname + model) * 7 % 29, "mem_total_mb": 16384, **(telemetry or {})}
    load["mem_used_mb"] = round(load["mem_total_mb"] * load["mem_pct"] / 100)
    return {
        "agent_id": PREFIX + aid, "hostname": hostname, "customer_id": cid, "customer_name": name, "site": site,
        "device_role": "server" if server else "workstation", "os": kind, "os_version": system, "arch": "x86_64", "agent_version": "6.2.1",
        "ip": ip, "serial": f"DEMO-{aid.upper()}", "serial_number": f"DEMO-{aid.upper()}", "manufacturer": maker, "model": model,
        "form_factor": "server" if server else "desktop",
        # Nobody knows either of them, so no program can report as this endpoint.
        "token_hash": _sha256_hex(secrets.token_hex(32)), "signing_key": secrets.token_hex(32),
        "demo": True, "revoked": False, "rd_require_consent": True,
        "capabilities": {"read_only_telemetry": True, "remote_exec": True, "allow_unattended_rd": False}, "features": list(features),
        "disk_config": {"win_drives": [], "extra_mounts": [], "exclude_mounts": []},
        "custom_fields": {}, "alerts": [], "artifacts": [], "activity_log": [], "blocked_updates": [], "onboarded_rules": [],
        "registered_at": _ago(60 * 24 * 40), "enrolled_via": "demo",
        "last_seen_ts": now + AHEAD_SEC if online else now - seen * 60, "last_seen": _ago(seen),
        "inventory": {"software": [{"name": n, "version": v, "publisher": by, "source": "", "installed": _ago(1440 * (20 + 9 * i))[:10], "uid": "", "uninstallable": False}
                                   for i, (n, v, by) in enumerate(_PROGRAMS[kind])], "software_scanned_at": _ago(seen),
                      "encryption": {"status": {True: "encrypted", False: "unencrypted", None: "unknown"}[encrypted]}},
        "telemetry": {"uptime_sec": 5 * 86400, "services": [{"name": s, "status": "running"} for s in _SERVICES[kind]], "pending_updates": 0,
                      "security_updates": 0, "available_updates": [], "antivirus_active": True, "bitlocker_active": encrypted, "reboot_pending": False,
                      "logged_in_users": [], "user_accounts": [], "reported_at": _ago(seen), **load},
        **more,
    }


def _disk(mount: str, total: int, used_pct: float) -> dict[str, Any]:
    return {"mount": mount, "total_gb": total, "free_gb": round(total * (100 - used_pct) / 100), "used_pct": used_pct}


def _endpoints() -> list[dict[str, Any]]:
    updates = [{"id": "demo-kb-1", "title": "Example security update for Windows", "severity": "security"},
               {"id": "demo-kb-2", "title": "Example driver update", "severity": "optional"}]
    cache = {"running": True, "error": "", "used_bytes": 212 * GB, "from_cache_bytes": 640 * GB, "from_internet_bytes": 145 * GB}
    return [
        _endpoint("fs01", "HQ-FS-01", 0, "Windows Server 2025", "10.10.10.31", "HPE", "ProLiant DL360", server=True, encrypted=True,
                  features=("update-cache", "network-probe", "usb-log"), update_cache={"enabled": True, "max_gb": 500},
                  telemetry={"disks": [_disk("C:", 240, 46), _disk("D:", 8000, 71)], "update_cache": cache}),
        _endpoint("web01", "HQ-WEB-01", 0, "Ubuntu 24.04", "10.10.10.32", "HPE", "ProLiant DL360", server=True, encrypted=False,
                  features=("usb-log",), telemetry={"disks": [_disk("/", 100, 88)], "reboot_pending": True, "reboot_reasons": ["linux-base"]}),
        _endpoint("ws01", "ENG-WS-01", 0, "Windows 11 Pro", "10.10.20.101", "Dell", "Precision 3680", encrypted=True, features=("usb-log",), usb_log=True,
                  telemetry={"cpu_pct": 71.0, "mem_pct": 83.0, "disks": [_disk("C:", 1000, 93)], "available_updates": updates, "pending_updates": 2, "security_updates": 1}),
        _endpoint("lap02", "ENG-LAPTOP-02", 0, "Windows 11 Pro", "10.10.20.102", "Lenovo", "ThinkPad T14", encrypted=False, features=("usb-log",),
                  telemetry={"disks": [_disk("C:", 512, 38)], "bitlocker_active": False}),
        _endpoint("mac01", "DESIGN-MAC-01", 0, "macOS 26", "10.10.30.60", "Apple", "MacBook Pro", encrypted=True, features=("usb-log",),
                  telemetry={"disks": [_disk("/", 1000, 55)]}, arch="aarch64"),
        _endpoint("pos01", "BRANCH-POS-01", 1, "Windows 11 Pro", "10.20.0.50", "HP", "EliteDesk 800", encrypted=True, features=("usb-log",), usb_log=True,
                  telemetry={"disks": [_disk("C:", 256, 61)]}),
        _endpoint("mac02", "BRANCH-MAC-02", 1, "macOS 15", "10.20.2.61", "Apple", "Mac mini", online=False, encrypted=False,
                  telemetry={"disks": [_disk("/", 512, 40)], "bitlocker_active": False}, arch="aarch64"),
    ]


def _tickets() -> list[dict[str, Any]]:
    def ticket(n: int, title: str, text: str, status: str, priority: str, customer: int, endpoint: str = "", host: str = "", who: str = "", age: float = 60, notes: tuple[tuple[str, str], ...] = ()) -> dict[str, Any]:
        cid, name, site = _CUSTOMERS[customer]
        return {"id": f"{PREFIX}{n}", "title": title, "description": text, "status": status, "priority": priority, "assignee": who, "customer_id": cid,
                "customer_name": name, "site": site, "agent_id": PREFIX + endpoint if endpoint else "", "hostname": host, "source": "manual", "external_id": "",
                "sla_due_at": _ago(-60 * 24 * 30), "sla_breached": False, "created_by": "demo", "created_at": _ago(age), "updated_at": _ago(age / 2),
                "notes": [{"id": f"{PREFIX}note-{n}-{i}", "author": by, "text": said, "at": _ago(age * (len(notes) - i) / (len(notes) + 1))} for i, (by, said) in enumerate(notes)]}
    ada, bo = "Ada Example", "Bo Example"
    return [
        ticket(1, "Drive C: almost full", "93 % of the drive is in use.", "open", "high", 0, "ws01", "ENG-WS-01", age=35),
        ticket(2, "Turn on BitLocker", "The laptop is not encrypted yet.", "in_progress", "medium", 0, "lap02", "ENG-LAPTOP-02", ada, 300, (("Sam User", "I am in the office until four."), (ada, "Planned with the user for today."))),
        ticket(3, "Boardroom display stays dark", "The display on the third floor does not answer.", "pending", "low", 0, who=ada, age=1500, notes=((ada, "The cable is broken. A new one is ordered."), (bo, "It arrives on Thursday."))),
        ticket(4, "Card reader is not found", "Stopped working after a restart.", "open", "critical", 1, "pos01", "BRANCH-POS-01", age=20),
        ticket(5, "New Mac for the shop", "Set up and handed over.", "closed", "medium", 1, "mac02", "BRANCH-MAC-02", ada, 6000),
        ticket(6, "Wi-Fi is slow in the lab", "Only in the afternoon, near the window.", "in_progress", "medium", 0, who=bo, age=700,
               notes=(("Sam User", "It began last week."), (bo, "Two access points use the same channel."), (bo, "Changed the channel. Watching it until tomorrow."))),
        ticket(7, "Web server needs a restart", "A new kernel is installed. Restart it outside working hours.", "pending", "medium", 0, "web01", "HQ-WEB-01", bo, 900,
               ((bo, "Agreed with the customer: tonight after ten."),)),
        ticket(8, "Printer prints empty pages", "The printer at the reception.", "resolved", "low", 1, who=ada, age=2600, notes=((ada, "Changed the toner. A test page looks good."),)),
        ticket(9, "New colleague starts on Monday", "Needs a laptop, an account and access to the shared folders.", "open", "medium", 0, age=140),
        ticket(10, "Shared folder was not reachable", "All of the design team was affected.", "resolved", "high", 0, "fs01", "HQ-FS-01", bo, 4300,
               (("Sam User", "Nobody can open the drawings."), (bo, "The file service had stopped. It runs again."), ("Sam User", "Works, thank you!"))),
    ]


def _usb_events() -> list[dict[str, Any]]:
    rows = (("ws01", "attached", "Example USB stick 64 GB", 190), ("ws01", "detached", "Example USB stick 64 GB", 180), ("pos01", "detached", "Example card reader", 25), ("ws01", "attached", "Example headset", 12))
    return [{"id": f"{PREFIX}usb-{i}", "agent_id": PREFIX + aid, "vid": "", "pid": "", "serial": "", "product": product, "user": "", "action": action, "ts": _ago(age)}
            for i, (aid, action, product, age) in enumerate(rows)]


def _sessions() -> list[dict[str, Any]]:
    rows = (("rd", "ws01", "ENG-WS-01", "Remote support", 1400, 11), ("rd", "sos", "EXAMPLE-MAC", "Support with a PIN", 420, 9), ("rd", "pos01", "BRANCH-POS-01", "Card reader", 15, 6))
    now, out = time.time(), []
    for i, (kind, aid, host, reason, age, length) in enumerate(rows):
        start = now - age * 60
        out.append({"id": f"{PREFIX}session-{i}", "kind": kind, "agent_id": PREFIX + aid, "hostname": host, "operator": "Ada Example", "started_ts": start,
                    "started_at": _ago(age), "status": "ended", "reason": reason, "require_consent": True, "ended_ts": start + length * 60, "ended_at": _ago(age - length), "duration_sec": length * 60})
    return out


def _storms() -> list[dict[str, Any]]:
    return [{"id": f"{PREFIX}storm-1", "ts": _ago(2900), "device_id": "HQ-IDF-2F-SW01 (PoE+)", "interface": "1/1/17", "bcast_pps": 14200.0, "mcast_pps": 310.0,
             "last_seen": time.time() - 2895 * 60, "isolation_status": "port_on", "approved_by": "Ada Example", "approved_at": _ago(2890)}]


def _rows(path: Path) -> list[dict[str, Any]]:
    rows = _read_json(path, [])
    return [r for r in rows if isinstance(r, dict) and not _is_demo(r.get("id"))] if isinstance(rows, list) else []


def _logs(data_dir: Path, usb: list[dict[str, Any]], storms: list[dict[str, Any]], sessions: list[dict[str, Any]], posture: dict[str, Any]) -> None:
    """Puts these in the place of the logs of the demo. What is real stays; a file that would stay the same is not written."""
    for lock, path, new in ((_LOCK, data_dir / "rmm_usb_events.json", usb), (_storm._LOCK, _storm._storm_path(data_dir), storms)):
        with lock:
            rows = _rows(path)
            if new or path.exists() and len(rows) != len(_read_json(path, [])):
                _write_json(path, new + rows)
    with _LOCK:
        path = _filevault._fv_path(data_dir)
        db = _read_json(path, {})
        if posture or any(map(_is_demo, db)):
            _write_json(path, {**{k: v for k, v in db.items() if not _is_demo(k)}, **posture})
    with _slog._LOCK:
        had = _slog._load(data_dir)
        real = [e for e in had if not _is_demo(e.get("id"))]
        if sessions or len(real) != len(had):
            _slog._save(data_dir, sessions + real)


def remove(data_dir: Path) -> None:
    """Takes everything of the demo out again."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        agents = {k: v for k, v in (st.get("agents") or {}).items() if not _is_demo(k)}
        customers = [c for c in st.get("customers") or [] if not _is_demo(c.get("id"))]
        if len(agents) != len(st.get("agents") or {}) or len(customers) != len(st.get("customers") or []):
            st.update(agents=agents, customers=customers)
            _save_state(data_dir, st)
    with _desk._STATE_LOCK:
        desk = _desk._load_state(data_dir)
        tickets = [t for t in desk.get("tickets") or [] if not _is_demo(t.get("id"))]
        if len(tickets) != len(desk.get("tickets") or []):
            desk["tickets"] = tickets
            _desk._save_state(data_dir, desk)
    _logs(data_dir, [], [], [], {})


def add(data_dir: Path) -> bool:
    """False on a server that has customers, endpoints or tickets of its own: they are not mixed with made-up ones."""
    remove(data_dir)
    with _desk._STATE_LOCK:
        if _desk._load_state(data_dir).get("tickets"):
            return False
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if st.get("agents") or st.get("customers"):
            return False
        st["customers"] = [{"id": cid, "name": name, "sites": [site], "contact": "", "notes": "", "updated_at": _ago(1)} for cid, name, site in _CUSTOMERS]
        st["agents"] = {e["agent_id"]: e for e in _endpoints()}
        _save_state(data_dir, st)
    with _desk._STATE_LOCK:
        desk = _desk._load_state(data_dir)
        desk["tickets"] = _tickets() + (desk.get("tickets") or [])
        _desk._save_state(data_dir, desk)
    known = {"recovery_key": "", "key_hint": "", "sip_enabled": True, "gatekeeper_enabled": True, "updated_at": _ago(60)}
    _logs(data_dir, _usb_events(), _storms(), _sessions(), {
        PREFIX + "mac01": {**known, "agent_id": PREFIX + "mac01", "filevault_enabled": True, "firewall_enabled": True, "mdm_enrolled": True, "mdm_vendor": "mdm.example.com"},
        PREFIX + "mac02": {**known, "agent_id": PREFIX + "mac02", "filevault_enabled": False, "firewall_enabled": False, "mdm_enrolled": False, "mdm_vendor": ""}})
    return True
