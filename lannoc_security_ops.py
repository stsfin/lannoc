#!/usr/bin/env python3
"""Z9 Control Center Phase 28.2 & 28.6 — Ransomware Canary Detection + Automatic Network
Isolation ("Isolate Host") and Device Audit Timeline ("What Changed?" Diff History).
"""
from __future__ import annotations

import json
import re
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()
_HOST_RE = re.compile(r"^[A-Za-z0-9._:-]{1,253}$")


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


# ── 28.2 Ransomware Canary Detection & Network Isolation ("Isolate Host") ────
def build_isolate_host_script(os_kind: str, isolate: bool, server_host: str, server_port: int = 443) -> tuple[str | None, str]:
    """Generate OS-specific firewall lockdown script that blocks ALL LAN/WAN traffic
    EXCEPT the Z9 Control Center server (so techs can still connect and remediate)."""
    sh = str(server_host or "").strip()
    if isolate and (not sh or not _HOST_RE.match(sh)):
        return None, "Valid Z9 server_host is required before isolating a host"
    port = max(1, min(65535, int(server_port or 443)))
    os_l = str(os_kind or "linux").strip().lower()

    if "win" in os_l:
        if isolate:
            sh_esc = sh.replace("'", "''")
            ps = (
                "$ErrorActionPreference='SilentlyContinue'\n"
                "Get-NetFirewallRule -DisplayName 'Z9_Isolate_*' | Remove-NetFirewallRule\n"
                f"$ips = @('{sh_esc}')\n"
                f"try {{ $ips = @([System.Net.Dns]::GetHostAddresses('{sh_esc}') | Where-Object {{ $_.AddressFamily -eq 'InterNetwork' }} | ForEach-Object {{ $_.IPAddressToString }}) }} catch {{}}\n"
                "if (-not $ips.Count) { $ips = @('" + sh_esc + "') }\n"
                "New-NetFirewallRule -DisplayName 'Z9_Isolate_AllowServer' -Direction Outbound -Action Allow -Protocol TCP -RemoteAddress $ips -RemotePort " + str(port) + " | Out-Null\n"
                "New-NetFirewallRule -DisplayName 'Z9_Isolate_AllowDNS' -Direction Outbound -Action Allow -Protocol UDP -RemotePort 53 | Out-Null\n"
                "Set-NetFirewallProfile -Profile Domain,Public,Private -Enabled True -DefaultInboundAction Block -DefaultOutboundAction Block\n"
                "Write-Output 'OK:isolated'\n"
            )
            return "powershell", ps
        ps = (
            "$ErrorActionPreference='SilentlyContinue'\n"
            "Get-NetFirewallRule -DisplayName 'Z9_Isolate_*' | Remove-NetFirewallRule\n"
            "Set-NetFirewallProfile -Profile Domain,Public,Private -DefaultOutboundAction Allow\n"
            "Write-Output 'OK:unisolated'\n"
        )
        return "powershell", ps

    if "mac" in os_l or "darwin" in os_l:
        if isolate:
            sh_c = (
                "#!/usr/bin/env bash\nset -e\n"
                "cat <<EOF > /etc/pf.z9_isolate.conf\n"
                "set skip on lo0\n"
                "block drop all\n"
                f"pass out proto tcp to {sh} port {port} keep state\n"
                "pass out proto udp to any port 53 keep state\n"
                "EOF\n"
                "pfctl -f /etc/pf.z9_isolate.conf -e 2>/dev/null || true\n"
                "echo OK:isolated\n"
            )
            return "bash", sh_c
        return "bash", "#!/usr/bin/env bash\npfctl -f /etc/pf.conf 2>/dev/null || true\nrm -f /etc/pf.z9_isolate.conf\necho OK:unisolated\n"

    # Linux iptables isolation
    if isolate:
        sh_c = (
            "#!/usr/bin/env bash\nset -e\n"
            "iptables -N Z9_ISOLATE 2>/dev/null || iptables -F Z9_ISOLATE\n"
            "iptables -A Z9_ISOLATE -o lo -j ACCEPT\n"
            "iptables -A Z9_ISOLATE -m state --state ESTABLISHED,RELATED -j ACCEPT\n"
            f"iptables -A Z9_ISOLATE -p tcp -d '{sh}' --dport {port} -j ACCEPT\n"
            "iptables -A Z9_ISOLATE -p udp --dport 53 -j ACCEPT\n"
            "iptables -A Z9_ISOLATE -j DROP\n"
            "iptables -C OUTPUT -j Z9_ISOLATE 2>/dev/null || iptables -I OUTPUT 1 -j Z9_ISOLATE\n"
            "echo OK:isolated\n"
        )
        return "bash", sh_c
    return "bash", "#!/usr/bin/env bash\niptables -D OUTPUT -j Z9_ISOLATE 2>/dev/null || true\niptables -F Z9_ISOLATE 2>/dev/null || true\niptables -X Z9_ISOLATE 2>/dev/null || true\necho OK:unisolated\n"


CANARY_MARKER = "Z9-CANARY-TRIPWIRE-DO-NOT-MODIFY"
CANARY_WIN_PATH = "C:\\Users\\Public\\Documents\\.z9_canary\\00_z9_canary_finance.docx"
CANARY_POSIX_PATH = "/var/tmp/.z9_canary/00_z9_canary_finance.docx"
CANARY_CHECK_INTERVAL_SEC = 300
_CANARY_SAFE_RE = re.compile(r"[^A-Za-z0-9 _.-]")


def canary_path(os_kind: str) -> str:
    return CANARY_WIN_PATH if "win" in str(os_kind or "").lower() else CANARY_POSIX_PATH


def build_canary_deploy_script(os_kind: str) -> tuple[str, str]:
    os_l = str(os_kind or "linux").strip().lower()
    if "win" in os_l:
        ps = (
            "$dir = 'C:\\Users\\Public\\Documents\\.z9_canary'\n"
            "New-Item -ItemType Directory -Force -Path $dir | Out-Null\n"
            "(Get-Item $dir).Attributes = 'Hidden'\n"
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
    if "win" in str(os_kind or "").lower():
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
            }
        else:
            st.setdefault("isolated_agents", {}).pop(agent_id, None)
        _save(data_dir, st)
    return {"ok": True, "agent_id": agent_id, "isolated": isolated}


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
        return {"ok": True, "isolation": iso, "canary": canary, "canary_events": evs, "diffs": diffs}
    return {
        "ok": True,
        "isolated_agents": st.get("isolated_agents", {}),
        "canary_events": st.get("canary_events", [])[:50],
    }


# ── 28.6 Device Audit Timeline & "What Changed?" Diff History ────────────────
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
        "av_status": str(tel.get("av_status") or tel.get("antivirus") or "")[:64],
        "bitlocker_status": str(tel.get("bitlocker_status") or tel.get("disk_encryption") or "")[:64],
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
        if new_diffs or prev is None:
            _save(data_dir, st)
    return new_diffs
