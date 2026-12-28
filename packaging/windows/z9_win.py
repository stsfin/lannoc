"""Windows desktop launcher for Z9 Control Center (PyInstaller entry point).

- Code and web assets are read from the bundle folder; user data lives in %LOCALAPPDATA%\\Z9 Control Center, or in %LOCALAPPDATA%\\LAN NOC
  when that folder is there: installs from before 5.41 keep it.
- Listens on 127.0.0.1 by default. Set HOST=0.0.0.0 (user environment variable) to serve the LAN.
- A second launch only opens the browser on the running instance.
- "Z9.exe --break-glass" shows a one-time code for signing in as an administrator (docs/manual/break-glass.md).
- On first run (or after upgrading an install without a PIN) it opens the Admin PIN setup page
  with the one-time setup token already filled in, since a windowed app has no console to show it.
"""
from __future__ import annotations

import os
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

    app_dir = _app_dir()
    data_dir = Path(os.environ.get("DATA_DIR") or _default_data_dir())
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

    emergency = "--break-glass" in args
    if emergency:
        _break_glass(app_dir, data_dir, args)

    url = f"http://127.0.0.1:{os.environ['PORT']}"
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
