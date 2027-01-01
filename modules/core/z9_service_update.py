"""Updates Z9 when it runs as a Windows service (packaging/windows/z9_win_service.py).

The account of the service may not install programs. The RMM agent on the same computer may: it gets a signed command that
runs the installer, which the service has downloaded and checked (z9_self_update.py).
"""
from __future__ import annotations

import hashlib
import platform
import time
from pathlib import Path
from typing import Any

from z9_common import ps_literal

FOLDER = "updates"
WAIT_SEC = 240  # an agent that comes back later than this must not stop Z9 by surprise

# The copy lies where only administrators can write, and is checked there: nobody can change it between the check and the start.
_SCRIPT = r"""$ErrorActionPreference = 'Stop'
$from = __FROM__
if (-not (Get-Service Z9ControlCenter -ErrorAction SilentlyContinue) -or -not (Test-Path -LiteralPath $from)) { throw 'Z9 does not run as a service on this computer.' }
$dir = Join-Path $env:ProgramFiles ('Z9 update ' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $dir | Out-Null
try {
    $exe = Join-Path $dir 'Z9-Setup.exe'
    Copy-Item -LiteralPath $from -Destination $exe
    if ((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne '__SHA__') { throw 'The installer is not the one that Z9 checked. Nothing was installed.' }
    $p = Start-Process -FilePath $exe -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/ALLUSERS', '/SERVER=1' -PassThru
    $null = $p.Handle
    $p.WaitForExit()
    if ($p.ExitCode -ne 0) { throw "The installer ended with $($p.ExitCode)." }
    Write-Output "Z9 was updated. The service is $((Get-Service Z9ControlCenter).Status)."
} finally {
    Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $from -Force -ErrorAction SilentlyContinue
}
"""


def _short(name: Any) -> str:
    return str(name or "").split(".")[0][:15].casefold()  # Windows cuts the computer name off at 15 characters


def local_agent(data_dir: Path | None) -> str:
    """The id of an agent on this computer that is online and may run commands, or "".

    The name decides. An agent elsewhere that claims this name changes nothing: the command finds no service and no file there.
    """
    if data_dir is None:
        return ""
    from z9_rmm_agent import ONLINE_GRACE_SEC, _STATE_LOCK, _load_state, os_kind
    here = _short(platform.node())
    with _STATE_LOCK:
        agents = _load_state(data_dir).get("agents") or {}
    found = [
        (float(a.get("last_seen_ts") or 0), agent_id) for agent_id, a in agents.items()
        if isinstance(a, dict) and not a.get("revoked") and not a.get("demo") and here and _short(a.get("hostname")) == here
        and os_kind(a.get("os")) == "windows" and time.time() - float(a.get("last_seen_ts") or 0) <= ONLINE_GRACE_SEC
        and (a.get("capabilities") or {}).get("remote_exec") and a.get("local_remote_exec") is not False
    ]
    return max(found)[1] if found else ""


def script(installer: Path, sha256: str) -> str:
    return _SCRIPT.replace("__FROM__", ps_literal(str(installer))).replace("__SHA__", sha256.upper())


def hand_over(data_dir: Path, agent_id: str, installer: bytes, actor: str) -> dict[str, Any]:
    """Saves the checked installer and has the agent run it."""
    from z9_rmm_agent import dispatch_signed_command
    folder = data_dir / FOLDER
    folder.mkdir(exist_ok=True)
    for old in folder.glob("Z9-Setup-*.exe"):
        old.unlink(missing_ok=True)
    sha = hashlib.sha256(installer).hexdigest()
    path = folder / f"Z9-Setup-{sha[:12]}.exe"
    path.write_bytes(installer)
    res = dispatch_signed_command(
        data_dir, agent_id, script(path, sha), shell="powershell", script_name="Update Z9 Control Center", timeout_sec=1200,
        actor=actor, inject_sdk=False, wait_sec=WAIT_SEC, once_key="z9-service-update",
    )
    if not res.get("ok"):
        path.unlink(missing_ok=True)
    return res


if __name__ == "__main__":  # packaging/windows/test-installer.ps1 runs the same script as an agent would
    import sys
    sys.stdout.write(script(Path(sys.argv[1]), hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest()))
