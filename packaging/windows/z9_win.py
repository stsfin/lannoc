"""Windows desktop launcher for Z9 Control Center (PyInstaller entry point).

- Code and web assets are read from the bundle folder; user data lives in %LOCALAPPDATA%\\Z9 Control Center, or in %LOCALAPPDATA%\\LAN NOC
  when that folder is there: installs from before 5.41 keep it.
- The Microsoft Store app can start when its user signs in to Windows, and can answer other computers: modules/core/z9_store_app.py.
- Installed from the Microsoft Store, its data is in %USERPROFILE%\\Z9 Control Center. Windows gives a Store app a private copy of
  %LOCALAPPDATA% and deletes it with the app.
- Listens on 127.0.0.1 by default. The installer can set it up for the whole network instead: as a Windows service, see z9_win_service.py.
  "Z9.exe" then only opens the page of that service.
- A second launch only opens the browser on the running instance.
- "Z9.exe --break-glass" (Store app: "z9 --break-glass", or "Z9 emergency code" in the start menu) shows a one-time code for signing in as an administrator (docs/manual/break-glass.md).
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

import z9_win_service as service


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


def _is_emergency_entry() -> bool:
    """Started from "Z9 emergency code" in the start menu, the second entry of the Store app (msix/AppxManifest.xml)."""
    import ctypes
    if not hasattr(ctypes, "windll"):
        return False
    size = ctypes.c_uint32(300)
    name = ctypes.create_unicode_buffer(size.value)
    return ctypes.windll.kernel32.GetCurrentApplicationUserModelId(ctypes.byref(size), name) == 0 and name.value.endswith("!Z9EmergencyCode")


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


def _by_itself(app_dir: Path) -> bool:
    """Started by Windows when the user signed in. Nobody asked to see the page then."""
    sys.path.insert(0, str(app_dir / "modules" / "core"))
    from z9_windows_startup import started_at_sign_in
    return started_at_sign_in()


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


def _option(args: list[str], name: str) -> str:
    return args[args.index(name) + 1] if name in args[:-1] else ""


def _set_up_service(args: list[str]) -> None:
    """For the installer, which shows the reason when it fails."""
    try:
        if "--remove-service" in args:
            service.remove()
        else:
            service.install(sys.executable, _option(args, "--copy-from"), _option(args, "--port"))
    except Exception as exc:
        if note := _option(args, "--tell"):
            Path(note).write_text(str(exc), encoding="utf-8-sig")
        sys.exit(1)


def _open_service(args: list[str], url: str) -> None:
    """Z9 runs as a service here. A second one, with data of its own, is never started beside it."""
    if "--break-glass" in args:  # only an administrator may read and write the data of the service
        if service.run_as_admin(sys.executable, [*args, "--no-browser"]) and _ping(url):
            webbrowser.open(url + "/#break-glass")
    elif _ping(url, 5):
        if "--no-browser" not in args:
            webbrowser.open(url + "/")
    else:
        _show(f"The service \"{service.TITLE}\" does not answer at {url}. Start it in services.msc, or look at the end of z9.log in {service.data_dir()}.")


def main() -> None:
    args = sys.argv[1:]
    if "--install-service" in args or "--remove-service" in args:
        return _set_up_service(args)
    no_browser = "--no-browser" in args
    as_service = "--service" in args

    emergency = "--break-glass" in args
    installed = service.settings(sys.executable) if getattr(sys, "frozen", False) else None
    if installed is not None:
        os.environ.update(installed)
    url = f"http://127.0.0.1:{os.environ.get('PORT') or '8765'}"
    if installed is not None and not as_service and not (emergency and service.is_admin()):
        return _open_service(args, url)

    app_dir = _app_dir()
    store = _from_store()
    emergency = emergency or (store and _is_emergency_entry())
    os.environ["Z9_STORE_APP"] = "1" if store else ""  # z9_self_update.py leaves updates to the Store
    if store and not emergency:
        no_browser = no_browser or _by_itself(app_dir)
    if store and not emergency and _ping(url):  # the ordinary program may be running: its data is not copied while it writes
        if not no_browser:
            webbrowser.open(url + "/")
        return
    default = service.data_dir if installed is not None or as_service else _store_data_dir if store else _default_data_dir
    data_dir = Path(os.environ.get("DATA_DIR") or default())
    data_dir.mkdir(parents=True, exist_ok=True)

    os.environ.setdefault("APP_DIR", str(app_dir))
    os.environ.setdefault("DATA_DIR", str(data_dir))
    os.environ.setdefault("TOPOLOGY_PATH", str(data_dir / "topology.json"))
    os.environ.setdefault("HOST", "0.0.0.0" if as_service else "127.0.0.1")
    os.environ["Z9_WINDOWS_SERVICE"] = "1" if as_service else ""  # a service may not install updates
    os.environ["Z9_ONLY_HERE"] = "1" if os.environ["HOST"] in ("127.0.0.1", "localhost", "::1") else ""  # the page says so to teams
    os.environ.setdefault("PORT", "8765")

    # A --windowed build has no console: send all output to a log file in the data folder.
    if getattr(sys, "frozen", False) or sys.stdout is None:
        old_log = data_dir / "lannoc.log"
        log = open(old_log if old_log.exists() else data_dir / "z9.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log

    if emergency:
        _break_glass(app_dir, data_dir, args)

    if as_service:
        os.chdir(data_dir)
        sys.path.insert(0, str(app_dir))

        def serve() -> None:
            import serve_map
            serve_map.main()
        return service.run(serve, lambda: _ping(url))

    if _ping(url):  # already running: just bring up the UI
        if not no_browser:
            webbrowser.open(url + ("/#break-glass" if emergency else "/"))
        return

    if not no_browser:
        threading.Thread(target=_open_when_ready, args=(url, data_dir, emergency), daemon=True).start()

    sys.path.insert(0, str(app_dir))
    import serve_map  # noqa: E402  (must follow the environment setup above)
    from z9_windows_network import public_network
    public_network()  # the first answer takes seconds: it is there when the page is opened

    serve_map.main()


if __name__ == "__main__":
    main()
