#!/usr/bin/env python3
"""Z9 Control Center: ransomware canary, which endpoints are isolated, and the "What changed?" history of a device.
The firewall scripts that isolate a host are in lannoc_host_isolation.py."""
from __future__ import annotations

import json
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "z9_security_ops.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _load(data_dir: Path) -> dict[str, Any]:
    p = _store_path(data_dir)
    base: dict[str, Any] = {
        "isolated_agents": {},
        "canary_events": [],
        "device_snapshots": {},
        "device_diffs": {},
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


CANARY_MARKER = "Z9-CANARY-TRIPWIRE-DO-NOT-MODIFY"
CANARY_WIN_PATH = "C:\\Users\\Public\\Documents\\.z9_canary\\00_z9_canary_finance.docx"
CANARY_POSIX_PATH = "/var/tmp/.z9_canary/00_z9_canary_finance.docx"
CANARY_CHECK_INTERVAL_SEC = 300
_CANARY_SAFE_RE = re.compile(r"[^A-Za-z0-9 _.-]")


def _is_windows(os_name: str) -> bool:
    from lannoc_rmm_agent import os_kind
    return os_kind(os_name) == "windows"


def canary_path(os_kind: str) -> str:
    return CANARY_WIN_PATH if _is_windows(os_kind) else CANARY_POSIX_PATH


def build_canary_deploy_script(os_kind: str) -> tuple[str, str]:
    if _is_windows(os_kind):
        ps = (
            "$ErrorActionPreference='Stop'\n"
            "$dir = 'C:\\Users\\Public\\Documents\\.z9_canary'\n"
            "New-Item -ItemType Directory -Force -Path $dir | Out-Null\n"
            "(Get-Item -Force $dir).Attributes = 'Hidden'\n"
            f"Set-Content -Path \"$dir\\00_z9_canary_finance.docx\" -Value '{CANARY_MARKER}' -Force\n"
            "Write-Output 'OK:canary_deployed'\n"
        )
        return "powershell", ps
    return "bash", (
        "#!/usr/bin/env bash\nset -e\n"
        "mkdir -p /var/tmp/.z9_canary\n"
        f"printf '{CANARY_MARKER}\\n' > {CANARY_POSIX_PATH}\n"
        "echo OK:canary_deployed\n"
    )


def build_canary_check_script(os_kind: str) -> tuple[str, str]:
    """Report whether the canary file is still there and unchanged (`report_canary` via the RMM Scripting SDK
    that dispatch injects). Plain shell on Linux/macOS: a stock Mac has no working python3."""
    if _is_windows(os_kind):
        return "powershell", (
            f"$f = '{CANARY_WIN_PATH}'\n"
            "$p = [bool](Test-Path -LiteralPath $f -PathType Leaf)\n"
            "$c = ''\n"
            "if ($p) { try { $t = [IO.File]::ReadAllText($f); $c = $t.Substring(0, [Math]::Min(64, $t.Length)) } catch { $c = '<unreadable>' } }\n"
            "$ErrorActionPreference='Stop'\n"
            "if (-not $script:_lmCfg) { throw 'Agent config not found' }\n"
            "Invoke-RmmCallback @{ action='report_canary'; path=$f; present=$p; content=$c }\n"
            "Write-Output ('OK:canary present=' + $p)\n"
        )
    return "bash", (
        f"F='{CANARY_POSIX_PATH}'\n"
        "if [ -f \"$F\" ]; then P=true; C=$(head -c 64 \"$F\" 2>/dev/null | tr -cd 'A-Za-z0-9 _.-'); else P=false; C=''; fi\n"
        "_lannoc_cb \"{\\\"action\\\":\\\"report_canary\\\",\\\"path\\\":\\\"$F\\\",\\\"present\\\":$P,\\\"content\\\":\\\"$C\\\"}\" "
        "|| { echo 'callback to the server failed' >&2; exit 1; }\n"
        "echo \"OK:canary present=$P\"\n"
    )


def mark_canary_deployed(data_dir: Path, agent_id: str, os_kind: str) -> dict[str, Any]:
    """Remember that a canary was deployed so the background loop keeps checking it."""
    rec = {"path": canary_path(os_kind), "os": str(os_kind or "")[:32], "deployed_at": _now_iso(), "last_check_ts": 0.0, "tripped_at": ""}
    with _LOCK:
        st = _load(data_dir)
        st.setdefault("canaries", {})[agent_id] = rec
        _save(data_dir, st)
    return rec


def due_canary_checks(data_dir: Path, online_agent_ids: set[str], now: float | None = None, interval_sec: int = CANARY_CHECK_INTERVAL_SEC) -> list[tuple[str, str]]:
    """(agent_id, os) of online agents whose deployed, un-tripped canary is due a check; marks them as checked."""
    import time as _time

    now_ts = float(now if now is not None else _time.time())
    due: list[tuple[str, str]] = []
    with _LOCK:
        st = _load(data_dir)
        for aid, c in (st.get("canaries") or {}).items():
            if aid not in online_agent_ids or c.get("tripped_at"):
                continue
            if now_ts - float(c.get("last_check_ts") or 0) >= interval_sec:
                c["last_check_ts"] = now_ts
                due.append((aid, str(c.get("os") or "")))
        if due:
            _save(data_dir, st)
    return due


def evaluate_canary_report(data_dir: Path, agent_id: str, hostname: str, body: dict[str, Any]) -> dict[str, Any]:
    """A canary that is missing (renamed / deleted) or no longer holds the marker counts as tripped.
    Records one canary event per trip; deploying the canary again re-arms it."""
    present = body.get("present") in (True, "true", "True", 1, "1")
    content = _CANARY_SAFE_RE.sub("", str(body.get("content") or "")).strip()
    tripped = (not present) or content != CANARY_MARKER
    with _LOCK:
        st = _load(data_dir)
        c = (st.get("canaries") or {}).get(agent_id)
        if c is None:
            return {"ok": True, "tripped": False, "ignored": "no canary deployed"}
        c["last_report_at"] = _now_iso()
        if not tripped or c.get("tripped_at"):
            _save(data_dir, st)
            return {"ok": True, "tripped": tripped, "new_trip": False}
        c["tripped_at"] = c["last_report_at"]
        _save(data_dir, st)
    kind = "missing" if not present else "modified"
    path = str(body.get("path") or c.get("path") or "")[:200]
    what = "deleted or renamed" if kind == "missing" else "modified"
    res = record_canary_trip(data_dir, agent_id, hostname, f"{path} ({what})", auto_isolated=False)
    return {"ok": True, "tripped": True, "new_trip": True, "event": res["event"], "kind": kind, "path": path}


def set_isolation_state(data_dir: Path, agent_id: str, isolated: bool, reason: str = "", actor: str = "admin") -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
        if isolated:
            st.setdefault("isolated_agents", {})[agent_id] = {
                "isolated": True,
                "isolated_at": _now_iso(),
                "reason": str(reason or "Manual operator isolation")[:200],
                # The console translates the default reason; a reason the operator typed is shown as written.
                "reason_key": "" if reason else "v83IsoManualReason",
                "actor": str(actor or "admin")[:64],
                "applied_ts": time.time(),
            }
        else:
            st.setdefault("isolated_agents", {}).pop(agent_id, None)
        st.setdefault("isolation_errors", {}).pop(agent_id, None)
        _save(data_dir, st)
    return {"ok": True, "agent_id": agent_id, "isolated": isolated}


def set_isolation_error(data_dir: Path, agent_id: str, wanted: str, detail: str) -> None:
    """The firewall script failed: the host is as it was before, and the console says why."""
    with _LOCK:
        st = _load(data_dir)
        st.setdefault("isolation_errors", {})[agent_id] = {"wanted": wanted, "detail": str(detail or "").strip()[-400:], "at": _now_iso()}
        _save(data_dir, st)


def note_isolation_applied(data_dir: Path, agent_id: str) -> None:
    with _LOCK:
        st = _load(data_dir)
        rec = st.setdefault("isolated_agents", {}).get(agent_id)
        if rec:
            rec["applied_ts"] = time.time()
        st.setdefault("isolation_errors", {}).pop(agent_id, None)
        _save(data_dir, st)


def isolations_to_repeat(data_dir: Path, agents: list[dict[str, Any]], now: float) -> list[dict[str, Any]]:
    """Isolated Linux and macOS endpoints that restarted after their rules were set: the rules do not outlive a restart
    there. Windows keeps its rules."""
    with _LOCK:
        isolated = _load(data_dir).get("isolated_agents") or {}
    out = []
    for ag in agents:
        rec, uptime = isolated.get(str(ag.get("agent_id") or "")), (ag.get("telemetry") or {}).get("uptime_sec")
        if not rec or not rec.get("applied_ts") or not uptime or _is_windows(ag.get("os")):
            continue
        if float(ag.get("last_seen_ts") or now) - float(uptime) > float(rec["applied_ts"]) + 30:
            out.append(ag)
    return out


def record_canary_trip(data_dir: Path, agent_id: str, hostname: str, file_path: str, auto_isolated: bool = False) -> dict[str, Any]:
    ev = {
        "id": f"can_{secrets.token_hex(5)}",
        "agent_id": agent_id,
        "hostname": hostname or agent_id,
        "file_path": str(file_path or "")[:240],
        "auto_isolated": bool(auto_isolated),
        "detected_at": _now_iso(),
    }
    with _LOCK:
        st = _load(data_dir)
        st.setdefault("canary_events", []).insert(0, ev)
        st["canary_events"] = st["canary_events"][:200]
        if auto_isolated:
            st.setdefault("isolated_agents", {})[agent_id] = {
                "isolated": True,
                "isolated_at": ev["detected_at"],
                "reason": f"Auto-isolated: ransomware canary modified ({ev['file_path']})",
                "reason_key": "v84IsoCanaryReason",
                "reason_params": {"path": ev["file_path"]},
                "actor": "z9-canary",
            }
        _save(data_dir, st)
    return {"ok": True, "event": ev}


def get_security_ops_status(data_dir: Path, agent_id: str = "") -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
    if agent_id:
        iso = st.get("isolated_agents", {}).get(agent_id) or {"isolated": False}
        evs = [e for e in st.get("canary_events", []) if e.get("agent_id") == agent_id][:20]
        diffs = list(st.get("device_diffs", {}).get(agent_id) or [])[:50]
        canary = (st.get("canaries") or {}).get(agent_id)
        return {"ok": True, "isolation": iso, "isolation_error": (st.get("isolation_errors") or {}).get(agent_id), "canary": canary, "canary_events": evs, "diffs": diffs}
    return {
        "ok": True,
        "isolated_agents": st.get("isolated_agents", {}),
        "canary_events": st.get("canary_events", [])[:50],
    }


# --- What changed ---
_TRACKED_FIELDS: tuple[tuple[str, str], ...] = (
    ("os_version", "info"),
    ("ram_gb", "warn"),
    ("cpu_model", "warn"),
    ("ip", "info"),
    ("mac", "warn"),
    ("av_status", "critical"),
    ("bitlocker_status", "critical"),
    ("disk_count", "warn"),
    ("software_count", "info"),
)


def _on_off(value: Any) -> str:
    """The agents report antivirus and BitLocker as true, false or null (not known); the console translates on and off."""
    return "" if value is None else ("on" if value else "off")


def _extract_snapshot(tel: dict[str, Any]) -> dict[str, Any]:
    disks = tel.get("disks") if isinstance(tel.get("disks"), list) else []
    sw = tel.get("software") if isinstance(tel.get("software"), list) else []
    mem_mb = tel.get("mem_total_mb") or tel.get("memory_total_mb")
    ram_gb = round(float(mem_mb) / 1024.0, 1) if mem_mb else tel.get("ram_gb")
    return {
        "os_version": str(tel.get("os_version") or tel.get("os_pretty") or "")[:100],
        "ram_gb": ram_gb if ram_gb is not None else "",
        "cpu_model": str(tel.get("cpu_model") or "")[:100],
        "ip": str(tel.get("ip") or tel.get("primary_ip") or "")[:64],
        "mac": str(tel.get("mac") or "")[:32],
        "av_status": str(tel.get("av_status") or tel.get("antivirus") or _on_off(tel.get("antivirus_active")))[:64],
        "bitlocker_status": str(tel.get("bitlocker_status") or tel.get("disk_encryption") or _on_off(tel.get("bitlocker_active")))[:64],
        "disk_count": len(disks) if disks else "",
        "software_count": len(sw) if sw else "",
    }


def record_device_snapshot_and_diff(data_dir: Path, agent_id: str, hostname: str, telemetry: dict[str, Any]) -> list[dict[str, Any]]:
    if not agent_id or not isinstance(telemetry, dict):
        return []
    cur = _extract_snapshot(telemetry)
    new_diffs: list[dict[str, Any]] = []
    with _LOCK:
        st = _load(data_dir)
        snaps = st.setdefault("device_snapshots", {})
        prev = snaps.get(agent_id)
        if isinstance(prev, dict):
            ts = _now_iso()
            for field, sev in _TRACKED_FIELDS:
                ov = prev.get(field, "")
                nv = cur.get(field, "")
                if nv == "" or ov == "" or str(ov) == str(nv):
                    continue
                new_diffs.append({
                    "ts": ts,
                    "hostname": hostname or agent_id,
                    "field": field,
                    "old": ov,
                    "new": nv,
                    "severity": sev,
                })
            # Merge non-empty fields into stored snapshot
            merged = dict(prev)
            for k, v in cur.items():
                if v != "":
                    merged[k] = v
            snaps[agent_id] = merged
        else:
            snaps[agent_id] = cur
        if new_diffs:
            dl = st.setdefault("device_diffs", {}).setdefault(agent_id, [])
            for d in new_diffs:
                dl.insert(0, d)
            st["device_diffs"][agent_id] = dl[:100]
        if new_diffs or prev != snaps[agent_id]:  # also when a field is known for the first time
            _save(data_dir, st)
    return new_diffs
