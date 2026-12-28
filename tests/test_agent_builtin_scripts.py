#!/usr/bin/env python3
"""Built-in scans ("report now"): the agents' copies, the request and the 4 h / 8 h schedule."""

from __future__ import annotations

import _paths  # noqa: F401
from _rust_src import all_rust_source
import ast
import pathlib
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import z9_rmm_agent as R  # noqa: E402


def _enroll(d: pathlib.Path, exec_on: bool, os_name: str = "linux") -> str:
    tok = R.create_enrollment_token(d, allow_remote_exec=exec_on)["enroll_token"]
    res = R.register_rmm_agent(d, {"enroll_token": tok, "hostname": "h1", "os": os_name, "allow_remote_exec": exec_on})
    assert res["ok"], res
    st = R._load_state(d)
    st["commands"] = {}  # drop the onboarding scan
    st["agents"][res["agent_id"]]["features"] = ["report-now"]
    R._save_state(d, st)
    return res["agent_id"]


class AgentCopiesTests(unittest.TestCase):
    """The agents must ship exactly what the server would run; regenerate with packaging/gen_agent_scripts.py."""

    def test_rust_scripts_are_current(self) -> None:
        for name, body in R.builtin_script_files().items():
            path = ROOT / "agent-rust" / "scripts" / name
            self.assertTrue(path.exists(), name)
            self.assertEqual(path.read_text(encoding="utf-8"), body, f"{name} is out of date: run packaging/gen_agent_scripts.py")

    def test_python_agent_block_is_current(self) -> None:
        text = (ROOT / "modules" / "rmm" / "lannoc-rmm-agent.py").read_text(encoding="utf-8")
        tree = ast.parse(text)
        found = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id in ("_BUILTIN_SCRIPTS", "_BUILTIN_TIMEOUTS"):
                found[node.targets[0].id] = ast.literal_eval(node.value)
        files = R.builtin_script_files()
        self.assertEqual(found["_BUILTIN_SCRIPTS"], {k: v for k, v in files.items() if not k.startswith("windows-")})
        for key, to in found["_BUILTIN_TIMEOUTS"].items():
            kind, what = key.split("-")
            self.assertEqual(to, R.builtin_report_script(kind, what)[2])

    def test_rust_agent_includes_every_script(self) -> None:
        rust_src = all_rust_source(ROOT)
        for name in R.builtin_script_files():
            self.assertRegex(rust_src, rf'include_str!\("(?:\.\./)+scripts/{name}"\)')

    def test_read_only_inventory_does_not_collect_recovery_key(self) -> None:
        self.assertNotIn("RecoveryPassword", R.builtin_report_script("windows", "inventory")[1])
        self.assertIn("RecoveryPassword", R.builtin_report_script("windows", "inventory", escrow_recovery_key=True)[1])

    def test_scans_carry_the_sdk_they_report_with(self) -> None:
        # Both report through the SDK callback helpers, so the preamble must be part of the script.
        self.assertIn("function Invoke-RmmCallback", R.builtin_report_script("windows", "updates")[1])
        self.assertIn("_lannoc_cb()", R.builtin_report_script("linux", "inventory")[1])


class ReportNowTests(unittest.TestCase):
    def test_request_reaches_read_only_agent_once(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            aid = _enroll(d, exec_on=False)
            self.assertTrue(R.request_agent_report(d, aid)["ok"])
            self.assertTrue(R.wait_for_agent_work(d, aid, timeout=1))
            first = R.ingest_agent_telemetry(d, aid, {"os": "linux", "features": ["report-now"]})
            self.assertEqual(first["report_now"], ["inventory", "updates"])
            self.assertEqual(first["commands"], [])
            again = R.ingest_agent_telemetry(d, aid, {"os": "linux", "features": ["report-now"]})
            self.assertEqual(again["report_now"], [])

    def test_old_agent_is_told_to_update(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            aid = _enroll(d, exec_on=False)
            st = R._load_state(d)
            st["agents"][aid]["features"] = []
            R._save_state(d, st)
            res = R.request_agent_report(d, aid)
            self.assertFalse(res["ok"])
            self.assertIn("Update the agent", res["error"])


class ScheduleTests(unittest.TestCase):
    def _due(self, d: pathlib.Path, aid: str, inv_age: float, upd_age: float) -> None:
        st = R._load_state(d)
        now = time.time()
        st["agents"][aid]["last_auto_inventory_ts"] = now - inv_age
        st["agents"][aid]["last_auto_update_scan_ts"] = now - upd_age
        R._save_state(d, st)

    def test_intervals(self) -> None:
        self.assertEqual(R.AUTO_UPDATE_SCAN_SEC, 4 * 3600)
        self.assertEqual(R.AUTO_INVENTORY_SCAN_SEC, 8 * 3600)

    def test_read_only_agent_asked_for_due_scans_only(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            aid = _enroll(d, exec_on=False)
            self._due(d, aid, inv_age=3600, upd_age=5 * 3600)
            res = R.ingest_agent_telemetry(d, aid, {"os": "linux", "features": ["report-now"]})
            self.assertEqual(res["report_now"], ["updates"])
            self.assertEqual(R.ingest_agent_telemetry(d, aid, {"os": "linux", "features": ["report-now"]})["report_now"], [])

    def test_read_only_agent_without_builtin_scans_gets_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            aid = _enroll(d, exec_on=False)
            self._due(d, aid, inv_age=9 * 3600, upd_age=9 * 3600)
            res = R.ingest_agent_telemetry(d, aid, {"os": "linux", "features": []})
            self.assertEqual(res["report_now"], [])
            self.assertEqual(res["commands"], [])

    def test_exec_agent_gets_signed_scans_with_sdk(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            aid = _enroll(d, exec_on=True, os_name="windows")
            self._due(d, aid, inv_age=9 * 3600, upd_age=5 * 3600)
            res = R.ingest_agent_telemetry(d, aid, {"os": "windows", "features": ["report-now"], "local_remote_exec": True})
            self.assertEqual(len(res["commands"]), 2)
            names = sorted(c["script_name"] for c in R._load_state(d)["commands"].values() if c["agent_id"] == aid)
            self.assertEqual(names, ["Collect Software, S.M.A.R.T. & BitLocker", "Scan Available Updates"])
            for c in res["commands"]:
                self.assertIn("function Invoke-RmmCallback", c["payload"]["script"])
            self.assertEqual(res["report_now"], [])
            # Not queued twice while they are out.
            again = R.ingest_agent_telemetry(d, aid, {"os": "windows", "features": ["report-now"], "local_remote_exec": True})
            self.assertEqual(again["commands"], [])


if __name__ == "__main__":
    unittest.main()
