"""Tests for smart plug <-> device War Room lock propagation and scheduled patch lock checks."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import lannoc_rmm_agent as rmm  # noqa: E402
import lannoc_rmm_patch_policy as pp  # noqa: E402
import lannoc_warroom as wr  # noqa: E402


class SmartPlugAndPatchLockTests(unittest.TestCase):
    def test_device_lock_covers_linked_smart_plug_everywhere(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            topo = {"nodes": [{"id": "rt-1", "label": "Core Router", "ip": "192.0.2.1", "smartPlugTarget": "192.0.2.88"}]}
            wr.acquire_device_lock(d, {"nodeId": "rt-1", "nodeLabel": "Core Router", "ttlSec": 300}, actor="Alice")
            # 1) Explicit plug-link store
            wr.set_smart_plug_link(d, "switch.core_router_plug", "rt-1")
            lk1 = wr.find_device_lock(d, topo, ["switch.core_router_plug"], owner="Bob")
            self.assertIsNotNone(lk1)
            self.assertEqual(lk1["nodeId"], "rt-1")
            # 2) Topology node smartPlugTarget
            lk2 = wr.automation_lock(d, topo, "flow:reboot", ["192.0.2.88"])
            self.assertIsNotNone(lk2)
            # 3) Unlinking removes the explicit link
            wr.set_smart_plug_link(d, "switch.core_router_plug", "")
            self.assertIsNone(wr.find_device_lock(d, topo, ["switch.core_router_plug"], owner="Bob"))

    def test_scheduled_patch_suppresses_reboot_and_shutdown_when_endpoint_locked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "topology.json").write_text(json.dumps({"nodes": [{"id": "srv-1", "label": "SRV-LOCKED", "ip": "192.0.2.30"}]}), encoding="utf-8")
            with rmm._STATE_LOCK:
                st = rmm._load_state(d)
                st["agents"] = {
                    "ag-1": {"agent_id": "ag-1", "hostname": "SRV-LOCKED", "ip": "192.0.2.30", "os": "Ubuntu 24.04", "remote_exec_enabled": True},
                }
                rmm._save_state(d, st)
            wr.acquire_device_lock(d, {"nodeId": "srv-1", "nodeLabel": "SRV-LOCKED", "ttlSec": 300}, actor="Alice")

            sent_scripts: list[str] = []

            def fake_dispatch(data_dir, aid, scr, **kw):
                sent_scripts.append(scr)
                return {"ok": True, "command_id": "cmd-1"}

            with mock.patch.object(pp, "dispatch_signed_command", side_effect=fake_dispatch):
                pp.dispatch_patch_policy_to_target(
                    d, "agent", "ag-1",
                    {"linux_auto_reboot": True, "shutdown_after_patch": "shutdown"},
                    script_name="Nightly Patch",
                )
            self.assertEqual(len(sent_scripts), 1)
            self.assertNotIn("shutdown -r", sent_scripts[0])
            self.assertNotIn("shutdown -h", sent_scripts[0])


from live_server import LiveServerCase


class SmartPlugLinksHttpTests(LiveServerCase):
    def test_plug_links_http_link_read_unlink_roundtrip(self) -> None:
        st, res = self.call("POST", "/api/v53/warroom/plug-links", {"target": "192.0.2.88", "nodeId": "rt-1"})
        self.assertEqual(st, 200, res)
        self.assertEqual(res["plugLinks"].get("192.0.2.88"), "rt-1")

        st_get, res_get = self.call("GET", "/api/v53/warroom/plug-links")
        self.assertEqual(st_get, 200, res_get)
        self.assertEqual(res_get["plugLinks"].get("192.0.2.88"), "rt-1")

        st_un, res_un = self.call("POST", "/api/v53/warroom/plug-links", {"target": "192.0.2.88", "nodeId": ""})
        self.assertEqual(st_un, 200, res_un)
        self.assertNotIn("192.0.2.88", res_un["plugLinks"])


if __name__ == "__main__":
    unittest.main()
