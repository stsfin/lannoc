"""Windows desktop launcher for Z9 Control Center (PyInstaller entry point).

- Code and web assets are read from the bundle folder; user data lives in %LOCALAPPDATA%\\Z9 Control Center, or in %LOCALAPPDATA%\\LAN NOC
  when that folder is there: installs from before 5.41 keep it.
- Installed from the Microsoft Store, its data is in %USERPROFILE%\\Z9 Control Center. Windows gives a Store app a private copy of
  %LOCALAPPDATA% and deletes it with the app.
- Listens on 127.0.0.1 by default. Set HOST=0.0.0.0 (user environment variable) to serve the LAN.
- A second launch only opens the browser on the running instance.
- "Z9.exe --break-glass" shows a one-time code for signing in as an administrator (docs/manual/break-glass.md).
- On first run it opens the page that makes the first account
  with the one-time setup token already filled in, since a windowed app has no console to show it.
"""
from __future__ import annotations

import os
import shutil
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path


def _app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parents[2]  # repo root when run from source


def _default_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    old = Path(base) / "LAN NOC"
    return old if old.is_dir() else Path(base) / "Z9 Control Center"


def _from_store() -> bool:
    """Whether Windows runs this as an installed package (MSIX)."""
    import ctypes
    if not hasattr(ctypes, "windll"):
        return False
    size = ctypes.c_uint32(0)
    return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(size), None) != 15700  # APPMODEL_ERROR_NO_PACKAGE


def _store_data_dir() -> Path:
    """The data folder of the Store app. The first start copies what the ordinary Windows program has, and leaves that as it is."""
    here = Path(os.environ.get("USERPROFILE") or Path.home()) / "Z9 Control Center"
    before = _default_data_dir()
    if not here.exists() and before.is_dir():
        part = here.with_name(here.name + ".copying")  # a copy that was interrupted never counts as the data
        shutil.rmtree(part, ignore_errors=True)
        try:
            shutil.copytree(before, part)
            part.rename(here)
        except OSError as exc:
            _show(f"The data of the earlier installation could not be copied from {before} to {here}: {exc}")
            raise
    return here


def _ping(url: str, timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(url + "/api/ping", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def _show(text: str) -> None:
    """In a window: a windowed program has no console, and the log is no place for a code."""
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, text, "Z9 Control Center", 0x30 | 0x10000 | 0x40000)  # warning sign, in front of the others


def _break_glass(app_dir: Path, data_dir: Path, args: list[str]) -> None:
    sys.path[:0] = [str(d) for d in (app_dir / "modules").glob("*") if d.is_dir()]
    try:
        from z9_break_glass import issue_break_glass_token, ttl_from_args
        res = issue_break_glass_token(data_dir, ttl_minutes=ttl_from_args(args))
    except Exception as exc:
        _show(f"No emergency code could be made: {exc}")
        raise
    _show(f"Emergency code, valid once and for {res['ttl_minutes']} minutes:\n\n{res['token']}\n\n"
          "Press Ctrl+C to copy this text. OK opens the page where you enter the code.")


def _open_when_ready(url: str, data_dir: Path, emergency: bool = False) -> None:
    for _ in range(240):
        if _ping(url):
            break
        time.sleep(0.25)
    else:
        return
    token_file = data_dir / "setup-token.txt"
    target = url + "/"
    if token_file.is_file():
        tok = token_file.read_text(encoding="utf-8").strip()
        if tok:
            # Fragment, not query: it never reaches the server log or a Referer header.
            target = f"{url}/setup.html#token={tok}"
    elif emergency:
        target = url + "/#break-glass"
    webbrowser.open(target)


def main() -> None:
    args = sys.argv[1:]
    no_browser = "--no-browser" in args

    emergency = "--break-glass" in args
    url = f"http://127.0.0.1:{os.environ.get('PORT') or '8765'}"

    app_dir = _app_dir()
    store = _from_store()
    os.environ["Z9_STORE_APP"] = "1" if store else ""  # z9_self_update.py leaves updates to the Store
    if store and not emergency and _ping(url):  # the ordinary program may be running: its data is not copied while it writes
        if not no_browser:
            webbrowser.open(url + "/")
        return
    data_dir = Path(os.environ.get("DATA_DIR") or (_store_data_dir() if store else _default_data_dir()))
    data_dir.mkdir(parents=True, exist_ok=True)

    os.environ.setdefault("APP_DIR", str(app_dir))
    os.environ.setdefault("DATA_DIR", str(data_dir))
    os.environ.setdefault("TOPOLOGY_PATH", str(data_dir / "topology.json"))
    os.environ.setdefault("HOST", "127.0.0.1")
    os.environ.setdefault("PORT", "8765")

    # A --windowed build has no console: send all output to a log file in the data folder.
    if getattr(sys, "frozen", False) or sys.stdout is None:
        old_log = data_dir / "lannoc.log"
        log = open(old_log if old_log.exists() else data_dir / "z9.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log

    if emergency:
        _break_glass(app_dir, data_dir, args)

    if _ping(url):  # already running: just bring up the UI
        if not no_browser:
            webbrowser.open(url + ("/#break-glass" if emergency else "/"))
        return

    if not no_browser:
        threading.Thread(target=_open_when_ready, args=(url, data_dir, emergency), daemon=True).start()

    sys.path.insert(0, str(app_dir))
    import serve_map  # noqa: E402  (must follow the environment setup above)

    serve_map.main()


if __name__ == "__main__":
    main()
