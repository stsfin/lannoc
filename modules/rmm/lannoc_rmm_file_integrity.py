"""Z9 Control Center: file integrity checks of RMM endpoints: the script that hashes the watched files, and the report.

The first check of a file is its baseline, also when the file is not there. Later it is reported once when the file
changes, disappears or appears, and the report goes away when the file is back as it was or the change is accepted.
The watched paths themselves (endpoint, asset group, defaults) are kept in lannoc_rmm_agent.py.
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

CONTENT_MAX = 16000
# Only the hash of files like these leaves the endpoint: passwords, private keys and tokens.
_SECRET_FILE_RE = re.compile(
    r"(?i)(^|[\\/])(g?shadow-?|sam|security|ntds\.dit|\.env[^\\/]*|\.pgpass|\.netrc|\.htpasswd|id_[a-z0-9_]+|"
    r"[^\\/]*\.(key|pem|pfx|p12|keytab|kdbx|ppk)|[^\\/]*(secret|credential|password|token)[^\\/]*)$")


def is_secret_file(path: str) -> bool:
    return bool(_SECRET_FILE_RE.search(str(path or "")))


def build_check_script(kind: str, paths: list[str]) -> tuple[str, str]:
    """(shell, script) that reports every path as its hash and text, "missing" or "unreadable"."""
    from lannoc_rmm_fleet import _ps_post, _sh_post_pipe, ps_literal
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
    from lannoc_rmm_agent import _alert_i18n, _now_iso, _psa_alert_ticket, drop_alerts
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
        alerts = ag.setdefault("alerts", [])
        alerts.append({
            "id": "alrt_" + secrets.token_hex(4),
            "title": f"FIM Drift: {', '.join(fresh[:3])}"[:140],
            "message": f"Unexpected file change detected on {len(fresh)} watched file(s): {', '.join(fresh[:5])}"[:400],
            **_alert_i18n("v83AlertFimTitle", {"files": ", ".join(fresh[:3])[:120]},
                          "v83AlertFimMsg", {"count": len(fresh), "files": ", ".join(fresh[:5])[:360]}),
            "severity": "warn",
            "ts": now_iso,
        })
        _psa_alert_ticket(data_dir, ag, alerts[-1]["title"], "warn", alerts[-1])
        ag["alerts"] = alerts[-40:]
    elif not events:
        drop_alerts(data_dir, ag, "v83AlertFimTitle")
    return bool(fresh)


def accept(data_dir: Path, ag: dict[str, Any], path: str = "") -> int:
    """The reported state of one path, or of all, becomes the baseline. Returns how many (call with _STATE_LOCK held)."""
    from lannoc_rmm_agent import _now_iso, drop_alerts
    baseline = ag.setdefault("fim_baseline", {})
    events = [e for e in ag.get("fim_events") or [] if isinstance(e, dict)]
    taken = [e for e in events if not path or e.get("path") == path]
    for e in taken:
        baseline[str(e.get("path") or "")] = _baseline_of(str(e.get("new_sha256") or ""), str(e.get("new_content") or ""), _now_iso())
    ag["fim_events"] = [e for e in events if e not in taken]
    if taken and not ag["fim_events"]:
        drop_alerts(data_dir, ag, "v83AlertFimTitle")
    return len(taken)