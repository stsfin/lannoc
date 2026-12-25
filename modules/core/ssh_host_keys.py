"""Which SSH devices Z9 has signed in to: the host key of each is kept from the first sign-in, and a device that shows another key later gets no password and no command.

The keys are in ssh_known_hosts in the data folder, in the format of OpenSSH, which does the comparing. A device that was
replaced or installed again has to be forgotten in Settings before Z9 signs in to it again.
"""
from __future__ import annotations

import base64
import hashlib
import os
import threading
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError

data_dir: Callable[[], Path] = lambda: Path(os.environ.get("DATA_DIR") or ".")  # serve_map.py gives its own
_lock = threading.Lock()


def _file() -> Path:
    return data_dir() / "ssh_known_hosts"


def options() -> list[str]:
    """For ssh, sftp and scp: a new device is remembered, a changed one refused."""
    path = _file().absolute()
    path.parent.mkdir(parents=True, exist_ok=True)
    name = path.as_posix().replace("%", "%%")
    return ["-o", "StrictHostKeyChecking=accept-new", "-o", f'UserKnownHostsFile="{name}"', "-o", "HashKnownHosts=no"]


def refused(said: Any) -> bool:
    """Whether ssh stopped because the device has another key than before."""
    text = said.decode("utf-8", "replace") if isinstance(said, bytes) else str(said or "")
    return "HOST IDENTIFICATION HAS CHANGED" in text or "Host key verification failed" in text


def refusal(host: str) -> KeyedError:
    return KeyedError("sshKeyChanged", f"{host} has another SSH key than before, so Z9 did not sign in: it may be a different device. If you replaced or reinstalled it, "
                      "choose Forget for it in Settings, on the card Known SSH Devices, and try again.", {"host": host})


def _lines() -> list[str]:
    try:
        return _file().read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return []


def known() -> list[dict[str, str]]:
    """One row for each device: its name as ssh writes it (an address, or [address]:port) and the fingerprints of its keys."""
    rows: dict[str, dict[str, str]] = {}
    for line in _lines():
        parts = line.split()
        if len(parts) < 3 or parts[0].startswith(("#", "@")):
            continue
        try:
            mark = "SHA256:" + base64.b64encode(hashlib.sha256(base64.b64decode(parts[2])).digest()).decode().rstrip("=")
        except ValueError:
            continue
        row = rows.setdefault(parts[0], {"host": parts[0], "fingerprint": ""})
        row["fingerprint"] = " ".join(filter(None, (row["fingerprint"], mark)))
    return sorted(rows.values(), key=lambda r: r["host"])


def forget(host: str) -> bool:
    with _lock:
        lines = _lines()
        kept = [line for line in lines if line.split()[:1] != [host]]
        if len(kept) == len(lines):
            return False
        path = _file()
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text("".join(f"{line}\n" for line in kept), encoding="utf-8", newline="\n")
        os.replace(tmp, path)
    return True


def _route_known(req: Any) -> None:
    req.send(200, {"ok": True, "devices": known()})


def _route_forget(req: Any) -> None:
    forget(str(req.body().get("host") or ""))
    req.send(200, {"ok": True, "devices": known()})


ROUTES = [
    ("GET", "/api/ssh/known-devices", _route_known, None),
    ("POST", "/api/ssh/known-devices/forget", _route_forget, None),
]