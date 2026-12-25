#!/usr/bin/env python3
"""Regression tests for LAPS and script secrets (fixed in 5.22.0): a LAPS password never stays readable in the
command history, over-long scripts are refused instead of cut off, the LAPS escrow only takes a new
password once the endpoint ran the change, and policy-approved updates are installed by the scheduler
only after an admin switched that on."""

from __future__ import annotations

import _paths  # noqa: F401
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import lannoc_common  # noqa: E402
import lannoc_patch_approval  # noqa: E402
import lannoc_cve_laps as P30  # noqa: E402
import lannoc_rmm_agent as R  # noqa: E402


def _enroll(d: pathlib.Path, hostname: str = "WIN-SRV-01", os_name: str = "windows") -> str:
    tok = R.create_enrollment_token(d, allow_remote_exec=True)["enroll_token"]
    res = R.register_rmm_agent(d, {"enroll_token": tok, "hostname": hostname, "os": os_name,
                                   "os_version": "Windows Server 2022", "allow_remote_exec": True})
    assert res["ok"], res
    st = R._load_state(d)
    st["commands"] = {}  # drop the onboarding scan
    R._save_state(d, st)
    return res["agent_id"]


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="lannoc_5211_")
        self.d = pathlib.Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()


class CommandSecretTests(_Base):
    def test_named_secret_is_hidden_and_wiped_after_the_run(self) -> None:
        aid = _enroll(self.d)
        res = R.dispatch_signed_command(self.d, aid, "Set-Thing -Password 'S3cr3t-Value!'", shell="powershell",
                                        script_name="secret test", secret_values=["S3cr3t-Value!"])
        self.assertTrue(res["ok"], res)
        cid = res["command"]["cmd_id"]
        self.assertNotIn("S3cr3t-Value!", res["command"]["script"])  # the API answer
        cmd = R._load_state(self.d)["commands"][cid]
        self.assertIn("S3cr3t-Value!", cmd["script"])  # the agent still needs it
        self.assertIn("********", cmd["script_shown"])
        listed = [c for a in R.list_rmm_agents(self.d)["agents"] for c in (a.get("recent_commands") or [])]
        self.assertFalse(any("S3cr3t-Value!" in str(c) for c in listed))

        R.submit_command_result(self.d, aid, {"cmd_id": cid, "exit_code": 0, "stdout": "ok"})
        raw = (self.d / "rmm_agents_state.json")
        state_text = raw.read_text(encoding="utf-8") if raw.exists() else str(R._load_state(self.d))
        self.assertNotIn("S3cr3t-Value!", state_text)

    def test_over_long_script_is_refused_not_cut_off(self) -> None:
        aid = _enroll(self.d)
        res = R.dispatch_signed_command(self.d, aid, "Write-Output '" + "A" * 30000 + "'", shell="powershell")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_key"], "v86ErrScriptTooLong")
        self.assertEqual(R._load_state(self.d).get("commands") or {}, {})


class LapsConfirmationTests(_Base):
    def test_real_rotation_waits_for_the_agent_result(self) -> None:
        aid = _enroll(self.d)
        res = P30.rotate_laps_password(self.d, aid, actor="admin")
        self.assertTrue(res["ok"], res)
        cid = res["command"]["cmd_id"]
        self.assertIn("ConvertTo-SecureString '********'", res["command"]["script"])
        ep = P30.get_laps_state(self.d)["endpoints"][0]
        self.assertTrue(ep["pending"])
        self.assertEqual(ep["rotation_count"], 0)

        R.submit_command_result(self.d, aid, {"cmd_id": cid, "exit_code": 0, "stdout": "LAPS_ROTATED_OK"})
        ep = P30.get_laps_state(self.d)["endpoints"][0]
        self.assertFalse(ep["pending"])
        self.assertEqual(ep["rotation_count"], 1)
        rev = P30.reveal_laps_password(self.d, aid, actor="admin", reason="test")
        self.assertFalse(rev["unconfirmed"])
        # The password never stays in the command store once the agent ran it
        self.assertNotIn(rev["password"], str(R._load_state(self.d)))


class PatchAutoInstallTests(_Base):
    def test_scheduler_installs_only_after_opt_in(self) -> None:
        calls = []

        def fake_install(dd, aid, update_ids=None, actor="admin"):
            calls.append(list(update_ids or []))
            return {"ok": True, "command": {"cmd_id": "x"}}

        agents = [{"agent_id": "ag-1", "os": "windows", "online": True,
                   "telemetry": {"available_updates": [{"id": "KB1", "kb": "KB1", "severity": "security"}]}}]
        # Default security policy waits one day from when Z9 first saw the update
        lannoc_patch_approval.run_auto_patch_approval(self.d, agents=agents, install_fn=fake_install)
        self.assertEqual(calls, [])
        log = self.d / "patch_auto_dispatch_v30.json"
        data = lannoc_common.read_json(log, {})
        data["seen:ag-1:KB1"] -= 2 * 86400
        lannoc_common.write_json(log, data)

        off = lannoc_patch_approval.run_auto_patch_approval(self.d, agents=agents, install_fn=fake_install, scheduled=True)
        self.assertEqual((off["dispatched_endpoints"], calls), (0, []))
        lannoc_patch_approval.set_patch_auto_install(self.d, True)
        on = lannoc_patch_approval.run_auto_patch_approval(self.d, agents=agents, install_fn=fake_install, scheduled=True)
        self.assertEqual((on["dispatched_endpoints"], calls), (1, [["KB1"]]))


if __name__ == "__main__":
    unittest.main()
