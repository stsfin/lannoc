"""The Windows program as a service, with a stand-in for Windows. packaging/windows/test-installer.ps1 tries the real one."""
from __future__ import annotations

import _paths  # noqa: F401
import importlib.util
import os
import signal
import sys
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

WINDOWS = Path(__file__).resolve().parent.parent / "packaging" / "windows"


def load(name: str):
    with mock.patch.object(sys, "path", [str(WINDOWS), *sys.path]):
        spec = importlib.util.spec_from_file_location(f"{name}_service_test", WINDOWS / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod


class FakeWindows:
    """What the service control manager does: calls the service, notes its states, and sends it a control."""

    def __init__(self, service) -> None:
        self.service, self.states, self.handler = service, [], None

    def RegisterServiceCtrlHandlerExW(self, _name, handler, _context):
        self.handler = handler
        return 1

    def SetServiceStatus(self, _handle, status):
        self.states.append(status._obj.state)

    def StartServiceCtrlDispatcherW(self, table):
        table[0].main(0, None)

    def stop(self) -> None:
        for _ in range(100):
            if self.service.RUNNING in self.states:
                break
            time.sleep(0.05)
        self.handler(self.service.CONTROL_STOP, 0, None, None)


class RunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = load("z9_win_service")
        self.windows = FakeWindows(self.service)
        self.left: list[int] = []

    def test_windows_stops_it_through_sigterm(self) -> None:
        s, over = self.service, threading.Event()
        before = signal.getsignal(signal.SIGTERM)
        self.addCleanup(signal.signal, signal.SIGTERM, before)

        def server() -> None:
            signal.signal(signal.SIGTERM, lambda *_: over.set())
            threading.Thread(target=self.windows.stop, daemon=True).start()
            for _ in range(200):
                if over.wait(0.05):
                    return
        s.run(server, lambda: True, self.windows, self.left.append)
        self.assertTrue(over.is_set())
        self.assertEqual(self.windows.states, [s.START_PENDING, s.RUNNING, s.STOP_PENDING, s.STOPPED])
        self.assertEqual(self.left, [0])

    def test_after_a_crash_windows_has_to_start_it_again(self) -> None:
        def server() -> None:
            raise SystemExit("synthetic")
        with mock.patch.object(self.service.traceback, "print_exc"):
            self.service.run(server, lambda: False, self.windows, self.left.append)
        self.assertNotIn(self.service.STOPPED, self.windows.states)  # "stopped" would count as meant
        self.assertEqual(self.left, [1])


class InstallTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = load("z9_win_service")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.old, self.new = Path(tmp.name) / "old", Path(tmp.name) / "new"
        (self.old / "sub").mkdir(parents=True)
        self.new.mkdir()
        for name in ("topology.json", "settings.json", "sub/topology.json", "lannoc.log"):
            (self.old / name).write_text("old", encoding="utf-8")

    def test_the_data_is_copied_once(self) -> None:
        self.assertTrue(self.service.copy_data(self.old, self.new))
        self.assertEqual(sorted(p.relative_to(self.new).as_posix() for p in self.new.rglob("*.json")), ["settings.json", "sub/topology.json", "topology.json"])
        self.assertFalse((self.new / "lannoc.log").exists())
        (self.new / "settings.json").write_text("new", encoding="utf-8")
        self.assertFalse(self.service.copy_data(self.old, self.new))
        self.assertEqual((self.new / "settings.json").read_text(encoding="utf-8"), "new")
        self.assertEqual((self.old / "settings.json").read_text(encoding="utf-8"), "old")

    def test_an_interrupted_copy_is_made_again(self) -> None:
        with mock.patch.object(self.service.shutil, "copy2", side_effect=OSError("synthetic")), self.assertRaises(OSError):
            self.service.copy_data(self.old, self.new)
        self.assertFalse((self.new / "topology.json").exists())
        self.assertTrue(self.service.copy_data(self.old, self.new))

    def test_without_an_old_map_nothing_is_copied(self) -> None:
        (self.old / "topology.json").unlink()
        self.assertFalse(self.service.copy_data(self.old, self.new))
        self.assertEqual(list(self.new.iterdir()), [])

    def test_a_folder_that_somebody_else_has_made_is_not_used(self) -> None:
        with mock.patch.object(self.service, "_owner", return_value="S-1-5-21-1-2-3-1001"), mock.patch.object(self.service, "_tool") as tool:
            with self.assertRaises(RuntimeError):
                self.service._make_folder(self.new)
            tool.assert_not_called()
        with mock.patch.object(self.service, "_owner", return_value=self.service.ADMINS), mock.patch.object(self.service, "_tool") as tool:
            self.service._make_folder(self.new)
        self.assertIn("/inheritance:r", tool.call_args.args)

    def test_the_state_is_read_in_any_language(self) -> None:
        with mock.patch.object(self.service, "_tool", return_value="SERVICE_NAME: x\n        TYPE  : 10  WIN32\n        STATE              : 4  RUNNING\n"):
            self.assertEqual(self.service._state(), 4)
        with mock.patch.object(self.service, "_tool", return_value="[SC] EnumQueryServicesStatus: 1060"):
            self.assertEqual(self.service._state(), 0)


class PublicNetworkTests(unittest.TestCase):
    def test_who_is_kept_away(self) -> None:
        import z9_windows_network as net
        for answer, blocked in {"1|3": True, "1|1,2": True, "0|3": False, "1|0": False, "1|7": False, "1|3,4": False, "1|": False, "": False}.items():
            self.assertEqual(net.is_blocked(answer + "\r\n"), blocked, answer)

    def test_only_the_service_asks_windows(self) -> None:
        import z9_windows_network as net
        asked = threading.Event()

        def answer() -> str:
            asked.set()
            return "1|3"
        with mock.patch.object(net, "_ask", answer), mock.patch.dict(net._state, {"blocked": False, "until": 0.0}):
            with mock.patch.dict(os.environ, {"Z9_WINDOWS_SERVICE": ""}):
                self.assertFalse(net.public_network())
                self.assertFalse(asked.is_set())
            with mock.patch.dict(os.environ, {"Z9_WINDOWS_SERVICE": "1"}):
                net.public_network()
                self.assertTrue(asked.wait(5))
                for _ in range(100):
                    if net.public_network():
                        break
                    time.sleep(0.02)
                self.assertTrue(net.public_network())


class StartTests(unittest.TestCase):
    """Z9.exe from the start menu of a computer where Z9 is a service."""

    def setUp(self) -> None:
        self.win = load("z9_win")
        for p in (mock.patch.object(sys, "frozen", True, create=True), mock.patch.dict(os.environ),
                  mock.patch.object(self.win.service, "settings", return_value={"HOST": "0.0.0.0", "PORT": "9000"}),
                  mock.patch.object(self.win.service, "is_admin", return_value=False)):
            p.start()
            self.addCleanup(p.stop)

    def start(self, *args: str, up: bool = True):
        with mock.patch.object(sys, "argv", ["Z9.exe", *args]), mock.patch.object(self.win, "_ping", return_value=up), \
                mock.patch.object(self.win, "_show") as show, mock.patch.object(self.win.webbrowser, "open") as browser, \
                mock.patch.object(self.win.service, "run_as_admin", return_value=True) as admin:
            self.win.main()
        return show, browser, admin

    def test_it_only_opens_the_page(self) -> None:
        show, browser, _ = self.start()
        browser.assert_called_once_with("http://127.0.0.1:9000/")
        show.assert_not_called()
        self.assertFalse(self.start("--no-browser")[1].called)

    def test_it_says_when_the_service_is_off(self) -> None:
        show, browser, _ = self.start(up=False)
        self.assertIn("services.msc", show.call_args.args[0])
        browser.assert_not_called()

    def test_an_emergency_code_needs_an_administrator(self) -> None:
        _, browser, admin = self.start("--break-glass")
        self.assertEqual(admin.call_args.args[1], ["--break-glass", "--no-browser"])
        browser.assert_called_once_with("http://127.0.0.1:9000/#break-glass")

    def test_the_installer_hears_what_went_wrong(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(self.win.service, "install", side_effect=RuntimeError("synthetic reason")):
            note = Path(tmp) / "note.txt"
            with self.assertRaises(SystemExit):
                self.start("--install-service", "--tell", str(note), "--copy-from", "C:\\x y")
            self.assertEqual(note.read_text(encoding="utf-8-sig"), "synthetic reason")
            self.assertEqual(self.win.service.install.call_args.args[1:], ("C:\\x y", ""))


class StorePackageTests(unittest.TestCase):
    def test_the_entry_for_emergency_codes(self) -> None:
        root = ET.fromstring((WINDOWS / "msix" / "AppxManifest.xml").read_text(encoding="utf-8").replace("__VERSION__", "1.2.3.0"))
        ids = [a.get("Id") for a in root.iter("{http://schemas.microsoft.com/appx/manifest/foundation/windows10}Application")]
        self.assertEqual(ids, ["Z9ControlCenter", "Z9EmergencyCode"])
        self.assertIn(f'"!{ids[1]}"', (WINDOWS / "z9_win.py").read_text(encoding="utf-8"))
        self.assertEqual([a.get("Alias") for a in root.iter("{http://schemas.microsoft.com/appx/manifest/desktop/windows10}ExecutionAlias")], ["z9.exe"])


if __name__ == "__main__":
    unittest.main()
