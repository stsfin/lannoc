"""Settings of one endpoint: remote control on or off, its customer and place, notes, and which disks count."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from z9_rmm_command_queue import _take_back
from z9_rmm_store import _append_audit, _load_state, _save_state, _STATE_LOCK


def set_agent_capabilities(data_dir: Path, agent_id: str, remote_exec: bool, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Agent not found"}
        ag.setdefault("capabilities", {})["remote_exec"] = bool(remote_exec)
        ag["capabilities"]["read_only_telemetry"] = True
        if not remote_exec:
            # Nothing is sent to it any more: what waits would run whenever remote control is turned on again.
            for c in (st.get("commands") or {}).values():
                if c.get("agent_id") == agent_id:
                    _take_back(st, c, actor)
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "actor": actor,
            "action": "agent_capability_updated",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "remote_exec": bool(remote_exec),
        })
        return {"ok": True, "agent_id": agent_id, "capabilities": ag["capabilities"]}


def set_agent_location(data_dir: Path, agent_id: str, body: dict[str, Any], actor: str = "") -> dict[str, Any]:
    """Site, building, room/zone and floor/level of an endpoint, set in RMM. Empty values fall back to the
    linked map device in the console; only the keys present in `body` change."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Agent not found"}
        loc = dict(ag.get("location") or {}) if isinstance(ag.get("location"), dict) else {}
        if "customer_id" in body:
            cid = str(body.get("customer_id") or "").strip()[:64]
            if cid:
                cust = next((c for c in (st.get("customers") or []) if str(c.get("id") or "") == cid), None)
                if cust is None:
                    return {"ok": False, "error": "Unknown customer"}
                ag["customer_id"], ag["customer_name"] = cid, str(cust.get("name") or "")
            else:
                ag["customer_id"], ag["customer_name"] = "", ""
        if "site" in body:
            ag["site"] = str(body.get("site") or "").strip()[:64]
        for key in ("building", "room", "floor"):
            if key in body:
                val = str(body.get(key) or "").strip()[:64]
                if val:
                    loc[key] = val
                else:
                    loc.pop(key, None)
        ag["location"] = loc
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "action": "agent_location_updated",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "actor": actor,
            "site": ag.get("site", ""),
            "customer_id": ag.get("customer_id", ""),
            "location": loc,
        })
        return {"ok": True, "agent_id": agent_id, "customer_id": ag.get("customer_id", ""), "customer_name": ag.get("customer_name", ""),
                "site": ag.get("site", ""), "location": loc}


def set_agent_notes(data_dir: Path, agent_id: str, notes: Any, actor: str = "") -> dict[str, Any]:
    """What the technicians want to remember about this endpoint. The log says that it changed, not what it says."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Agent not found"}
        ag["notes"] = str(notes or "").strip()[:4000]
        _save_state(data_dir, st)
        _append_audit(data_dir, {"action": "agent_notes_updated", "agent_id": agent_id, "hostname": ag.get("hostname", ""), "actor": actor})
        return {"ok": True, "agent_id": agent_id, "notes": ag["notes"]}


def _mount_key(mount: Any) -> str:
    """A mount path compared loosely: "/srv/" == "/srv", and on Windows "c:\\" == "C:"."""
    m = str(mount or "").strip().replace("\\", "/")
    if len(m) in (2, 3) and m[1] == ":" and m[0].isalpha() and m[2:] in ("", "/"):
        return m[0].upper() + ":"
    return m.rstrip("/") or "/"


def _disk_numbers(disk: dict[str, Any]) -> dict[str, Any]:
    """A disk as the agent reported it, with its sizes and percentages as numbers: what is not a number is left out."""
    out = {}
    for k, v in disk.items():
        if str(k).endswith(("_pct", "_gb", "_mb", "_bytes")) or k == "pct":
            try:
                v = float(v) if not isinstance(v, bool) else math.nan
            except (TypeError, ValueError, OverflowError):
                continue
            if not math.isfinite(v):
                continue
            v = round(v, 2)
        out[k] = v
    return out


def _apply_disk_config(disks: Any, dc: Any, is_windows: bool) -> list[dict[str, Any]]:
    """Applies an endpoint's "Choose drives" setting to the disks its agent reported: excluded mounts are
    dropped, and on Windows only the chosen drive letters stay (none chosen = every drive the agent found).
    Agents add the extra mount paths themselves, since only they can measure them."""
    out = [_disk_numbers(d) for d in (disks if isinstance(disks, list) else []) if isinstance(d, dict)][:16]
    if not isinstance(dc, dict):
        return out
    excl = {_mount_key(m) for m in (dc.get("exclude_mounts") or []) if str(m).strip()}
    if excl:
        out = [d for d in out if _mount_key(d.get("mount")) not in excl]
    if is_windows:
        pick = {_mount_key(m) for m in (dc.get("win_drives") or []) if str(m).strip()}
        if pick:
            out = [d for d in out if _mount_key(d.get("mount")) in pick]
    return out


def set_agent_disk_config(
    data_dir: Path,
    agent_id: str,
    win_drives: list[str] | None = None,
    extra_mounts: list[str] | None = None,
    exclude_mounts: list[str] | None = None,
    actor: str = "admin",
) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Agent not found"}
        dc = ag.get("disk_config") if isinstance(ag.get("disk_config"), dict) else {}
        if win_drives is not None:
            clean_drv = sorted({
                f"{str(d).strip().upper()[0]}:"
                for d in win_drives
                if str(d).strip() and str(d).strip()[0].isalpha()
            })
            dc["win_drives"] = clean_drv
        if extra_mounts is not None:
            dc["extra_mounts"] = [str(m).strip()[:240] for m in extra_mounts if str(m).strip()][:32]
        if exclude_mounts is not None:
            dc["exclude_mounts"] = [str(m).strip()[:240] for m in exclude_mounts if str(m).strip()][:32]
        ag["disk_config"] = {
            "win_drives": dc.get("win_drives") or [],
            "extra_mounts": dc.get("extra_mounts") or [],
            "exclude_mounts": dc.get("exclude_mounts") or [],
        }
        # Show the change at once instead of after the next heartbeat.
        tel = ag.get("telemetry") if isinstance(ag.get("telemetry"), dict) else None
        if tel is not None and isinstance(tel.get("disks"), list):
            tel["disks"] = _apply_disk_config(tel["disks"], ag["disk_config"], str(ag.get("os") or "").lower().startswith("win"))
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "actor": actor,
            "action": "agent_disk_config_updated",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "disk_config": ag["disk_config"],
        })
        return {"ok": True, "agent_id": agent_id, "disk_config": ag["disk_config"]}


_BACKUP_SIGNATURES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Veeam Agent", ("veeam", "veeamagent", "veeamservice")),
    ("Acronis Cyber Protect", ("acronis",)),
    ("BorgBackup", ("borgbackup", "borg")),
    ("Restic", ("restic",)),
    ("Duplicati", ("duplicati",)),
    ("Backblaze", ("backblaze", "bztransmit")),
    ("Macrium Reflect", ("macrium",)),
    ("UrBackup", ("urbackup",)),
    ("Kopia", ("kopia",)),
    ("Cove Data Protection", ("backupfp", "cove data protection")),
    ("Datto", ("datto", "shadowsnap")),
    ("Synology Active Backup", ("active backup for business", "synology-backup", "synology active backup")),
    ("Nakivo", ("nakivo",)),
    ("Windows Server Backup", ("windows server backup",)),  # not its service "wbengine": every Windows has that
)


def detect_endpoint_backup(agent: dict[str, Any]) -> dict[str, Any]:
    """Detect known endpoint backup agents from reported software inventory or services."""
    if not isinstance(agent, dict):
        return {"detected": False, "provider": ""}
    inv = agent.get("inventory") if isinstance(agent.get("inventory"), dict) else {}
    tel = agent.get("telemetry") if isinstance(agent.get("telemetry"), dict) else {}
    sw_list = inv.get("software") or tel.get("software") or agent.get("installed_software") or []
    svc_inv = agent.get("service_inventory") if isinstance(agent.get("service_inventory"), dict) else {}
    svcs = svc_inv.get("services") if isinstance(svc_inv.get("services"), list) else []
    names: list[str] = []
    for item in sw_list if isinstance(sw_list, list) else []:
        if isinstance(item, dict):
            n = str(item.get("name") or item.get("display_name") or "").strip().lower()
            if n:
                names.append(n)
        elif isinstance(item, str) and item.strip():
            names.append(item.strip().lower())
    for s in svcs:
        if isinstance(s, dict):
            n = str(s.get("name") or s.get("display_name") or "").strip().lower()
            if n:
                names.append(n)
    for label, needles in _BACKUP_SIGNATURES:
        for nm in names:
            for needle in needles:
                if needle == "borg":
                    if nm == "borg" or nm.startswith("borg ") or nm.startswith("borg-"):
                        return {"detected": True, "provider": label}
                elif needle in nm:
                    return {"detected": True, "provider": label}
    return {"detected": False, "provider": ""}


def endpoint_backup_state(agent: dict[str, Any]) -> dict[str, Any]:
    """Effective backup state for an endpoint: manual override if set, else automatic inventory/service detection."""
    det = detect_endpoint_backup(agent)
    manual_flag = agent.get("backup_enabled") if isinstance(agent, dict) else None
    manual_prov = str((agent or {}).get("backup_provider") or "").strip()
    if manual_flag is True:
        return {
            "backed_up": True,
            "mode": "manual",
            "provider": manual_prov or det["provider"] or "Managed backup",
            "detected_provider": det["provider"],
        }
    if manual_flag is False:
        return {
            "backed_up": False,
            "mode": "manual",
            "provider": "",
            "detected_provider": det["provider"],
        }
    return {
        "backed_up": bool(det["detected"]),
        "mode": "auto",
        "provider": det["provider"],
        "detected_provider": det["provider"],
    }


def set_agent_backup_state(
    data_dir: Path,
    agent_id: str,
    backup_enabled: bool | None = None,
    backup_provider: str | None = None,
    actor: str = "admin",
) -> dict[str, Any]:
    """Set or clear an endpoint's manual backup state (True=backed up, False=not backed up, None=auto-detect)."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Agent not found"}
        if backup_enabled is None:
            ag.pop("backup_enabled", None)
        else:
            ag["backup_enabled"] = bool(backup_enabled)
        if backup_provider is not None:
            prov = str(backup_provider or "").strip()[:80]
            if prov:
                ag["backup_provider"] = prov
            else:
                ag.pop("backup_provider", None)
        eff = endpoint_backup_state(ag)
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "actor": actor,
            "action": "agent_backup_state_updated",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "backup_state": eff,
        })
        return {"ok": True, "agent_id": agent_id, "backup_state": eff}
