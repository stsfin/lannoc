"""Z9 Control Center: file integrity checks of RMM endpoints: the script that hashes the watched files, and the report.

The first check of a file is its baseline, also when the file is not there. Later it is reported once when the file
changes, disappears or appears, and the report goes away when the file is back as it was or the change is accepted.
Which files are watched: those of the endpoint, else those of its asset groups, else the usual ones of its system.
"""
from __future__ import annotations

import base64
import binascii
import difflib
import json
import re
import secrets
import shlex
from pathlib import Path
from typing import Any

from lannoc_rmm_asset_groups import resolve_group_agent_ids
from lannoc_rmm_command_queue import dispatch_signed_command
from lannoc_rmm_store import _alert_i18n, _append_audit, _load_state, _now_iso, _save_state, _STATE_LOCK, os_kind

CONTENT_MAX = 16000
# Only the hash of files like these leaves the endpoint: passwords, private keys and tokens.
_SECRET_FILE_RE = re.compile(
    r"(?i)(^|[\\/])(g?shadow-?|sam|security|ntds\.dit|\.env[^\\/]*|\.pgpass|\.netrc|\.htpasswd|id_[a-z0-9_]+|"
    r"[^\\/]*\.(key|pem|pfx|p12|keytab|kdbx|ppk)|[^\\/]*(secret|credential|password|token)[^\\/]*)$")


def is_secret_file(path: str) -> bool:
    return bool(_SECRET_FILE_RE.search(str(path or "")))


def build_check_script(kind: str, paths: list[str]) -> tuple[str, str]:
    """(shell, script) that reports every path as its hash and text, "missing" or "unreadable"."""
    from lannoc_common import ps_literal
    from lannoc_agent_callbacks import _ps_post, _sh_post_pipe
    cb = "/api/v56/rmm-agent/script-callback"
    if kind == "windows":
        rows = ",".join(f"@{{ p={ps_literal(p)}; c={0 if is_secret_file(p) else 1} }}" for p in paths)
        return "powershell", (
            "$files = @()\n"
            f"foreach ($w in @({rows})) {{\n"
            "  $fp = $w.p\n"
            "  if (-not (Test-Path -LiteralPath $fp)) { $files += @{ path=$fp; state='missing' }; continue }\n"
            "  try {\n"
            "    $h = (Get-FileHash -LiteralPath $fp -Algorithm SHA256 -ErrorAction Stop).Hash.ToLowerInvariant()\n"
            "    $c = ''\n"
            f"    if ($w.c) {{ $c = [IO.File]::ReadAllText($fp); if ($c.Length -gt {CONTENT_MAX}) {{ $c = $c.Substring(0, {CONTENT_MAX}) }} }}\n"
            "    $files += @{ path=$fp; sha256=$h; content=$c }\n"
            "  } catch { $files += @{ path=$fp; state='unreadable' } }\n"
            "}\n"
            + _ps_post("@{ action='report_fim'; files=$files }", cb)
            + "Write-Output \"FIM checked $($files.Count) file(s).\"\n")
    # Plain shell: a stock Mac has no working python3.
    calls = "".join(f"z9_file {shlex.quote(p)} {shlex.quote(json.dumps(p, ensure_ascii=False))} {0 if is_secret_file(p) else 1}\n" for p in paths)
    return "bash", (
        "J=''; N=0\n"
        "z9_sum() { if command -v sha256sum >/dev/null 2>&1; then sha256sum < \"$1\"; else shasum -a 256 < \"$1\"; fi 2>/dev/null | cut -d' ' -f1; }\n"
        "z9_file() {\n"
        "  R=',\"state\":\"missing\"'\n"
        "  if [ -e \"$1\" ]; then\n"
        "    H=''; [ -f \"$1\" ] && H=$(z9_sum \"$1\")\n"
        "    if [ \"${#H}\" = 64 ]; then\n"
        f"      B=''; [ \"$3\" = 1 ] && B=$(head -c {CONTENT_MAX} \"$1\" | base64 | tr -d '\\n')\n"
        "      R=\",\\\"sha256\\\":\\\"$H\\\",\\\"content_b64\\\":\\\"$B\\\"\"\n"
        "    else R=',\"state\":\"unreadable\"'; fi\n"
        "  fi\n"
        "  J=\"${J:+$J,}{\\\"path\\\":$2$R}\"; N=$((N+1))\n"
        "}\n" + calls
        + "printf '{\"action\":\"report_fim\",\"files\":[%s]}' \"$J\"" + _sh_post_pipe(cb)
        + "echo \"FIM checked $N file(s).\"\n")


def _content(item: dict[str, Any], path: str) -> str:
    if is_secret_file(path):
        return ""
    if item.get("content_b64"):
        try:
            return base64.b64decode(str(item["content_b64"])[:CONTENT_MAX * 2]).decode("utf-8", "replace")[:CONTENT_MAX]
        except (ValueError, binascii.Error):
            return ""
    return str(item.get("content") or "")[:CONTENT_MAX]


def _baseline_of(sha: str, content: str, now_iso: str) -> dict[str, Any]:
    return {"sha256": sha, "content": content, "accepted_at": now_iso, **({} if sha else {"missing": True})}


def take_report(data_dir: Path, ag: dict[str, Any], body: dict[str, Any]) -> bool:
    """Compares a report with the baseline (call with _STATE_LOCK held, save after). True when something new was found."""
    from lannoc_rmm_alerts import _psa_alert_ticket, drop_alerts, put_alert
    now_iso = _now_iso()
    baseline = ag.setdefault("fim_baseline", {})
    events = {str(e.get("path") or ""): e for e in ag.get("fim_events") or [] if isinstance(e, dict)}
    unreadable, fresh = [], []
    for item in (body.get("files") if isinstance(body.get("files"), list) else [])[:30]:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or "").strip()[:260]
        sha = str(item.get("sha256") or "").strip().lower()[:64]
        if not path:
            continue
        if not sha and item.get("state") != "missing":
            unreadable.append(path)
            continue
        content = _content(item, path) if sha else ""
        prev = baseline.get(path)
        if not isinstance(prev, dict) or not (prev.get("sha256") or prev.get("missing")):
            baseline[path] = _baseline_of(sha, content, now_iso)
        elif str(prev.get("sha256") or "") == sha:
            events.pop(path, None)  # as it was before
        elif path not in events or str(events[path].get("new_sha256") or "") != sha:
            diff = "" if is_secret_file(path) else "\n".join(list(difflib.unified_diff(
                str(prev.get("content") or "").splitlines(), content.splitlines(),
                fromfile=f"{path} (baseline)", tofile=f"{path} (current)", lineterm="", n=2))[:120])[:6000]
            events.pop(path, None)
            events[path] = {
                "id": "fim_" + secrets.token_hex(4), "path": path, "kind": "missing" if not sha else ("changed" if prev.get("sha256") else "created"),
                "old_sha256": str(prev.get("sha256") or ""), "new_sha256": sha, "new_content": content, "diff": diff, "detected_at": now_iso,
            }
            fresh.append(path)
    ag["fim_events"] = list(events.values())[-30:]
    ag["fim_unreadable"] = unreadable
    ag["fim_checked_at"] = now_iso
    if fresh:
        put_alert(ag, {
            "id": "alrt_" + secrets.token_hex(4),
            "title": f"FIM Drift: {', '.join(fresh[:3])}"[:140],
            "message": f"Unexpected file change detected on {len(fresh)} watched file(s): {', '.join(fresh[:5])}"[:400],
            **_alert_i18n("v83AlertFimTitle", {"files": ", ".join(fresh[:3])[:120]},
                          "v83AlertFimMsg", {"count": len(fresh), "files": ", ".join(fresh[:5])[:360]}),
            "severity": "warn",
            "ts": now_iso,
        })
        _psa_alert_ticket(data_dir, ag, ag["alerts"][0]["title"], "warn", ag["alerts"][0])
    elif not events:
        drop_alerts(data_dir, ag, "v83AlertFimTitle")
    return bool(fresh)


def accept(data_dir: Path, ag: dict[str, Any], path: str = "") -> int:
    """The reported state of one path, or of all, becomes the baseline. Returns how many (call with _STATE_LOCK held)."""
    from lannoc_rmm_alerts import drop_alerts
    baseline = ag.setdefault("fim_baseline", {})
    events = [e for e in ag.get("fim_events") or [] if isinstance(e, dict)]
    taken = [e for e in events if not path or e.get("path") == path]
    for e in taken:
        baseline[str(e.get("path") or "")] = _baseline_of(str(e.get("new_sha256") or ""), str(e.get("new_content") or ""), _now_iso())
    ag["fim_events"] = [e for e in events if e not in taken]
    if taken and not ag["fim_events"]:
        drop_alerts(data_dir, ag, "v83AlertFimTitle")
    return len(taken)


_DEFAULT_FIM_PATHS_POSIX = ["/etc/ssh/sshd_config", "/root/.ssh/authorized_keys", "/etc/hosts", "/etc/sudoers"]
_DEFAULT_FIM_PATHS_WIN = [r"C:\Windows\System32\drivers\etc\hosts"]


def _resolve_fim_paths_for_agent(st: dict[str, Any], agent_id: str, ag: dict[str, Any]) -> tuple[list[str], str]:
    """Resolve FIM watched file paths: endpoint override -> matching Asset Group(s) -> OS defaults."""
    own = [str(p).strip()[:260] for p in (ag.get("fim_paths") or []) if str(p).strip()][:20]
    if own:
        return own, "endpoint"
    grp_paths: list[str] = []
    seen: set[str] = set()
    for g in (st.get("asset_groups") or []):
        gp = g.get("fim_paths") or []
        if not gp:
            continue
        if agent_id in resolve_group_agent_ids(st, g):
            for p in gp:
                ps = str(p).strip()[:260]
                if ps and ps not in seen:
                    seen.add(ps)
                    grp_paths.append(ps)
                    if len(grp_paths) >= 20:
                        break
    if grp_paths:
        return grp_paths, "group"
    kind = os_kind(str(ag.get("os") or ""))
    return list(_DEFAULT_FIM_PATHS_WIN if kind == "windows" else _DEFAULT_FIM_PATHS_POSIX), "default"


def save_fim_paths(
    data_dir: Path,
    agent_id: str = "",
    paths: list[str] | None = None,
    actor: str = "admin",
    group_id: str = "",
) -> dict[str, Any]:
    """Persist custom FIM-Lite watched file paths on an endpoint or Asset Group (empty resets to inherited/defaults)."""
    clean_paths = [str(p).strip()[:260] for p in (paths or []) if str(p).strip() and "\n" not in str(p) and "\r" not in str(p)][:20]
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if group_id:
            grp = next((g for g in (st.get("asset_groups") or []) if g.get("id") == group_id), None)
            if not grp:
                return {"ok": False, "error_key": "v90ErrGroupGone", "error": "Unknown asset group"}
            if clean_paths:
                grp["fim_paths"] = clean_paths
            else:
                grp.pop("fim_paths", None)
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "rmm_fim_group_paths_saved", "group_id": group_id, "count": len(clean_paths), "actor": actor})
            return {"ok": True, "group_id": group_id, "paths": clean_paths}
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        if clean_paths:
            ag["fim_paths"] = clean_paths
        else:
            ag.pop("fim_paths", None)
        eff, src = _resolve_fim_paths_for_agent(st, agent_id, ag)
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "rmm_fim_paths_saved", "agent_id": agent_id, "count": len(clean_paths), "actor": actor})
    return {"ok": True, "paths": eff, "source": src}


def run_fim_check(data_dir: Path, agent_id: str, paths: list[str] | None = None, actor: str = "admin", background: bool = False) -> dict[str, Any]:
    """Dispatch a signed FIM-Lite check hashing watched config files and reporting via report_fim."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        if not (ag.get("capabilities") or {}).get("remote_exec"):
            return {"ok": False, "error_key": "v84ErrRemoteExecDisabled", "error": "Remote execution must be enabled on this endpoint"}
        kind = os_kind(str(ag.get("os") or ""))
        resolved_paths, _ = _resolve_fim_paths_for_agent(st, agent_id, ag)
    clean_paths = [str(p).strip()[:260] for p in (paths or []) if str(p).strip() and "\n" not in str(p) and "\r" not in str(p)][:20]
    if not clean_paths:
        clean_paths = resolved_paths
    shell, script = build_check_script(kind, clean_paths)
    return dispatch_signed_command(
        data_dir,
        agent_id,
        script,
        shell=shell,
        script_name="FIM-Lite Integrity Check",
        timeout_sec=60,
        actor=actor,
        inject_sdk=True,
        background=background,
    )


def accept_fim_baseline(data_dir: Path, agent_id: str, path: str = "", actor: str = "admin") -> dict[str, Any]:
    """Accept current FIM drift event(s) as the new trusted baseline."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown agent"}
        accepted = accept(data_dir, ag, path)
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "rmm_fim_baseline_accepted", "agent_id": agent_id, "path": path or "all", "count": accepted, "actor": actor})
    return {"ok": True, "accepted": accepted}
