"""Runs a command on another computer over SSH, or uploads files to it over SFTP, with a saved password, on Linux and on Windows.

sshpass is used where it is installed (the Docker image has it). Elsewhere, as on Windows, ssh itself asks a small script
for the password, which reads it from the environment: it is never on a command line or on the disk. A device whose host
key has changed never gets the password (ssh_host_keys.py).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import ssh_host_keys
from z9_common import KeyedError, redact_secret

_ASK_CMD = '@powershell -NoProfile -NonInteractive -Command "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);[Console]::Out.Write($env:Z9_SSH_ANSWER)"\r\n'
_ASK_SH = "#!/bin/sh\nprintf '%s\\n' \"$Z9_SSH_ANSWER\"\n"


def _program(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise KeyedError("errNoProgram", f"The program {name} is not installed on the server that runs Z9 Control Center.", {"program": name})
    return path


def _run(args: list[str], host: str, password: str, timeout: float, **io: Any) -> "subprocess.CompletedProcess[str]":
    """Runs ssh or sftp, which gets the password when it asks. KeyedError when the device is another one than before, refuses the password or does not answer."""
    env = dict(os.environ)
    sshpass = shutil.which("sshpass") if password else None
    with tempfile.TemporaryDirectory(prefix="z9-ssh-", ignore_cleanup_errors=True) as tmp:
        if sshpass:
            args, env["SSHPASS"] = [sshpass, "-e", *args], password
        elif password:
            ask = Path(tmp, "ask.cmd" if os.name == "nt" else "ask.sh")
            ask.write_bytes((_ASK_CMD if os.name == "nt" else _ASK_SH).encode("ascii"))
            ask.chmod(0o700)
            env.update({"SSH_ASKPASS": str(ask), "SSH_ASKPASS_REQUIRE": "force", "Z9_SSH_ANSWER": password})
            env.setdefault("DISPLAY", "none")  # older versions of ssh ask the script only when there is one
        try:
            proc = subprocess.run(args, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, **io)
        except subprocess.TimeoutExpired as exc:
            raise KeyedError("commonWrFailed", f"{host} did not answer: SSH, {int(timeout)} s", {"vendor": host, "detail": f"SSH, {int(timeout)} s"}) from exc
    if proc.returncode == 0:
        return proc
    if ssh_host_keys.refused(proc.stderr):
        raise ssh_host_keys.refusal(host)
    if (sshpass and proc.returncode == 5) or re.search(r"permission denied \([a-z,-]+\)", proc.stderr or "", re.I):
        if not password:
            raise KeyedError("cfgErrKey", "The device does not accept the SSH key of the Z9 server. Enter a password, or add the key to the device.")
        raise KeyedError("vndErrLogin", "The device refused the sign-in. Check the user name and the password.")
    return proc


def _why(proc: Any, password: str) -> str:
    said = redact_secret(proc.stderr or proc.stdout or f"SSH {proc.returncode}", password)
    return " ".join(re.sub(r"(?m)^(Connected to|Warning: Permanently added) .*$", "", said).split())[-220:]


def _no_answer(proc: Any, host: str, password: str) -> KeyedError:
    why = _why(proc, password)
    return KeyedError("commonWrFailed", f"{host} did not answer: {why}", {"vendor": host, "detail": why})


def run_with_password(host: str, port: int, user: str, password: str, command: str, timeout: float, stdin: str = "") -> str:
    """The output of the command, or of the lines typed as stdin when the command is empty. KeyedError when there is no ssh, no answer, a refused password or an exit code other than 0."""
    if not user or not password:
        raise KeyedError("errSetUpFirst", f"SSH {host} is not set up. Save its address and sign-in details in Settings first.", {"service": f"SSH {host}"})
    safe_user = re.sub(r"[^A-Za-z0-9._@\\-]", "", user).lstrip("-") or "Administrator"
    args = [_program("ssh"), "-p", str(int(port)), *ssh_host_keys.options(), "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=6", "-o", "PubkeyAuthentication=no",
            "-o", "NumberOfPasswordPrompts=1", "-l", safe_user, "--", host, *([command] if command else [])]
    proc = _run(args, host, password, timeout, **({"input": stdin} if stdin else {"stdin": subprocess.DEVNULL}))
    if proc.returncode:
        raise _no_answer(proc, host, password)
    return proc.stdout or ""


def quoted(path: str) -> str:
    """A path for the orders of sftp."""
    return '"' + re.sub(r'(["\\])', r"\\\1", re.sub(r"[\r\n]", "", path)) + '"'


def sftp(host: str, port: int, user: str, password: str, orders: list[str], timeout: float, cwd: str | None = None) -> None:
    """Runs the orders over SFTP until one fails. Without a password, the SSH key of the server signs in. KeyedError as above, and uploadFailed when an order was refused."""
    if not user:
        raise KeyedError("errSetUpFirst", f"SFTP {host} is not set up. Save its address and sign-in details in Settings first.", {"service": f"SFTP {host}"})
    # -b turns questions off, but ssh takes the first BatchMode it is given
    sign_in = ["-o", "BatchMode=no", "-o", "PubkeyAuthentication=no", "-o", "NumberOfPasswordPrompts=1"] if password else ["-o", "BatchMode=yes"]
    name = f"[{host.strip('[]')}]" if ":" in host else host
    args = [_program("sftp"), *sign_in, *ssh_host_keys.options(), "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=6", "-P", str(int(port)),
            "-o", "User=" + (re.sub(r"[^A-Za-z0-9._@\\-]", "", user).lstrip("-") or "root"), "-b", "-", "--", name]
    proc = _run(args, host, password, timeout, input="".join(f"{o}\n" for o in orders), cwd=cwd)
    if proc.returncode == 1 and "Connection closed" not in (proc.stderr or ""):  # signed in, but something was refused
        why = _why(proc, password)
        raise KeyedError("uploadFailed", f"The file did not get to {host}: {why}", {"host": host, "detail": why})
    if proc.returncode:
        raise _no_answer(proc, host, password)


def upload(host: str, port: int, user: str, password: str, folder: str, files: list[tuple[str, bytes]], timeout: float = 40.0, make: list[str] | None = None) -> None:
    """Writes the files over SFTP, after making the folders in make. An empty folder is the one the user starts in."""
    folder = folder.rstrip("/")
    with tempfile.TemporaryDirectory(prefix="z9-sftp-", ignore_cleanup_errors=True) as tmp:
        for i, (_, data) in enumerate(files):
            Path(tmp, str(i)).write_bytes(data)
        # a leading "-" lets it go on when the folder exists already
        sftp(host, port, user, password, [*(f"-mkdir {quoted(d)}" for d in make or []),
                                          *(f"put {i} {quoted(f'{folder}/{n}' if folder else n)}" for i, (n, _) in enumerate(files))], timeout, tmp)
