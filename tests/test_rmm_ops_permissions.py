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
        cls._tmp = tempfile.TemporaryDirectory(prefix="z9_rmmops_")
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
            self.assertEqual(st, 200, (path, res))
            # every role has rmm_view (saving a role keeps it on), so a role that does not exist is what is refused
            st, res = self.call("GET", path + "?agent_id=syn-none", "ugrp_syn_missing")
            self.assertEqual((st, res.get("error_key")), (403, "rmmErrUnknownGroup"), path)


if __name__ == "__main__":
    unittest.main()
