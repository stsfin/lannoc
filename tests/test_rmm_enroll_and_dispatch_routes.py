"""Batch 23: the RMM enrollment, installer, agent check-in, step-up and dispatch routes on a real server, with a synthetic
endpoint that enrolls with a real token and plays the agent's side: telemetry and event logs in, a script out (step-up
first), its output in by chunk and result, log / container / Registry snapshots in, and a support request."""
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
PIN = "flow-test-pin-1"


class RmmEnrollAndDispatchRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="z9_rmmflow_", ignore_cleanup_errors=True)
        os.environ["DATA_DIR"] = cls._tmp.name
        import serve_map
        cls.sm = serve_map
        cls._old = (serve_map.DATA_DIR, serve_map.SETTINGS_PATH)
        serve_map.DATA_DIR = Path(cls._tmp.name)
        serve_map.SETTINGS_PATH = Path(cls._tmp.name) / "settings.json"
        cls.server = serve_map.create_http_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        setup_tok = (Path(cls._tmp.name) / "setup-token.txt").read_text(encoding="utf-8").strip()
        st, res, _ = cls.raw("POST", "/api/auth/setup", {"setupToken": setup_tok, "username": "admin", "password": PIN, "pin": PIN})
        cls.token = res["token"]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.sm.DATA_DIR, cls.sm.SETTINGS_PATH = cls._old
        cls.sm.load_runtime_settings()
        cls._tmp.cleanup()

    @classmethod
    def raw(cls, method: str, path: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, dict | bytes, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(cls.base + path, data=data, method=method, headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                st, raw, hdrs = r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            st, raw, hdrs = e.code, e.read(), dict(e.headers)
        if "json" in str(hdrs.get("Content-Type") or ""):
            return st, json.loads(raw.decode("utf-8") or "{}"), hdrs
        return st, raw, hdrs

    def op(self, method: str, path: str, body: dict | None = None, group: str = "ugrp_admins", step_up: str = "") -> tuple[int, dict]:
        # An account may only use the roles of its groups; an emergency code any.
        hdr = {"X-Z9-Token": self.token if group == "ugrp_admins" else self.sm._auth.issue_token(), "X-Z9-Rmm-Group": group}
        if step_up:
            hdr["X-Z9-StepUp-Token"] = step_up
        st, res, _ = self.raw(method, R + path, body, hdr)
        return st, res

    def agent(self, path: str, body: dict | None, token: str) -> tuple[int, dict]:
        st, res, _ = self.raw("POST", R + path, body, {"Authorization": "Bearer " + token})
        return st, res

    def enroll(self, hostname: str, os_name: str = "windows") -> tuple[str, str]:
        st, res = self.op("POST", "enroll-token", {"label": "syn-flow", "allow_remote_exec": True})
        self.assertEqual(st, 200, res)
        self.assertIn("tls_pin", res)
        st, res, _ = self.raw("POST", R + "register", {"enroll_token": res["enroll_token"], "hostname": hostname, "os": os_name,
                                                      "agent_version": "5.24.0"})
        self.assertEqual(st, 200, res)
        aid, atok = res["agent_id"], res["agent_token"]
        self.assertEqual(self.op("POST", "capabilities", {"agent_id": aid, "remote_exec": True}, step_up=self.step_up_token())[0], 200)
        return aid, atok

    def step_up_token(self) -> str:
        st, res = self.op("POST", "step-up", {"pin": PIN})
        self.assertEqual(st, 200, res)
        return res["step_up_token"]

    def test_route_tables(self) -> None:
        import z9_rmm_checkin_routes
        import z9_rmm_dispatch_routes
        import z9_rmm_enroll_routes
        import z9_rmm_step_up_routes
        mods = (z9_rmm_enroll_routes, z9_rmm_checkin_routes, z9_rmm_step_up_routes, z9_rmm_dispatch_routes)
        self.assertEqual([len(m.ROUTES) for m in mods], [10, 10, 9, 6])
        self.assertEqual(len({(r[0], r[1]) for m in mods for r in m.ROUTES}), 35)

    def test_installers_and_companion(self) -> None:
        st, body, hdr = self.raw("GET", R + "install.sh?token=syn-enroll-tok&exec=1")
        self.assertEqual(st, 200)
        self.assertIn(b"syn-enroll-tok", body)
        self.assertIn(f"127.0.0.1:{self.port}".encode(), body)
        st, body, hdr = self.raw("GET", R + "install.ps1?token=syn-enroll-tok&download=1")
        self.assertEqual((st, hdr.get("Content-Disposition")), (200, 'attachment; filename="Install-LanNocAgent.ps1"'))
        self.assertEqual(int(hdr["Content-Length"]), len(body))
        for path in ("install-mac.sh", "install-py.sh"):
            self.assertIn(b"syn-enroll-tok", self.raw("GET", R + path + "?token=syn-enroll-tok")[1], path)
        st, body, hdr = self.raw("GET", R + "python-agent.py")
        self.assertEqual((st, hdr.get("Content-Type")), (200, "text/x-python; charset=utf-8"))
        origin = f"--allow-origin http://127.0.0.1:{self.port}".encode()
        self.assertIn(origin, self.raw("GET", R + "companion-install.sh")[1])
        self.assertIn(origin, self.raw("GET", R + "companion-install.ps1")[1])
        # a Host header that could break out of the command line is left out
        self.assertNotIn(b"--allow-origin", self.raw("GET", R + "companion-install.sh", headers={"X-Forwarded-Host": "x;rm -rf ~"})[1])

    def test_an_install_link_without_exec_does_what_its_token_allows(self) -> None:
        import z9_rmm_agent as rmm
        d = Path(self._tmp.name)
        old = rmm.create_enrollment_token(d, allow_remote_exec=True)["enroll_token"]
        with rmm._STATE_LOCK:
            st = rmm._load_state(d)
            for tok in st["enroll_tokens"]:
                tok["expires_at"] = 1
            rmm._save_state(d, st)
        on = rmm.create_enrollment_token(d, allow_remote_exec=True)["enroll_token"]
        off = rmm.create_enrollment_token(d)["enroll_token"]
        for name, flag in (("install.sh", b"--allow-remote-exec"), ("install-py.sh", b"--allow-remote-exec"),
                           ("install-mac.sh", b"--allow-remote-exec"), ("install.ps1", b"--allow-remote-exec")):
            for query, want in ((on, True), (on + "&exec=1", True), (on + "&exec=0", False), (off, False), (off + "&exec=1", True),
                                (old, False), ("syn-unknown", False), ("", False)):
                body = self.raw("GET", R + name + "?token=" + query)[1]
                self.assertEqual(flag in body, want, (name, query.split("&")[1:], want))

    def test_installers_refuse_commands_in_the_address(self) -> None:
        for name in ("install.sh", "install-py.sh", "install-mac.sh", "install.ps1"):
            for query in ("server=http://x%22;synthetic-command%23", "server=http://x$(synthetic-command)", "server=http://x%0Asynthetic-command",
                          "token=a%27;synthetic-command", "pin=a%22;synthetic-command"):
                st, body, _ = self.raw("GET", R + name + "?" + query)
                self.assertEqual(st, 400, (name, query))
                self.assertNotIn("synthetic-command", str(body))
            st, body, _ = self.raw("GET", R + name + "?token=t", headers={"Host": "x$(synthetic-command)"})
            self.assertEqual(st, 400, name)
            for good in ("https://z9.example:8443", "http://[2001:db8::1]:8765", "https://z9.example/lannoc/"):
                st, body, _ = self.raw("GET", f"{R}{name}?token=syn-t_1&pin=c3ludGhldGlj%2Bpin%2F%3D&server={good}")
                self.assertEqual((st, good.rstrip("/").encode() in body), (200, True), (name, good))

    def test_the_hash_of_the_uninstall_pin_stays_on_the_server(self) -> None:
        import hashlib
        digest = hashlib.sha256(b"4711").hexdigest()
        st, res = self.op("POST", "update-policy", {"win_uninstall_pin": "4711"})
        self.assertEqual((st, res["policy"]["win_uninstall_pin_set"]), (200, True))
        self.assertNotIn(digest, str(res))
        for path in ("update-policy", "list"):
            st, res = self.op("GET", path)
            self.assertEqual(st, 200)
            self.assertNotIn(digest, str(res), path)
        self.assertTrue(res["auto_update"]["win_uninstall_pin_set"])
        # the installer never has the hash: the agent gets it when it reports
        tok = self.op("POST", "enroll-token", {"label": "syn-pin"})[1]["enroll_token"]
        self.assertNotIn(digest.encode(), self.raw("GET", R + "install.ps1?token=" + tok)[1])
        self.assertFalse(self.op("POST", "update-policy", {"clear_win_uninstall_pin": True})[1]["policy"]["win_uninstall_pin_set"])

    def test_the_agent_and_the_installer_look_for_the_uninstall_pin_alike(self) -> None:
        import z9_rmm_installers
        lines = z9_rmm_installers._UNINSTALL_PIN_LOOKUP
        self.assertIn(lines, z9_rmm_installers.generate_windows_installer_ps1("https://z9.example", "syn"))
        rust = (Path(__file__).resolve().parent.parent / "agent-rust/src/windows/tray.rs").read_text(encoding="utf-8")
        self.assertIn(f'const PIN_LOOKUP: &str = r#"{lines}"#;', rust)

    def test_agent_check_in_and_script_both_ways(self) -> None:
        aid, atok = self.enroll("SYN-FLOW-01")
        self.assertEqual(self.agent("telemetry", {"cpu_pct": 1}, "not-a-token"), (401, {"ok": False, "error": "Invalid or revoked agent token"}))
        self.assertEqual(self.agent("wake", {}, "not-a-token")[0], 401)
        # in: telemetry with an event log entry, found by the event search and the endpoint's upcoming runs answer
        ev = {"log": "System", "level": "Error", "event_id": "7", "source": "Disk", "message": "Synthetic flow disk error"}
        st, res = self.agent("telemetry", {"hostname": "SYN-FLOW-01", "os": "windows", "cpu_pct": 12.5, "event_logs": [ev]}, atok)
        self.assertEqual((st, res.get("agent_id")), (200, aid), str(res)[:200])
        st, res = self.op("GET", f"events?agent_id={aid}")
        self.assertEqual([e["message"] for e in res["events"]], ["Synthetic flow disk error"])
        st, res = self.op("GET", f"upcoming?agent_id={aid}")
        self.assertEqual(st, 200, res)
        # out: a script needs a role, then step-up; the wrong PIN gets no token
        self.assertEqual(self.op("POST", "dispatch", {"agent_id": aid, "script": "hostname"}, group="ugrp_viewer")[1].get("error_key"), "rmmErrNoPermission")
        st, res = self.op("POST", "dispatch", {"agent_id": aid, "script": "hostname", "shell": "powershell"})
        self.assertEqual((st, res.get("step_up_required")), (403, True))
        st, res = self.op("POST", "step-up", {"pin": "wrong-pin"})
        self.assertEqual((st, res.get("error_key")), (400, "acctWrongPassword"))
        su = self.step_up_token()
        st, res = self.op("POST", "dispatch", {"agent_id": aid, "script": "hostname", "shell": "powershell", "script_name": "Synthetic flow"}, step_up=su)
        self.assertEqual(st, 200, res)
        cmd_id = res["command"]["cmd_id"]
        self.assertEqual(self.agent("wake", {}, atok), (200, {"ok": True, "wake": True}))
        st, res = self.agent("telemetry", {"hostname": "SYN-FLOW-01", "os": "windows"}, atok)
        # commands go out signed: the agent checks the signature before it runs one
        sent = next(c for c in res["commands"] if (c.get("payload") or {}).get("cmd_id") == cmd_id)
        self.assertTrue(sent.get("signature"))
        # in: the output by chunk, then the result, seen in the agent list
        self.assertEqual(self.agent("command-chunk", {"cmd_id": cmd_id, "stdout_chunk": "SYN-"}, atok), (200, {"ok": True, "cmd_id": cmd_id}))
        self.assertEqual(self.agent("command-chunk", {"cmd_id": "nope"}, atok)[0], 400)
        st, res = self.agent("command-result", {"cmd_id": cmd_id, "exit_code": 0, "stdout": "SYN-FLOW-01\n", "duration_ms": 40}, atok)
        self.assertEqual(st, 200, res)
        cmd = next(c for c in self.op("GET", "list")[1]["commands"] if c.get("cmd_id") == cmd_id)
        self.assertEqual((cmd.get("stdout"), cmd.get("exit_code")), ("SYN-FLOW-01\n", 0))
        # a target dispatch to the same agent, and a restart, also need step-up
        self.assertEqual(self.op("POST", "dispatch-target", {"target_type": "agent", "target_id": aid, "script": "hostname", "shell": "powershell"})[0], 403)
        st, res = self.op("POST", "dispatch-target", {"target_type": "agent", "target_id": aid, "script": "hostname", "shell": "powershell"}, step_up=su)
        self.assertEqual((st, res.get("dispatched")), (200, [aid]), res)
        self.assertEqual(self.op("POST", "reboot", {"agent_id": aid})[1].get("step_up_required"), True)
        self.assertEqual(self.op("POST", "reboot", {"agent_id": aid, "delay_sec": 120}, step_up=su)[0], 200)
        self.assertEqual(self.op("POST", "bulk-action", {"action": "script", "agent_ids": [aid], "script": "hostname"})[1].get("step_up_required"), True)
        self.assertEqual(self.op("POST", "bulk-action", {"action": "reboot", "agent_ids": [aid]}, group="ugrp_viewer")[1].get("error_key"), "rmmErrNoPermission")

    def test_snapshots_and_support_request_in(self) -> None:
        aid, atok = self.enroll("SYN-FLOW-02")
        st, res = self.agent("logs/callback", {"channel": "Application", "entries": [{"level": "Warning", "message": "Synthetic app warning"}]}, atok)
        self.assertEqual(st, 200, res)
        self.assertIn("Synthetic app warning", json.dumps(self.op("GET", f"ops/logs?agent_id={aid}&channel=Application")[1]))
        self.assertEqual(self.agent("containers/callback", {"runtime": "docker", "containers": [{"name": "syn-web"}]}, atok)[0], 200)
        self.assertEqual(self.agent("registry/callback", {"hive": "HKLM", "subkey": "SOFTWARE\\Synthetic", "values": []}, atok)[0], 200)
        self.assertEqual(self.agent("script-callback", {"cmd_id": "syn-none"}, "not-a-token")[0], 401)
        # Support requests require the agent's Bearer token (unauthenticated calls get 401)
        self.assertEqual(self.raw("POST", R + "support-request", {"agent_id": aid, "user": "syn-user", "message": "No token"})[0], 401)
        st, res = self.agent("support-request", {"user": "syn-user", "message": "Synthetic printer jam"}, atok)
        self.assertEqual(st, 200, res)
        ag = next(a for a in self.op("GET", "list")[1]["agents"] if a["agent_id"] == aid)
        self.assertIn("Synthetic printer jam", json.dumps(ag.get("alerts")))
        self.assertEqual(self.agent("support-request", {"message": "Bad tok"}, "not-a-token")[0], 401)

    def test_step_up_methods_and_roles(self) -> None:
        st, res = self.op("GET", "step-up/methods")
        self.assertEqual((st, res["pin"], res["sso"], res["required"]), (200, True, False, True))
        st, res = self.op("GET", "my-roles", group="ugrp_tech")
        self.assertEqual((res["restricted"], res["active"]), (False, "ugrp_tech"))
        # the role a step-up token is issued for is one of the account, whatever it asks for
        st, res = self.op("POST", "step-up", {"pin": PIN, "group_id": "ugrp_support"})
        self.assertEqual(st, 200, res)
        self.assertEqual(self.sm.verify_step_up_token(res["step_up_token"], "admin").get("group_id"), "ugrp_admins")
        self.assertEqual(self.op("POST", "step-up/sso-start", {})[0], 400)
        self.assertEqual(self.op("GET", "step-up/sso-result?ticket=syn-none")[1], {"ok": True, "pending": True, "result": None})
        st, res = self.op("POST", "step-up/passkey-start", {})
        self.assertIn(st, (200, 400))
        self.assertEqual(self.op("POST", "step-up/passkey-verify", {"id": "syn-none"})[0], 403)

    def test_only_a_passkey_set_up_needs_the_passkey(self) -> None:
        """The PIN route confirms nobody who has no PIN and no password either."""
        from types import SimpleNamespace
        import z9_rmm_step_up_routes as routes
        sent: list[tuple[int, dict]] = []
        routes._route_step_up(SimpleNamespace(
            body=lambda allow_empty=False: {}, service=lambda name: False, settings=lambda: {}, headers={}, data_dir=Path(self._tmp.name),
            group=lambda wanted=None: "ugrp_admins", actor=lambda: "syn", send=lambda st, res: sent.append((st, res))))
        self.assertEqual([(st, res["error_key"], "step_up_token" in res) for st, res in sent], [(403, "stepUpNoWay", False)])

    def test_a_confirmation_only_works_for_the_user_who_gave_it(self) -> None:
        """Three people are signed in, who may all run scripts."""
        from unittest import mock
        import z9_rmm_agent as rmm
        import z9_rmm_step_up_routes as routes
        import z9_router
        import z9_sso as sso
        import z9_stepup_policy as policy
        aid, _ = self.enroll("SYN-FLOW-09")

        def user(_saved, tok):
            name = {"lmb_adm": "admin", "lmb_ann": "Ann", "lmb_bob": "bob"}.get(str(tok or ""))
            return {"id": 1, "username": name, "groups": ["Administrators"], "permissions": ["settings:write"]} if name else None

        def post(who: str, path: str, body: dict, step_up: str = "") -> tuple[int, dict]:
            st, res, _ = self.raw("POST", path, body, {"X-Z9-Token": who, **({"X-Z9-StepUp-Token": step_up} if step_up else {})})
            return st, res

        saved = self.sm._read_settings_file
        with mock.patch.object(self.sm, "_read_settings_file", side_effect=lambda: {**saved(), "businessMode": {"enabled": True}}), \
                mock.patch.object(self.sm, "bm_get_session_user", side_effect=user), mock.patch.object(routes, "get_session_user", side_effect=user), \
                mock.patch("z9_account_pin.confirm_with", return_value="pin"), mock.patch.object(z9_router.Request, "pin_ok", return_value=True), \
                mock.patch.object(policy, "verify_webauthn_stepup_assertion", return_value={"ok": True, "label": "Syn key"}):
            people = ("lmb_adm", "lmb_ann", "lmb_bob")
            given = [(who, post(who, R + "step-up", {"pin": PIN})[1]["step_up_token"]) for who in people]
            given += [(who, post(who, R + "step-up/passkey-verify", {"id": "syn"})[1]["step_up_token"]) for who in people]
            with mock.patch.object(sso, "oidc_user_is", return_value=True):
                req = mock.Mock(data_dir=Path(self._tmp.name))
                now = __import__("time").time()
                given.append(("lmb_ann", sso._step_up_result(req, {"stepUpUser": "Ann", "username": "Ann", "authTime": now, "stepUpStartedAt": now})["step_up_token"]))
            for owner, tok in given:
                for who in people:
                    want = 200 if who == owner else 403
                    with self.subTest(owner=owner[:7], who=who[:7]):
                        st, res = post(who, R + "dispatch", {"agent_id": aid, "script": "hostname", "shell": "powershell"}, tok)  # check_step_up
                        self.assertEqual((st, bool(res.get("step_up_required"))), (want, want == 403), res)
                        st, res = post(who, R + "dispatch", {"agent_id": aid, "script": "hostname", "shell": "powershell", "step_up_token": tok})
                        self.assertEqual(st, want, res)
                        st, res = post(who, "/api/v60/stepup/policy", {"step_up_token": tok})  # require_step_up
                        self.assertEqual(bool(res.get("step_up_required")), want == 403, res)
            # Trying it with another sign-in does not use it up for its owner, and names are compared whole.
            self.assertIsNotNone(rmm.verify_step_up_token(given[1][1], "Ann"))
            self.assertIsNone(rmm.verify_step_up_token(given[1][1], "Ann2"))
            self.assertIsNone(rmm.verify_step_up_token(given[1][1], ""))

    def test_the_audit_log_says_who_gets_a_role(self) -> None:
        st, res = self.op("POST", "user-groups/save", {"name": "Syn role", "permissions": {"rmm_scripting": True}, "signin_groups": ["Syn-Staff"], "customer_ids": ["cust_syn"]})
        self.assertEqual(st, 200, res)
        entry = next(e for e in self.op("GET", "audit")[1]["events"] if e.get("action") == "rmm_user_group_saved")
        self.assertEqual((entry["signin_groups"], entry["customer_ids"]), (["Syn-Staff"], ["cust_syn"]))

    def test_sso_result_goes_once_to_the_user_who_started_it(self) -> None:
        import time
        import z9_sso as sso
        with sso._STEP_UP_LOCK:
            sso._STEP_UP_RESULTS["syn-ticket"] = {"user": "Syn-User", "result": {"ok": True}, "expires_at": time.time() + 60}
        take = sso.take_step_up_result
        self.assertIsNone(take("syn-ticket", "someone-else"))
        self.assertIsNone(take("syn-ticket", None))
        self.assertEqual(take("syn-ticket", "syn-user")["result"], {"ok": True})
        self.assertIsNone(take("syn-ticket", "syn-user"))


if __name__ == "__main__":
    unittest.main()
