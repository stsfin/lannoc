"""A real Z9 server on 127.0.0.1 with its own data folder, signed in as the administrator "admin" (or as "first" says), for route tests.

    from live_server import LiveServerCase

    class MyRouteTests(LiveServerCase):
        def test_it(self):
            self.assertEqual(self.call("GET", "/api/...")[0], 200)

serve_map keeps its paths and stores in module globals: they are swapped for the test class and put back after it."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import z9_rmm_step_up  # noqa: E402

REAL_URLOPEN = urllib.request.urlopen


class LiveServerCase(unittest.TestCase):
    sm: Any
    d: Path
    token: str
    first: dict[str, str] | None = {"username": "admin", "password": "live-test-pin-1", "pin": "live-test-pin-1"}  # None leaves the server without one

    @classmethod
    def setUpClass(cls) -> None:
        if cls is LiveServerCase or cls.__name__.startswith("_"):
            raise unittest.SkipTest("base class")
        cls._tmp = tempfile.TemporaryDirectory(prefix="z9_live_", ignore_cleanup_errors=True)  # Windows may still hold a file
        cls.d = Path(cls._tmp.name)
        os.environ["DATA_DIR"] = cls._tmp.name
        import serve_map
        from z9_history import HistoryStore
        cls.sm = serve_map
        swap = {"DATA_DIR": cls.d, "SETTINGS_PATH": cls.d / "settings.json", "TOPOLOGY_PATH": cls.d / "topology.json",
                "_setup_token": None, "_accounts_ready": "",  # not those of the test class before
                "_history": HistoryStore(cls.d / "history.json")}
        cls._old = {k: getattr(serve_map, k) for k in swap}
        cls._old_backups = serve_map._backups.backups_dir
        for k, v in swap.items():
            setattr(serve_map, k, v)
        serve_map._backups.backups_dir = cls.d / "backups"
        cls._old_images = serve_map._images.images_dir
        serve_map._images.images_dir = cls.d / "images"
        # The MAC lookup at startup asks the internet, and saves the map while a test does.
        cls._enrich = mock.patch.object(serve_map, "_startup_mac_enrich", lambda: None)
        cls._enrich.start()
        import z9_lldp
        # A MikroTik on the network of whoever runs the tests would answer this one.
        cls._mndp = mock.patch.object(z9_lldp, "discover_mndp_neighbors", lambda **kw: [])
        cls._mndp.start()
        cls.server = serve_map.create_http_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.token = ""
        if cls.first is None:
            return
        setup_tok = (cls.d / "setup-token.txt").read_text(encoding="utf-8").strip()
        req = urllib.request.Request(cls.base + "/api/auth/setup", method="POST", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"setupToken": setup_tok, **cls.first}).encode("utf-8"))
        with REAL_URLOPEN(req, timeout=10) as r:
            cls.token = json.loads(r.read().decode("utf-8"))["token"]

    @classmethod
    def tearDownClass(cls) -> None:
        cls._enrich.stop()
        cls._mndp.stop()
        cls.server.shutdown()
        cls.server.server_close()
        for k, v in cls._old.items():
            setattr(cls.sm, k, v)
        cls.sm._backups.backups_dir = cls._old_backups
        cls.sm._images.images_dir = cls._old_images
        cls.sm.load_runtime_settings()
        cls._tmp.cleanup()

    def save_map(self, topo: dict) -> None:
        """Saves the map as the server does: under the scan lock, so no background job writes an older copy over it."""
        with self.sm._scan_lock:
            self.sm.save_topology(topo)

    def old_pin(self, pin: str = "live-test-pin-1") -> None:
        """As on a server from before accounts, until an administrator signs in with one."""
        sec = self.sm._read_settings_file().get("security") or {}
        put = lambda value: self.sm._update_settings_and_apply(lambda cur: cur.update(security=value))
        put({**sec, "pinHash": self.sm._auth.hash_pin(pin)})
        self.addCleanup(put, sec)

    def use_emergency_session(self) -> None:
        """The rest of this test is signed in with an emergency code. For a test that puts Business Mode on a database of its own, where
        the account of the first administrator is not. The server stays set up, as a real one that has had an administrator."""
        self.sm._accounts_ready = str(self.sm.DATA_DIR)
        self.token = self.sm._auth.issue_token()

    def raw(self, method: str, path: str, body: object = None, token: bool = True, headers: dict[str, str] | None = None):
        """(status, body bytes, headers). With X-Z9-Rmm-Group in the headers the session of an emergency code asks: it may act as any
        RMM role, an account only as those of its groups. A confirmation of the one is good for the other, in these tests only."""
        tok = self.sm._auth.issue_token() if "X-Z9-Rmm-Group" in (headers or {}) else self.token
        hdr = {"Content-Type": "application/json", **({"X-Z9-Token": tok} if token else {}), **(headers or {})}
        step = hdr.get("X-Z9-StepUp-Token") or (body.get("step_up_token") if isinstance(body, dict) else None)
        rec = z9_rmm_step_up._STEP_UP_TOKENS.get(step) if isinstance(step, str) else None
        if rec and rec["user"] in ("admin", "Emergency code") and hdr.get("X-Z9-Token") == tok:
            rec["user"] = "Emergency code" if self.sm._auth.is_valid_token(tok) else "admin"
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8") if body is not None else None
        try:
            with REAL_URLOPEN(urllib.request.Request(self.base + path, data=data, method=method, headers=hdr), timeout=30) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def call(self, method: str, path: str, body: object = None, token: bool = True, headers: dict[str, str] | None = None) -> tuple[int, dict]:
        """(status, JSON answer)"""
        st, raw, _ = self.raw(method, path, body, token, headers)
        return st, json.loads(raw.decode("utf-8") or "{}")
