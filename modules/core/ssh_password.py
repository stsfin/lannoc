"""Runs a command on another computer over SSH with a saved password, on Linux and on Windows.

sshpass is used where it is installed (the Docker image has it). Elsewhere, as on Windows, ssh itself asks a small script
for the password, which reads it from the environment: it is never on a command line or on the disk.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from lannoc_common import KeyedError, redact_secret

_ASK_CMD = '@powershell -NoProfile -NonInteractive -Command "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);[Console]::Out.Write($env:Z9_SSH_ANSWER)"\r\n'
_ASK_SH = "#!/bin/sh\nprintf '%s\\n' \"$Z9_SSH_ANSWER\"\n"


def run_with_password(host: str, port: int, user: str, password: str, command: str, timeout: float, stdin: str = "") -> str:
    """The output of the command, or of the lines typed as stdin when the command is empty. KeyedError when there is no ssh, no answer, a refused password or an exit code other than 0."""
    if not user or not password:
        raise KeyedError("errSetUpFirst", f"SSH {host} is not set up. Save its address and sign-in details in Settings first.", {"service": f"SSH {host}"})
    ssh = shutil.which("ssh")
    if not ssh:
        raise KeyedError("errNoProgram", "The program ssh is not installed on the server that runs Z9 Control Center.", {"program": "ssh"})
    safe_user = re.sub(r"[^A-Za-z0-9._@\\-]", "", user).lstrip("-") or "Administrator"
    args = [ssh, "-p", str(int(port)), "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
            "-o", "ConnectTimeout=6", "-o", "PubkeyAuthentication=no", "-o", "NumberOfPasswordPrompts=1", "-l", safe_user, "--", host, *([command] if command else [])]
    env = dict(os.environ)
    sshpass = shutil.which("sshpass")
    with tempfile.TemporaryDirectory(prefix="z9-ssh-", ignore_cleanup_errors=True) as tmp:
        if sshpass:
            args, env["SSHPASS"] = [sshpass, "-e", *args], password
        else:
            ask = Path(tmp, "ask.cmd" if os.name == "nt" else "ask.sh")
            ask.write_bytes((_ASK_CMD if os.name == "nt" else _ASK_SH).encode("ascii"))
            ask.chmod(0o700)
            env.update({"SSH_ASKPASS": str(ask), "SSH_ASKPASS_REQUIRE": "force", "Z9_SSH_ANSWER": password})
            env.setdefault("DISPLAY", "none")  # older versions of ssh ask the script only when there is one
        try:
            proc = subprocess.run(args, env=env, capture_output=True, **({"input": stdin} if stdin else {"stdin": subprocess.DEVNULL}), text=True, encoding="utf-8",
                                  errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            raise KeyedError("v60WrFailed", f"{host} did not answer: SSH, {int(timeout)} s", {"vendor": host, "detail": f"SSH, {int(timeout)} s"}) from exc
    if proc.returncode == 0:
        return proc.stdout or ""
    why = " ".join(redact_secret(proc.stderr or proc.stdout or f"SSH {proc.returncode}", password).split())[-220:]
    if (sshpass and proc.returncode == 5) or "permission denied" in why.lower():
        raise KeyedError("vndErrLogin", "The device refused the sign-in. Check the user name and the password.")
    raise KeyedError("v60WrFailed", f"{host} did not answer: {why}", {"vendor": host, "detail": why})
