"""The switches of the Microsoft Store app, with a stand-in for Windows. packaging/windows/msix/test-msix.ps1 tries the real package."""
from __future__ import annotations

import _paths  # noqa: F401
import importlib.util
import json
import os
import socket
import sys
import tempfile
import time
import unittest
import urllib.request
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from unittest import mock

import z9_store_app as store
import z9_windows_network as net
import z9_windows_startup as startup
from live_server import LiveServerCase
from z9_http_server import OwnPortHTTPServer

ROOT = Path(__file__).resolve().parent.parent


class Hello(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # keeps the connection open

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *_args) -> None:
        pass


class Tls:
    def __init__(self) -> None:
        self.hosts: list[str] = []

    def listen_on(self, host: str) -> None:
        self.hosts.append(host)


class Request:
    def __init__(self, data_dir: Path, body: dict) -> None:
        self.data_dir, self._body, self.sent = data_dir, body, None

    def body(self) -> dict:
        return self._body

    def send(self, _status: int, answer: dict) -> None:
        self.sent = answer


class SwitchTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.tls = Path(tmp.name), Tls()
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.port = free.getsockname()[1]
        self.addCleanup(self._off)
        for p in (mock.patch.dict(os.environ, {"Z9_STORE_APP": "1", "Z9_ONLY_HERE": "1", "Z9_STORE_NETWORK": ""}),
                  mock.patch.object(store, "ANYONE", "127.0.0.1"),  # never opens a port to the network in a test
                  mock.patch.object(store, "startup", side_effect=lambda want=None: "on" if want else "off")):
            p.start()
            self.addCleanup(p.stop)

    def _off(self) -> None:
        if store._state["server"]:
            store._set_network(False)
        store._runtime.clear()

    def post(self, **body) -> dict:
        req = Request(self.dir, body)
        store._route_save(req)
        return req.sent

    def wait_closed(self) -> None:
        for _ in range(100):
            if store._state["server"] is None:
                with store._LOCK:  # the rest of it is done, too
                    return
            time.sleep(0.05)
        self.fail("still open")

    def test_the_network_can_connect_and_is_cut_off_again(self) -> None:
        store.start(self.dir, self.port, Hello, self.tls)
        self.assertIsNone(store._state["server"], "off until somebody turns it on")
        res = self.post(network=True)
        self.assertEqual((res["network"], os.environ["Z9_ONLY_HERE"], self.tls.hosts), (True, "", ["127.0.0.1"]))
        self.assertTrue(all(a.endswith(f":{self.port}/") for a in res["addresses"]))
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=5) as r:
            self.assertEqual(r.read(), b"ok")
        open_one = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        self.addCleanup(open_one.close)
        open_one.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
        self.assertIn(b"200", open_one.recv(4096))
        res = self.post(network=False)
        self.assertEqual((res["network"], res["addresses"]), (False, []))
        self.wait_closed()
        try:
            while open_one.recv(4096):
                pass
        except ConnectionError:
            pass
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", self.port), timeout=2)
        self.assertEqual(os.environ["Z9_ONLY_HERE"], "1")

    def test_the_choice_is_kept_for_the_next_start(self) -> None:
        store.start(self.dir, self.port, Hello, self.tls)
        self.post(network=True)
        self._off()
        store.start(self.dir, self.port, Hello, self.tls)
        self.assertIsNotNone(store._state["server"])
        self.post(network=False)
        self.wait_closed()
        store.start(self.dir, self.port, Hello, self.tls)
        self.assertIsNone(store._state["server"])

    def test_a_port_in_use_is_said_and_not_kept(self) -> None:
        store.start(self.dir, self.port, Hello, self.tls)
        with mock.patch.object(store, "OwnPortHTTPServer", side_effect=OSError("synthetic")), self.assertRaises(store.KeyedError) as stop:
            self.post(network=True)
        self.assertEqual(stop.exception.key, "storePortTaken")
        self.assertFalse((self.dir / "store-app.json").exists())

    def test_start_with_windows(self) -> None:
        store.start(self.dir, self.port, Hello, self.tls)
        self.assertEqual(self.post(startup=True)["startup"], "on")
        self.assertEqual(self.post(startup=False)["startup"], "off")
        self.assertFalse((self.dir / "store-app.json").exists(), "Windows keeps it")
        for wrong in ({}, {"startup": "yes"}, {"network": 1}):
            with self.assertRaises(ValueError):
                self.post(**wrong)

    def test_other_versions_have_no_switches(self) -> None:
        with mock.patch.dict(os.environ, {"Z9_STORE_APP": ""}):
            store.start(self.dir, self.port, Hello, self.tls)
            self.assertEqual(store._runtime, {})
            with self.assertRaises(ValueError):
                self.post(network=True)
            req = Request(self.dir, {})
            store._route_get(req)
            self.assertEqual(req.sent, {"ok": True, "storeApp": False})


class WindowsTests(unittest.TestCase):
    def test_without_a_package_nothing_is_claimed(self) -> None:
        with mock.patch("builtins.print"):
            self.assertEqual(startup.startup(), "")
        self.assertFalse(startup.started_at_sign_in())

    def test_a_choice_in_task_manager_is_told(self) -> None:
        with mock.patch.object(startup.ctypes, "WinDLL", object(), create=True):
            for state, word in {0: "off", 1: "blocked", 2: "on", 3: "blocked", 4: "on", 9: ""}.items():
                with mock.patch.object(startup, "_startup_task", return_value=state):
                    self.assertEqual(startup.startup(True), word)

    def test_a_public_network_is_told_to_the_store_app_too(self) -> None:
        for answer, blocked in (("1|", True), ("0|", False), ("1|7", False)):
            with mock.patch.dict(os.environ, {"Z9_STORE_NETWORK": "1"}), mock.patch.object(net, "_ask", return_value=answer), mock.patch.dict(net._state):
                net._look()
                self.assertEqual(net._state["blocked"], blocked, answer)


class PackageTests(unittest.TestCase):
    def test_the_manifest_fits_the_program(self) -> None:
        root = ET.parse(ROOT / "packaging" / "windows" / "msix" / "AppxManifest.xml").getroot()
        d, d2 = ("{http://schemas.microsoft.com/appx/manifest/desktop/windows10%s}" % x for x in ("", "/2"))
        task = root.find(f".//{d}StartupTask")
        self.assertEqual((task.get("TaskId"), task.get("Enabled")), (startup.TASK, "false"))
        rules = root.findall(f".//{d2}Rule")
        self.assertEqual({(r.get("LocalPortMin"), r.get("LocalPortMax"), r.get("Profile"), r.get("Direction")) for r in rules},
                         {("8765", "8765", "domainAndPrivate", "in"), ("8443", "8443", "domainAndPrivate", "in")})

    def test_no_browser_opens_at_sign_in(self) -> None:
        folder = ROOT / "packaging" / "windows"
        with mock.patch.object(sys, "path", [str(folder), *sys.path]):
            spec = importlib.util.spec_from_file_location("z9_win_sign_in", folder / "z9_win.py")
            win = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(win)
            for by_itself in (True, False):
                with mock.patch.object(win, "_from_store", return_value=True), mock.patch.object(win, "_ping", return_value=True), mock.patch.dict(os.environ), \
                        mock.patch.object(startup, "started_at_sign_in", return_value=by_itself), \
                        mock.patch.object(win.webbrowser, "open") as browser, mock.patch.object(sys, "argv", ["Z9.exe"]):
                    win.main()
                self.assertEqual(browser.called, not by_itself)


class RouteTests(LiveServerCase):
    def test_only_an_administrator_changes_it(self) -> None:
        self.assertEqual(self.call("GET", "/api/store-app")[1], {"ok": True, "storeApp": False})
        self.assertEqual(self.call("POST", "/api/store-app", {"network": True}, token=False)[0], 401)
        self.assertEqual(self.call("POST", "/api/store-app", {"network": True})[0], 400)
        for paths in (self.sm.ADMIN_PROTECTED_POST_PATHS, self.sm.SETTINGS_RBAC_POST_PATHS):
            self.assertIn("/api/store-app", paths)


if __name__ == "__main__":
    unittest.main()
