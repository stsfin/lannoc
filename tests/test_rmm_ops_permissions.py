"""The endpoint ops routes that send a script to an endpoint, change its accounts or read its snapshots check the
caller's RMM role. They had no role check, so a view-only role could run them on the endpoints in its scope."""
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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

R = "/api/v56/rmm-agent/"
POSTS = {  # path -> (body, the weakest default role that may use it)
    "ops/logs": ({"agent_id": "syn-none"}, "ugrp_tech"),
    "ops/registry": ({"agent_id": "syn-none", "action": "list", "hive": "HKLM", "subkey": "SOFTWARE"}, "ugrp_tech"),
    "ops/isolate": ({"agent_id": "syn-none", "isolate": True}, "ugrp_tech"),
    "ops/canary-deploy": ({"agent_id": "syn-none"}, "ugrp_tech"),
    "ops/containers": ({"agent_id": "syn-none", "action": "list"}, "ugrp_tech"),
    "ops/account-action": ({"agent_id": "syn-none", "action": "unlock", "username": "syn-user"}, "ugrp_admins"),
    "ops/logs/explain": ({"entry": {"message": "Synthetic disk warning"}}, "ugrp_viewer"),
}
GETS = ("ops/logs", "ops/admin-drift", "ops/registry", "ops/security-ops")
ORDER = ["ugrp_viewer", "ugrp_support", "ugrp_tech", "ugrp_admins"]


class RmmOpsPermissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="z9_rmmops_", ignore_cleanup_errors=True)
        os.environ["DATA_DIR"] = cls._tmp.name
        import serve_map
        cls.sm = serve_map
        cls._old = (serve_map.DATA_DIR, serve_map.SETTINGS_PATH)
        serve_map.DATA_DIR = Path(cls._tmp.name)
        serve_map.SETTINGS_PATH = Path(cls._tmp.name) / "settings.json"
        cls.server = serve_map.create_http_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        setup_tok = (Path(cls._tmp.name) / "setup-token.txt").read_text(encoding="utf-8").strip()
        req = urllib.request.Request(cls.base + "/api/auth/setup", method="POST", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"setupToken": setup_tok, "newPin": "ops-test-pin-1"}).encode("utf-8"))
        with urllib.request.urlopen(req, timeout=10) as r:
            cls.token = json.loads(r.read().decode("utf-8"))["token"]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.sm.DATA_DIR, cls.sm.SETTINGS_PATH = cls._old
        cls.sm.load_runtime_settings()
        cls._tmp.cleanup()

    def call(self, method: str, path: str, group: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + R + path, data=data, method=method, headers={
            "Content-Type": "application/json", "X-LanMap-Token": self.token, "X-LanMap-Rmm-Group": group})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8") or "{}")

    def test_post_routes_need_their_role(self) -> None:
        for path, (body, weakest) in POSTS.items():
            for group in ORDER:
                st, res = self.call("POST", path, group, body)
                if ORDER.index(group) < ORDER.index(weakest):
                    self.assertEqual(st, 403, (path, group, res))
                    self.assertTrue(res.get("error_key", "").startswith("rmmErr"), (path, group, res))
                else:
                    # past the role check: the synthetic agent does not exist, the AI is not set up, or step-up is asked
                    self.assertFalse(st == 403 and str(res.get("error_key", "")).startswith("rmmErr"), (path, group, st, res))

    def test_get_routes_need_rmm_view(self) -> None:
        for path in GETS:
            st, res = self.call("GET", path + "?agent_id=syn-none", "ugrp_viewer")
            self.assertEqual(st, 404 if path == "ops/admin-drift" else 200, (path, res))
            # every role has rmm_view (saving a role keeps it on), so a role that does not exist is what is refused
            st, res = self.call("GET", path + "?agent_id=syn-none", "ugrp_syn_missing")
            self.assertEqual((st, res.get("error_key")), (403, "rmmErrUnknownGroup"), path)

    def test_events_and_target_dispatch_stay_inside_the_roles_customers(self) -> None:
        import lannoc_rmm_agent as rmm
        d = Path(self._tmp.name)
        ev = lambda msg: {"telemetry": {"event_logs": [{"log": "System", "level": "Error", "event_id": "7", "source": "Disk", "message": msg}]}}
        with rmm._STATE_LOCK:
            st = rmm._load_state(d)
            st.setdefault("agents", {}).update({
                "syn-a1": {"agent_id": "syn-a1", "hostname": "SYN-A1", "os": "windows", "customer_id": "syn-a", **ev("Synthetic A disk")},
                "syn-b1": {"agent_id": "syn-b1", "hostname": "SYN-B1", "os": "windows", "customer_id": "syn-b", **ev("Synthetic B disk")},
            })
            st["asset_groups"] = [{"id": "grp_syn_b", "name": "Synthetic B desks", "agent_ids": ["syn-b1"]}]
            rmm._save_state(d, st)
        rmm.save_user_group(d, {"id": "ugrp_syn_a", "name": "Synthetic A techs", "customer_ids": ["syn-a"],
                                "permissions": {"rmm_scripting": True}})
        hosts = lambda g: sorted(e["hostname"] for e in self.call("GET", "events", g)[1]["events"] if e["hostname"].startswith("SYN-"))
        self.assertEqual(hosts("ugrp_admins"), ["SYN-A1", "SYN-B1"])
        self.assertEqual(hosts("ugrp_syn_a"), ["SYN-A1"])
        self.assertEqual(self.call("GET", "events?agent_id=SYN-B1", "ugrp_syn_a")[1]["events"], [])
        self.assertEqual(self.call("GET", "events", "ugrp_syn_missing")[0], 403)
        # the live stream (SSE) is filtered the same way
        seq = rmm.emit_rmm_event("telemetry", {"agent_id": "syn-a1", "hostname": "SYN-A1"})
        rmm.emit_rmm_event("telemetry", {"agent_id": "syn-b1", "hostname": "SYN-B1"})
        for group, want in (("ugrp_syn_a", ["SYN-A1"]), ("ugrp_admins", ["SYN-A1", "SYN-B1"])):
            req = urllib.request.Request(f"{self.base}{R}events?stream=1&since={seq - 1}", headers={
                "X-LanMap-Token": self.token, "X-LanMap-Rmm-Group": group, "Accept": "text/event-stream"})
            text = ""
            with urllib.request.urlopen(req, timeout=20) as r:
                # the stream writes what it has and keeps the connection open: read until it goes quiet
                r.fp.raw._sock.settimeout(2)
                try:
                    while True:
                        line = r.readline().decode("utf-8")
                        if not line:
                            break
                        text += line
                except (TimeoutError, OSError):
                    pass
            self.assertEqual(sorted(h for h in ("SYN-A1", "SYN-B1") if h in text), want, group)
        refused = "Your role cannot manage this customer's endpoints."
        for target in ({"target_type": "agent", "target_id": "syn-b1"}, {"target_type": "group", "target_id": "grp_syn_b"}):
            st, res = self.call("POST", "dispatch-target", "ugrp_syn_a", {**target, "script": "hostname", "shell": "powershell"})
            self.assertEqual((st, res.get("error")), (403, refused), target)
        # its own customer's endpoint passes the scope check (and then asks for step-up, as before)
        st, res = self.call("POST", "dispatch-target", "ugrp_syn_a", {"target_type": "agent", "target_id": "syn-a1", "script": "hostname"})
        self.assertNotEqual(res.get("error"), refused)


if __name__ == "__main__":
    unittest.main()
