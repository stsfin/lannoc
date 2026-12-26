"""Flow blocks that run on an endpoint (free disk, temp files, services): their catalogue, scripts and a dry run."""
from __future__ import annotations

import json
from typing import Any


ENDPOINT_FLOW_BLOCKS: list[dict[str, Any]] = [
    {
        "type": "rmm_check_disk",
        "category": "endpoint_automation",
        "icon": "hard-drive",
        "label": "Check Disk Free %",
        "description": "Checks endpoint free disk space and routes to OK or FAIL if below threshold.",
        "default_cfg": {"agentId": "", "drive": "C:", "min_free_pct": 15},
        "ps_template": "$d=Get-PSDrive -Name '{drive_letter}' -EA SilentlyContinue; $pct=[math]::Round(($d.Free/($d.Used+$d.Free))*100,1); Write-Output \"FREE_PCT=$pct\"; if($pct -lt {min_free_pct}){{exit 1}}",
        "sh_template": "PCT=$(df -P / | awk 'NR==2{{gsub(/%/,\"\",$5); print 100-$5}}'); echo \"FREE_PCT=$PCT\"; [ \"$PCT\" -ge {min_free_pct} ]",
    },
    {
        "type": "rmm_clear_temp",
        "category": "endpoint_automation",
        "icon": "trash",
        "label": "Clear Temp & Cache",
        "description": "Deletes files older than the given days from the system temp folders.",
        "default_cfg": {"agentId": "", "older_than_days": 7},
        "ps_template": "$lim=(Get-Date).AddDays(-{older_than_days}); Get-ChildItem $env:TEMP,'C:\\Windows\\Temp' -Recurse -Force -EA SilentlyContinue | Where-Object {{!$_.PSIsContainer -and $_.LastWriteTime -lt $lim}} | Remove-Item -Force -EA SilentlyContinue; Write-Output 'TEMP_CLEARED'",
        "sh_template": "find /tmp/ -type f -mtime +{older_than_days} -delete 2>/dev/null; echo 'TEMP_CLEARED'",
    },
    {
        "type": "rmm_restart_service",
        "category": "endpoint_automation",
        "icon": "refresh-cw",
        "label": "Restart OS Service",
        "description": "Restarts a Windows Service or Linux systemd unit and verifies it is active.",
        "default_cfg": {"agentId": "", "service_name": "Spooler", "wait_seconds": 5},
        "ps_template": "Restart-Service -Name '{service_name}' -Force -EA Stop; Start-Sleep -Seconds {wait_seconds}; $s=(Get-Service -Name '{service_name}').Status; Write-Output \"SERVICE_STATUS=$s\"; if($s -ne 'Running'){{exit 1}}",
        "sh_template": "systemctl restart '{service_name}' && sleep {wait_seconds} && systemctl is-active --quiet '{service_name}' && echo 'SERVICE_STATUS=Running'",
    },
    {
        "type": "rmm_branch",
        "category": "endpoint_automation",
        "icon": "git-branch",
        "label": "Endpoint Branch (IF/ELSE)",
        "description": "Branches remediation flow based on previous step exit code, free disk %, or stdout match.",
        "default_cfg": {"field": "exit_code", "op": "==", "value": "0"},
    },
    {
        "type": "rmm_open_ticket",
        "category": "endpoint_automation",
        "icon": "ticket",
        "label": "Open Remediation Ticket",
        "description": "Opens a PSA ticket automatically if automated remediation fails or needs technician follow-up.",
        "default_cfg": {"subject": "Auto-Remediation Escalation", "priority": "high"},
    },
]


def get_endpoint_flow_blocks() -> list[dict[str, Any]]:
    return json.loads(json.dumps(ENDPOINT_FLOW_BLOCKS))


def compile_endpoint_block_script(block_type: str, cfg: dict[str, Any], target_os: str = "windows") -> dict[str, Any]:
    blk = next((b for b in ENDPOINT_FLOW_BLOCKS if b["type"] == block_type), None)
    if not blk:
        raise ValueError(f"Unknown endpoint block: {block_type}")
    merged = dict(blk.get("default_cfg") or {})
    merged.update(cfg or {})
    merged["drive_letter"] = str(merged.get("drive") or "C:").rstrip(":\\/")[:1] or "C"
    merged["min_free_pct"] = max(1, min(95, int(merged.get("min_free_pct") or 15)))
    merged["older_than_days"] = max(0, min(365, int(merged.get("older_than_days") or 7)))
    merged["wait_seconds"] = max(1, min(60, int(merged.get("wait_seconds") or 5)))
    svc = str(merged.get("service_name") or "Spooler").replace("'", "").replace(";", "").replace("&", "")[:80]
    merged["service_name"] = svc

    is_win = str(target_os or "windows").lower().startswith("win")
    tpl = blk.get("ps_template") if is_win else blk.get("sh_template")
    script = tpl.format(**merged) if tpl else ""
    return {
        "type": block_type,
        "os": "windows" if is_win else "linux",
        "shell": "powershell" if is_win else "bash",
        "script": script,
        "cfg": merged,
    }


def simulate_endpoint_chain(blocks: list[dict[str, Any]], context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dry-run a chain of no-code endpoint automation blocks against synthetic telemetry."""
    ctx = dict(context or {"disk_free_pct": 10.0, "service_running": True, "exit_code": 0})
    trace: list[dict[str, Any]] = []
    ticket_opened = False
    for step in (blocks or []):
        btype = str(step.get("type") or "")
        cfg = step.get("cfg") or {}
        if btype == "rmm_check_disk":
            thr = float(cfg.get("min_free_pct") or 15)
            free = float(ctx.get("disk_free_pct") or 0)
            ok = free >= thr
            ctx["exit_code"] = 0 if ok else 1
            trace.append({"type": btype, "ok": ok, "detail": f"free={free}% threshold={thr}%"})
        elif btype == "rmm_clear_temp":
            ctx["disk_free_pct"] = min(100.0, float(ctx.get("disk_free_pct") or 0) + 12.0)
            ctx["exit_code"] = 0
            trace.append({"type": btype, "ok": True, "detail": f"freed_space -> free={ctx['disk_free_pct']:.1f}%"})
        elif btype == "rmm_restart_service":
            ctx["service_running"] = True
            ctx["exit_code"] = 0
            trace.append({"type": btype, "ok": True, "detail": f"restarted {cfg.get('service_name', 'Spooler')}"})
        elif btype == "rmm_branch":
            field = str(cfg.get("field") or "exit_code")
            op = str(cfg.get("op") or "==")
            want = str(cfg.get("value") or "0")
            actual = str(ctx.get(field, ""))
            ok = (actual == want) if op == "==" else (actual != want)
            trace.append({"type": btype, "ok": ok, "detail": f"{field}({actual}) {op} {want}"})
        elif btype == "rmm_open_ticket":
            ticket_opened = True
            trace.append({"type": btype, "ok": True, "detail": f"ticket: {cfg.get('subject', 'Escalation')}"})
        else:
            trace.append({"type": btype, "ok": False, "detail": "unknown_block"})
    return {"ok": True, "steps": len(trace), "trace": trace, "ticket_opened": ticket_opened, "final_context": ctx}


def route_v82_flow_blocks_get(req: Any) -> None:
    req.send(200, {"ok": True, "blocks": get_endpoint_flow_blocks()})


def route_v82_flow_blocks_test(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, simulate_endpoint_chain(body.get("blocks") or [], body.get("context") or {}))


ROUTES = [
    ("GET", "/api/v82/flow-blocks", route_v82_flow_blocks_get, "flows"),
    ("POST", "/api/v82/flow-blocks/test", route_v82_flow_blocks_test, "flows", "settings:write"),
]
