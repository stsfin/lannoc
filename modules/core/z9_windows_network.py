"""Whether Windows keeps other computers away from Z9, because it takes the network for a public one.

The firewall rule of the installer, and that of the Microsoft Store app, lets in private and company networks. A new server is often in a "public" one: Z9 runs, and nobody
can reach it. The page says so where teams and agents are set up (publicNetwork in business_mode.py).
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path

_EVERY = 120.0  # seconds: somebody who has just changed it wants to see the notice go
_ASK = ("$n = @(Get-NetConnectionProfile | Where-Object { [int]$_.NetworkCategory -eq 0 }).Count; "
        "$r = @(Get-NetFirewallRule -DisplayName 'Z9 Control Center' -ErrorAction SilentlyContinue | Where-Object { [int]$_.Enabled -eq 1 } | ForEach-Object { [int]$_.Profile }); "
        "\"$n|$($r -join ',')\"")
_LOCK = threading.Lock()
_state = {"blocked": False, "until": 0.0}


def _ask() -> str:
    exe = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    return subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", _ASK], capture_output=True, text=True, timeout=60, env=env,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout


def is_blocked(answer: str) -> bool:
    """The answer is the number of public networks, and the networks each rule lets in: 0 is every network, else 4 is the public one."""
    networks, _, rules = answer.strip().partition("|")
    lets_in = [int(x) for x in rules.split(",") if x.strip().isdigit()]
    if not networks.isdigit() or int(networks) == 0 or not lets_in:  # without our rule, somebody else looks after the firewall
        return False
    return not any(x == 0 or x & 4 for x in lets_in)


def _look() -> None:
    try:
        answer = _ask().strip()
        if os.environ.get("Z9_STORE_NETWORK") and answer.endswith("|"):
            answer += "3"  # the rule of the Store app comes with its package, under a name that Windows chooses
        _state["blocked"] = is_blocked(answer)
    except (OSError, subprocess.SubprocessError):
        pass  # the last answer stands


def ask_again() -> None:
    _state.update(blocked=False, until=0.0)


def public_network() -> bool:
    """What was found last. Windows takes seconds to answer, so it is asked in the background."""
    if not (os.environ.get("Z9_WINDOWS_SERVICE") or os.environ.get("Z9_STORE_NETWORK")):
        return False
    with _LOCK:
        if time.monotonic() >= _state["until"]:
            _state["until"] = time.monotonic() + _EVERY
            threading.Thread(target=_look, name="windows-network", daemon=True).start()
    return bool(_state["blocked"])
