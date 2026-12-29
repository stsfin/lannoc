"""Synthetic tests for Tech Companion shared secret and Remote Desktop single-session helper tokens."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import re
import time
import unittest

from live_server import LiveServerCase

R = "/api/v56/rmm-agent/"


class CompanionAndRdTokenTests(LiveServerCase):
    def setUp(self) -> None:
        super().setUp()
        import z9_rmm_agent as rmm
        self.rmm = rmm
        (self.d / "tech_companion_secret.json").unlink(missing_ok=True)
        now = time.time()
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["commands"] = {}
            st["agents"] = {
                "ag-win": {
                    "agent_id": "ag-win", "hostname": "WIN-SYN", "os": "windows",
                    "device_role": "server", "agent_version": "5.39.1", "last_seen_ts": now - 5,
                    "token_sha256": "deadbeef" * 8,
                    "capabilities": {"remote_exec": True, "allow_unattended_rd": True},
                    "rd_require_consent": False, "features": ["rd-pin-arg"],
                },
                "ag-mac": {
                    "agent_id": "ag-mac", "hostname": "MAC-SYN", "os": "macos",
                    "device_role": "workstation", "agent_version": "5.39.1", "last_seen_ts": now - 5,
                    "token_sha256": "cafebabe" * 8,
                    "capabilities": {"remote_exec": True},
                    "features": ["mac-rd"],
                },
            }
            rmm._save_state(self.d, st)
        self.step = rmm.issue_step_up_token(self.d)["step_up_token"]

    def test_companion_secret_and_single_use_install_token(self) -> None:
        st, raw, _ = self.raw("GET", R + "companion-secret")
        self.assertEqual(st, 200, raw)
        res = json.loads(raw)
        self.assertTrue(res["ok"])
        sec = res["secret"]
        tok = res["install_token"]
        self.assertTrue(sec.startswith("z9c_") and len(sec) >= 36)

        # Stable secret across calls, fresh single-use install token
        res2 = json.loads(self.raw("GET", R + "companion-secret")[1])
        self.assertEqual(res2["secret"], sec)
        self.assertNotEqual(res2["install_token"], tok)

        # Installer embeds secret-file setup when given a valid single-use token
        st_ps, ps_body, _ = self.raw("GET", R + f"companion-install.ps1?t={tok}")
        self.assertEqual(st_ps, 200)
        self.assertIn(sec.encode(), ps_body)
        self.assertIn(b"--secret-file", ps_body)

        # Reusing the same token does NOT leak the secret again
        st_ps2, ps_body2, _ = self.raw("GET", R + f"companion-install.ps1?t={tok}")
        self.assertEqual(st_ps2, 200)
        self.assertNotIn(sec.encode(), ps_body2)
        # and installs nothing: without the secret every program on that computer could use the companion
        self.assertTrue(ps_body2.startswith(b"throw "), ps_body2[:80])
        used_sh = self.raw("GET", R + f"companion-install.sh?t={tok}")[1]
        self.assertIn(b"exit 1", used_sh)
        self.assertNotIn(b"nohup", used_sh)

        # macOS/Linux installer embeds 0600 secret file with a valid token
        st_sh, sh_body, _ = self.raw("GET", R + f"companion-install.sh?t={res2['install_token']}")
        self.assertEqual(st_sh, 200)
        self.assertIn(sec.encode(), sh_body)
        self.assertIn(b"chmod 0600", sh_body)
        self.assertIn(b'--secret-file "$SECFILE" >/dev/null', sh_body)
        self.assertIn(b'--secret-file \\"$SECFILE\\""', sh_body)
        self.assertIn(b"--secret-file", sh_body)

    def test_rd_helper_uses_single_session_token_scoped_to_one_session(self) -> None:
        # Start a Windows RD session and a macOS RD session
        st_w, raw_w, _ = self.raw("POST", R + "rd/start", {"agent_id": "ag-win", "reason": "Synthetic test"},
                                  headers={"X-Z9-StepUp-Token": self.step})
        self.assertEqual(st_w, 200, raw_w)
        win_sess = json.loads(raw_w)["session"]
        self.assertNotIn("helper_token_sha256", win_sess)

        st_m, raw_m, _ = self.raw("POST", R + "rd/start", {"agent_id": "ag-mac", "reason": "Synthetic mac"},
                                  headers={"X-Z9-StepUp-Token": self.step})
        self.assertEqual(st_m, 200, raw_m)
        mac_sess = json.loads(raw_m)["session"]

        # Extract the single-session tokens from the queued launch scripts; long-lived agent_token is NOT used
        cmds = list((self.rmm._load_state(self.d).get("commands") or {}).values())
        win_cmd = next(c["script"] for c in cmds if c["agent_id"] == "ag-win")
        mac_cmd = next(c["script"] for c in cmds if c["agent_id"] == "ag-mac")
        self.assertNotIn("agent_token", win_cmd)
        self.assertNotIn("agent_token", mac_cmd)
        m_win = re.search(r"rdtok_[0-9a-f]{48}", win_cmd)
        m_mac = re.search(r"rdtok_[0-9a-f]{48}", mac_cmd)
        self.assertIsNotNone(m_win, win_cmd)
        self.assertIsNotNone(m_mac, mac_cmd)
        win_tok, mac_tok = m_win.group(0), m_mac.group(0)

        # Single-session token works on its own session's /rd/agent-sync and /rd/agent-chat
        st_sync, raw_sync, _ = self.raw("POST", R + "rd/agent-sync", {"session_id": win_sess["session_id"], "status": "active", "no_inputs": True},
                                        headers={"Authorization": f"Bearer {win_tok}"})
        self.assertEqual(st_sync, 200, raw_sync)
        self.assertTrue(json.loads(raw_sync)["ok"])

        st_chat, raw_chat, _ = self.raw("GET", R + f"rd/agent-chat?session_id={win_sess['session_id']}",
                                        headers={"Authorization": f"Bearer {win_tok}"})
        self.assertEqual(st_chat, 200, raw_chat)

        # Cross-session use is rejected (win_tok cannot touch mac_sess)
        st_cross, _, _ = self.raw("POST", R + "rd/agent-sync", {"session_id": mac_sess["session_id"], "status": "active"},
                                  headers={"Authorization": f"Bearer {win_tok}"})
        self.assertEqual(st_cross, 401)

        # Single-session RD token cannot authenticate as the agent on non-RD routes (e.g. /pty/agent-sync)
        st_pty, _, _ = self.raw("POST", R + "pty/agent-sync", {"session_id": "pty_fake"},
                                headers={"Authorization": f"Bearer {win_tok}"})
        self.assertEqual(st_pty, 401)

        # Stopping the session immediately invalidates the single-session token
        self.raw("POST", R + "rd/stop", {"session_id": win_sess["session_id"], "viewer": win_sess["viewer"]})
        st_after, _, _ = self.raw("POST", R + "rd/agent-sync", {"session_id": win_sess["session_id"], "status": "active"},
                                  headers={"Authorization": f"Bearer {win_tok}"})
        self.assertEqual(st_after, 401)


if __name__ == "__main__":
    unittest.main()
