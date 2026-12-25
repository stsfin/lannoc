"""Tests for configurable max runtime on flow blocks (SSH, PowerShell, Ansible, and HA smart plugs)."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "automation", "integrations", "map", "rmm", "security", "iot"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lannoc_flow_blocks  # noqa: E402
import lannoc_flow_engine  # noqa: E402
import lannoc_flows  # noqa: E402
import lannoc_remote_console  # noqa: E402
from lannoc_common import KeyedError  # noqa: E402


class TestFlowBlockMaxRuntime(unittest.TestCase):
    def test_parse_max_runtime_sec_handles_seconds_minutes_and_bounds(self):
        self.assertEqual(lannoc_remote_console.parse_max_runtime_sec({}), 180)
        self.assertEqual(lannoc_remote_console.parse_max_runtime_sec({"maxRuntimeSec": 600}), 600)
        self.assertEqual(lannoc_remote_console.parse_max_runtime_sec({"maxRuntime": "5m"}), 300)
        self.assertEqual(lannoc_remote_console.parse_max_runtime_sec({"maxRuntime": "45s"}), 45)
        self.assertEqual(lannoc_remote_console.parse_max_runtime_sec({"maxRuntimeSec": 1}), 3)
        self.assertEqual(lannoc_remote_console.parse_max_runtime_sec({"maxRuntimeSec": 99999}), 3600)

    def test_script_block_passes_max_runtime_and_fails_honestly_on_timeout(self):
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            seen: dict = {}

            def _fake_run(*args, **kwargs):
                seen.update(kwargs)
                raise KeyedError("errScriptTimeout", f"No result within {kwargs['timeout']} seconds.", {"sec": kwargs["timeout"]})

            flow = {
                "id": "fl_rt",
                "name": "Runtime test",
                "nodes": [
                    {"id": "n1", "type": "trigger_manual", "label": "Manual", "cfg": {}},
                    {"id": "n2", "type": "act_powershell", "label": "Long PS", "cfg": {"host": "192.168.50.10", "user": "Admin", "script": "Start-Sleep 999", "maxRuntimeSec": 420}},
                ],
                "edges": [{"from": "n1", "to": "n2"}],
            }
            saved: dict = {}
            lannoc_flows.save_flow(saved, flow)
            with mock.patch.object(lannoc_flow_blocks, "run_remote_script", side_effect=_fake_run):
                res = lannoc_flow_engine.execute_flow(saved, {}, dd, "fl_rt", dry_run=False)

            self.assertEqual(seen.get("timeout"), 420)
            step = next(s for s in res["trace"] if s["nodeId"] == "n2")
            self.assertEqual(step["branch"], "fail")
            self.assertIn("Timed out after 420s", step["detail"])

    def test_ansible_and_ha_plug_respect_max_runtime(self):
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            ans_seen: dict = {}
            plug_seen: dict = {}

            def _fake_ansible(_dd, _topo, pb, limit_target="", timeout=180):
                ans_seen["timeout"] = timeout
                return {"ok": True, "job": {"id": "j1"}}

            def _fake_plug(_saved, body, max_off=30):
                plug_seen["max_off"] = max_off
                plug_seen["delaySec"] = body["delaySec"]
                return {"ok": True}

            flow = {
                "id": "fl_rt2",
                "name": "Ansible & HA plug runtime",
                "nodes": [
                    {"id": "n1", "type": "trigger_manual", "label": "Manual", "cfg": {}},
                    {"id": "n2", "type": "act_ansible", "label": "Playbook", "cfg": {"playbook": "site.yml", "maxRuntimeSec": 900}},
                    {"id": "n3", "type": "act_plug", "label": "HA Plug", "cfg": {"kind": "ha", "target": "switch.nas", "offSec": 90, "maxRuntimeSec": 120}},
                ],
                "edges": [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n3"}],
            }
            saved: dict = {}
            lannoc_flows.save_flow(saved, flow)
            with mock.patch("lannoc_ansible.run_playbook_async", side_effect=_fake_ansible), \
                 mock.patch("lannoc_ansible.wait_for_job", return_value={"status": "success", "exitCode": 0, "output": "done"}), \
                 mock.patch("lannoc_smart_plugs.power_cycle_plug", side_effect=_fake_plug):
                res = lannoc_flow_engine.execute_flow(saved, {}, dd, "fl_rt2", dry_run=False)

            self.assertEqual(ans_seen.get("timeout"), 900)
            self.assertEqual(plug_seen.get("max_off"), 120)
            self.assertEqual(plug_seen.get("delaySec"), 90)
            self.assertEqual(next(s for s in res["trace"] if s["nodeId"] == "n3")["branch"], "ok")

    def _playbook(self, script: str, **cfg):
        """The Ansible block with a small program in place of ansible-playbook: (step, what the next block gets)."""
        import lannoc_ansible as ans

        def start(_dd, _topo, pb, limit_target="", timeout=0):
            job = ans._create_job("playbook", "all", pb)
            threading.Thread(target=ans._run_subprocess_into_job, args=(job["id"], [sys.executable, "-c", script], None, "", timeout), daemon=True).start()
            return {"ok": True, "job": job}

        flow = {"id": "fl_pb", "name": "Playbook", "nodes": [
            {"id": "n1", "type": "trigger_manual", "cfg": {}}, {"id": "n2", "type": "act_ansible", "cfg": {"playbook": "site.yml", **cfg}}],
            "edges": [{"from": "n1", "to": "n2"}]}
        saved: dict = {}
        lannoc_flows.save_flow(saved, flow)
        with tempfile.TemporaryDirectory() as td, mock.patch.object(ans, "run_playbook_async", side_effect=start):
            res = lannoc_flow_engine.execute_flow(saved, {}, pathlib.Path(td), "fl_pb", dry_run=False)
        return next(s for s in res["trace"] if s["nodeId"] == "n2")

    def test_the_ansible_block_tells_how_the_playbook_ended(self):
        self.assertEqual(self._playbook("print('all fine')")["branch"], "ok")
        bad = self._playbook("import sys; print('host unreachable'); sys.exit(4)")
        self.assertEqual((bad["branch"], bad["detail"]), ("fail", "Playbook site.yml: exit 4: host unreachable"))
        late = self._playbook("import time; time.sleep(60)", maxRuntimeSec=3)
        self.assertEqual(late["branch"], "fail")
        self.assertIn("timed out after 3s", late["detail"])

    def test_a_playbook_from_the_page_keeps_its_five_minutes(self):
        import inspect
        import lannoc_ansible as ans
        self.assertEqual(inspect.signature(ans.run_playbook_async).parameters["timeout"].default, 300)


if __name__ == "__main__":
    unittest.main()
