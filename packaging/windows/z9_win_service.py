"""Z9 Control Center as a Windows service, for a server that other computers open in their browser.

The installer calls "Z9.exe --install-service" and "--remove-service" as an administrator; Windows starts "Z9.exe --service".
The service runs as its own account (NT SERVICE\\Z9ControlCenter), which is no administrator. Its data is in
%ProgramData%\\Z9 Control Center, for administrators and the service only. HOST and PORT stand in the registry, in the value
Environment of the service.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import signal
import subprocess
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Callable

NAME = "Z9ControlCenter"
TITLE = "Z9 Control Center"
ACCOUNT = rf"NT SERVICE\{NAME}"
KEY = rf"SYSTEM\CurrentControlSet\Services\{NAME}"
ADMINS, SYSTEM = "S-1-5-32-544", "S-1-5-18"
STOPPED, START_PENDING, STOP_PENDING, RUNNING = 1, 2, 3, 4
CONTROL_STOP, CONTROL_INTERROGATE, CONTROL_SHUTDOWN = 1, 4, 5


def data_dir() -> Path:
    return Path(os.environ.get("ProgramData") or r"C:\ProgramData") / TITLE


def settings(program: str) -> dict[str, str] | None:
    """HOST, PORT and the like when this very program is installed as the service, otherwise None."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, KEY) as key:
            if f'"{program}"'.lower() not in str(winreg.QueryValueEx(key, "ImagePath")[0]).lower():
                return None
            try:
                lines = winreg.QueryValueEx(key, "Environment")[0]
            except OSError:
                lines = []
    except (ImportError, OSError):
        return None
    return dict(line.split("=", 1) for line in lines if "=" in line)


def is_admin() -> bool:
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def run_as_admin(program: str, args: list[str]) -> bool:
    """Windows asks the user first."""
    return ctypes.windll.shell32.ShellExecuteW(None, "runas", program, subprocess.list2cmdline(args), None, 1) > 32


# ── Installing and removing ─────────────────────────────────────────────
def _tool(*cmd: str, may_fail: bool = False) -> str:
    exe = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / cmd[0]
    # PowerShell 7 hands its own modules down to what it starts: Windows PowerShell can't load them.
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    p = subprocess.run([str(exe), *cmd[1:]], env=env, capture_output=True, text=True, errors="replace", timeout=180, creationflags=0x08000000)  # no window
    if p.returncode and not may_fail:
        raise RuntimeError(f"{cmd[0]} {cmd[1]} ended with {p.returncode}: {(p.stdout + p.stderr).strip()[:300]}")
    return p.stdout


def _state() -> int:
    """0: there is no such service."""
    line = next((x for x in _tool("sc.exe", "query", NAME, may_fail=True).splitlines() if x.strip().startswith("STATE")), ": 0")
    return int(line.split(":", 1)[1].split()[0])


def _wait_for(state: int, seconds: float) -> bool:
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if _state() == state:
            return True
        time.sleep(0.5)
    return False


def _owner(folder: Path) -> str:
    return _tool(r"WindowsPowerShell\v1.0\powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 f"(Get-Acl -LiteralPath '{str(folder).replace(chr(39), chr(39) * 2)}').GetOwner([Security.Principal.SecurityIdentifier]).Value").strip()


def _make_folder(folder: Path) -> None:
    """Everybody may make folders in ProgramData: one that somebody else has put there is not used, it could hold their accounts."""
    if folder.exists() and (folder.is_symlink() or folder.is_junction() or _owner(folder) not in (ADMINS, SYSTEM)):
        raise RuntimeError(f"{folder} was not made by an administrator. Look what it is, move it away and run the installer again.")
    folder.mkdir(parents=True, exist_ok=True)
    _tool("icacls.exe", str(folder), "/setowner", f"*{ADMINS}")
    _tool("icacls.exe", str(folder), "/inheritance:r", "/grant:r", f"*{SYSTEM}:(OI)(CI)F", f"*{ADMINS}:(OI)(CI)F", f"{ACCOUNT}:(OI)(CI)M")


def copy_data(source: Path, folder: Path) -> bool:
    """The data of an installation for one user, which stays as it is. Only into a folder without a map: the map is copied last."""
    if not (source / "topology.json").is_file() or (folder / "topology.json").exists():
        return False
    later = ("topology.json", "z9.log", "lannoc.log")  # the server begins a log of its own
    shutil.copytree(source, folder, dirs_exist_ok=True, ignore=lambda at, names: later if Path(at) == source else ())
    shutil.copy2(source / "topology.json", folder / "topology.json")
    return True


def install(program: str, copy_from: str = "", port: str = "") -> None:
    import winreg
    _tool("sc.exe", "stop", NAME, may_fail=True)
    there = _state()
    if there and not _wait_for(STOPPED, 40):
        raise RuntimeError("The service that is running could not be stopped.")
    _tool("sc.exe", "config" if there else "create", NAME, "binPath=", f'"{program}" --service', "start=", "auto",
          "obj=", ACCOUNT, "DisplayName=", TITLE, "depend=", "Tcpip")
    _tool("sc.exe", "description", NAME, "The map, the web page and the server for the agents.")
    _tool("sc.exe", "failure", NAME, "reset=", "86400", "actions=", "restart/5000/restart/30000/restart/60000")
    env = {"HOST": "0.0.0.0", "PORT": "8765", **(settings(program) or {})}
    if port:
        env["PORT"] = str(int(port))
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "Environment", 0, winreg.REG_MULTI_SZ, [f"{k}={v}" for k, v in env.items()])
    folder = Path(env.get("DATA_DIR") or data_dir())
    _make_folder(folder)
    if copy_from:
        copy_data(Path(copy_from), folder)
    _tool("netsh.exe", "advfirewall", "firewall", "delete", "rule", f"name={TITLE}", may_fail=True)
    _tool("netsh.exe", "advfirewall", "firewall", "add", "rule", f"name={TITLE}", "dir=in", "action=allow", f"program={program}",
          "profile=domain,private")
    _tool("sc.exe", "start", NAME)
    if not _wait_for(RUNNING, 120):
        raise RuntimeError(f"The service does not start. The reason is at the end of {folder / 'z9.log'}.")


def remove() -> None:
    """The data stays."""
    _tool("sc.exe", "stop", NAME, may_fail=True)
    if _state():
        _wait_for(STOPPED, 40)
        _tool("sc.exe", "delete", NAME)
    _tool("netsh.exe", "advfirewall", "firewall", "delete", "rule", f"name={TITLE}", may_fail=True)


# ── Running ─────────────────────────────────────────────────────────────
class _Status(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint32) for n in ("type", "state", "accepts", "exit_code", "own_code", "checkpoint", "wait_ms")]


_MAIN = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)(None, ctypes.c_uint32, ctypes.c_void_p)
_HANDLER = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)(ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p)


class _Entry(ctypes.Structure):
    _fields_ = [("name", ctypes.c_wchar_p), ("main", _MAIN)]


def _advapi() -> Any:
    api = ctypes.WinDLL("advapi32", use_last_error=True)
    api.RegisterServiceCtrlHandlerExW.argtypes = [ctypes.c_wchar_p, _HANDLER, ctypes.c_void_p]
    api.RegisterServiceCtrlHandlerExW.restype = ctypes.c_void_p
    api.SetServiceStatus.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Status)]
    api.StartServiceCtrlDispatcherW.argtypes = [ctypes.POINTER(_Entry)]
    return api


def run(work: Callable[[], None], answers: Callable[[], bool], api: Any = None, leave: Callable[[int], Any] = os._exit) -> None:
    """work is the server: it stays in the main thread, where it gets SIGTERM when Windows stops the service.

    A server that ends by itself leaves without a word to Windows, which then starts it again.
    """
    api = api or _advapi()
    called, over, told = threading.Event(), threading.Event(), threading.Event()
    state = {"handle": None, "now": START_PENDING}

    def tell(now: int, wait_ms: int = 0) -> None:
        state["now"] = now
        # Windows may stop it only while it runs: before that, nobody listens to SIGTERM.
        status = _Status(0x10, now, 5 if now == RUNNING else 0, 0, 0, 0, wait_ms)
        api.SetServiceStatus(state["handle"], ctypes.byref(status))

    def stop_hard() -> None:
        tell(STOPPED)
        leave(0)

    def on_control(control: int, _kind: int, _data: Any, _context: Any) -> int:
        if control in (CONTROL_STOP, CONTROL_SHUTDOWN):
            if state["now"] == RUNNING:
                tell(STOP_PENDING, 30000)
                late = threading.Timer(20, stop_hard)
                late.daemon = True
                late.start()
                signal.raise_signal(signal.SIGTERM)
            return 0
        return 0 if control == CONTROL_INTERROGATE else 120  # ERROR_CALL_NOT_IMPLEMENTED

    handler = _HANDLER(on_control)

    def service_main(_argc: int, _argv: Any) -> None:
        state["handle"] = api.RegisterServiceCtrlHandlerExW(NAME, handler, None)
        tell(START_PENDING, 120000)
        called.set()
        while not over.wait(0.3):
            if state["now"] == START_PENDING and answers():
                tell(RUNNING)
        if state["now"] == STOP_PENDING:
            tell(STOPPED)
        told.set()

    table = (_Entry * 2)(_Entry(NAME, _MAIN(service_main)), _Entry(None, _MAIN()))
    threading.Thread(target=api.StartServiceCtrlDispatcherW, args=(table,), daemon=True, name="z9-service").start()
    if not called.wait(30):
        print("[service] --service is for Windows itself: start the service in services.msc", flush=True)
        return leave(1)
    try:
        work()
    except BaseException:  # also SystemExit
        traceback.print_exc()
    over.set()
    told.wait(10)
    leave(0 if state["now"] == STOPPED else 1)
