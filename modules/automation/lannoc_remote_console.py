"""Runs a script on another computer over SSH or in PowerShell, and keeps the saved scripts of the console."""
from __future__ import annotations

import base64
import html as _html
import re
import secrets
import shutil
import ssh_host_keys
import subprocess
import time
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, list_full, number_between
from lannoc_ssh_keys import resolve_ssh_key_path

SCRIPT_TIMEOUT_SEC = 180  # default max runtime (3 minutes) for SSH/PowerShell/Ansible blocks
SCRIPT_MAX_TIMEOUT_SEC = 3600  # upper bound (60 minutes) for configurable block max runtime


def parse_max_runtime_sec(cfg: dict[str, Any] | None, *, default: int = SCRIPT_TIMEOUT_SEC, min_sec: int = 3, max_sec: int = SCRIPT_MAX_TIMEOUT_SEC) -> int:
    """Parse maxRuntimeSec / maxRuntime (accepting seconds or '5m'/'120s' strings) with safe bounds."""
    raw = (cfg or {}).get("maxRuntimeSec")
    if raw in (None, ""):
        raw = (cfg or {}).get("maxRuntime")
    if raw in (None, ""):
        return max(min_sec, min(max_sec, int(default)))
    s = str(raw).strip().lower()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(s|sec|secs|seconds?|m|min|mins|minutes?)?", s)
    if not m:
        return max(min_sec, min(max_sec, int(default)))
    val = float(m.group(1))
    unit = m.group(2) or "s"
    sec = int(round(val * 60.0)) if unit.startswith("m") else int(round(val))
    return max(min_sec, min(max_sec, sec))


def _run_script(cmd: list[str], stdin: bytes | None, timeout: int) -> "subprocess.CompletedProcess[bytes]":
    try:  # bytes: text mode would send the script with this computer's line ends and character set
        return subprocess.run(cmd, input=stdin if stdin is not None else b"", capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:  # its own text shows the whole command
        raise KeyedError("errScriptTimeout", f"No result within {timeout} seconds, so Z9 stopped waiting.", {"sec": timeout}) from None


# Reads the script as base64 from standard input: a command line on Windows ends at 8191 characters. The end that is
# added gives the exit code of the last program; it is left out where it does not fit (begin / process / end blocks).
_POWERSHELL_START = """
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = New-Object Text.UTF8Encoding $false } catch {}
$z9s = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((@($input) -join '')))
try { $z9b = [ScriptBlock]::Create($z9s + "`nif (-not `$?) { if (`$LASTEXITCODE) { exit `$LASTEXITCODE }; exit 1 }") } catch { $z9b = [ScriptBlock]::Create($z9s) }
. $z9b
"""


def _powershell_run(script: str) -> tuple[list[str], bytes]:
    """(arguments for PowerShell, what goes to its standard input)"""
    start = base64.b64encode(_POWERSHELL_START.encode("utf-16le")).decode("ascii")
    return (["-NoProfile", "-NonInteractive", "-OutputFormat", "Text", "-EncodedCommand", start],
            base64.encodebytes(script.encode("utf-8")))


def _powershell_errors(raw: bytes) -> bytes:
    """Windows PowerShell writes its errors as XML when nobody sits at the screen: only their text is kept."""
    text = (raw or b"").decode("utf-8", errors="replace")
    if "#< CLIXML" not in text:
        return raw or b""

    def plain(m: "re.Match[str]") -> str:
        said = "".join(re.findall(r'<S S="(?:Error|Warning)">(.*?)</S>', m.group(0), re.S))
        return re.sub(r"_x([0-9A-Fa-f]{4})_", lambda c: chr(int(c.group(1), 16)), _html.unescape(said))
    return re.sub(r"#< CLIXML\s*<Objs.*?</Objs>", plain, text, flags=re.S).encode("utf-8", errors="replace")


def _tail(raw: bytes, limit: int) -> str:
    return (raw or b"").decode("utf-8", errors="replace").replace("\r\n", "\n")[-limit:]


def run_remote_script(
    data_dir: Path,
    host: str,
    script: str,
    mode: str = "bash_ssh",
    user: str = "root",
    port: int = 22,
    key_id: str = "",
    timeout: int = SCRIPT_TIMEOUT_SEC,
) -> dict[str, Any]:
    """Execute Bash over SSH, PowerShell over SSH (Windows OpenSSH), or local PowerShell."""
    mode = str(mode or "bash_ssh").strip().lower()
    script_text = str(script or "").strip()
    if not script_text:
        raise ValueError("Script or command is required")
    timeout = max(3, min(SCRIPT_MAX_TIMEOUT_SEC, int(timeout or SCRIPT_TIMEOUT_SEC)))
    t0 = time.monotonic()

    if mode == "powershell_local":
        ps_bin = shutil.which("pwsh") or shutil.which("powershell")
        if not ps_bin:
            raise RuntimeError("PowerShell (powershell / pwsh) is not installed on this host")
        args, stdin_data = _powershell_run(script_text)
        cp = _run_script([ps_bin, *args], stdin_data, timeout)
        return {
            "ok": cp.returncode == 0,
            "exitCode": cp.returncode,
            "stdout": _tail(cp.stdout, 12000),
            "stderr": _tail(_powershell_errors(cp.stderr), 6000),
            "durationMs": int((time.monotonic() - t0) * 1000),
            "mode": mode,
            "host": "localhost",
        }

    safe_host = str(host or "").strip()
    safe_user = str(user or "").strip() or "root"
    if not safe_host:
        raise ValueError("Target host / IP is required")
    # Refused, not cleaned: a name with characters left out can be another computer or another user
    if not re.fullmatch(r"[A-Za-z0-9:][A-Za-z0-9._:%-]*", safe_host) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._@\\$-]*", safe_user):
        raise KeyedError("errSshTarget", "The host or user name has characters that can't be used.")
    safe_port = int(number_between("port", port or 22, 1, 65535))
    ssh_bin = shutil.which("ssh")
    if not ssh_bin:
        raise RuntimeError("ssh client is not installed on this host")

    cmd = [
        ssh_bin,
        "-o", "BatchMode=yes",
        *ssh_host_keys.options(),
        "-o", "ConnectTimeout=6",
        "-p", str(safe_port),
    ]
    key_path = resolve_ssh_key_path(data_dir, key_id)
    if key_id and not key_path:
        raise KeyedError("errSshKeyGone", "The chosen SSH key is no longer in the vault. Choose another one.")
    if key_path:
        cmd += ["-i", str(key_path), "-o", "IdentitiesOnly=yes"]

    target = f"{safe_user}@{safe_host}"
    if mode == "powershell_ssh":
        args, stdin_data = _powershell_run(script_text)
        cmd += [target, " ".join(["powershell", *args])]
    else:
        cmd += [target, "bash -s"]
        stdin_data = (script_text.replace("\r\n", "\n") + "\n").encode("utf-8")

    cp = _run_script(cmd, stdin_data, timeout)
    if cp.returncode == 255 and ssh_host_keys.refused(cp.stderr):
        raise ssh_host_keys.refusal(safe_host)
    return {
        "ok": cp.returncode == 0,
        "exitCode": cp.returncode,
        "stdout": _tail(cp.stdout, 12000),
        "stderr": _tail(_powershell_errors(cp.stderr), 6000),
        "durationMs": int((time.monotonic() - t0) * 1000),
        "mode": mode,
        "host": safe_host,
    }


def list_saved_scripts(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v41SavedScripts")
    return list(arr) if isinstance(arr, list) else []


def save_console_script(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:64]
    script = str(body.get("script") or "").strip()
    if not name or not script:
        raise ValueError("Script name and content are required")
    if len(script) > 8000:
        raise KeyedError("v86ErrScriptTooLong", "Script is too long: the limit is 8000 characters.", {"max": 8000})
    item = {
        "id": str(body.get("id") or ("scr_" + secrets.token_hex(5))),
        "name": name,
        "mode": str(body.get("mode") or "bash_ssh").strip(),
        "script": script,
        "host": str(body.get("host") or "").strip()[:120],
        "user": str(body.get("user") or "").strip()[:64],
        "port": int(number_between("port", body.get("port") or 22, 1, 65535)),
        "keyId": str(body.get("keyId") or "").strip()[:64],
    }
    arr = [s for s in list_saved_scripts(saved) if str(s.get("id")) != item["id"]]
    if len(arr) >= 40:
        raise list_full(40)
    arr.insert(0, item)
    saved["v41SavedScripts"] = arr
    return item


def delete_console_script(saved: dict[str, Any], script_id: str) -> list[dict[str, Any]]:
    arr = [s for s in list_saved_scripts(saved) if str(s.get("id")) != str(script_id)]
    saved["v41SavedScripts"] = arr
    return arr


def _route_console_run(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, run_remote_script(
        req.data_dir,
        host=str(body.get("host") or ""),
        script=str(body.get("script") or ""),
        mode=str(body.get("mode") or "bash_ssh"),
        user=str(body.get("user") or "root"),
        port=int(body.get("port") or 22),
        key_id=str(body.get("keyId") or ""),
        timeout=int(body.get("timeout") or SCRIPT_TIMEOUT_SEC),
    ))


def _route_scripts_get(req: Any) -> None:
    scripts = list_saved_scripts(req.settings())
    if not req.is_admin():  # scripts often hold host names and passwords
        scripts = [{"id": s.get("id"), "name": s.get("name")} for s in scripts]
    req.send(200, {"ok": True, "scripts": scripts})


def _route_scripts_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    item, scripts = req.update_settings(lambda cur: (save_console_script(cur, body), list_saved_scripts(cur)))
    req.send(200, {"ok": True, "script": item, "scripts": scripts})


def _route_scripts_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "scripts": req.update_settings(lambda cur: delete_console_script(cur, str(body.get("id") or "")))})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v41/scripts",            _route_scripts_get,           None),
    ("POST", "/api/v41/console/run",        _route_console_run,           None),
    ("POST", "/api/v41/scripts",            _route_scripts_post,          None),
    ("POST", "/api/v41/scripts/delete",     _route_scripts_delete,        None),
]
