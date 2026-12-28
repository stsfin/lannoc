"""Batch 21: the RMM endpoint ops routes (z9_rmm_ops_routes) through the router, against the real RMM state in a temp
folder with synthetic agents. Out: the action is queued as a signed command for the agent; in: the agent's answer
(service inventory) is stored and read back. Only the AI call is stubbed."""
import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import z9_rmm_agent
import z9_rmm_ops_routes
import z9_router

A = "/api/v56/rmm-agent/"
PIN = "syn-pin-4821"


class FakeHttp:
    def _client_key(self):
        return "syn-client"

    def __init__(self, body=None, group="ugrp_admins", headers=None):
        self.sent = []
        self._body = body
        self._group = group
        self.headers = dict(headers or {})

    def _send_json(self, status, payload):
        self.sent.append((int(status), payload))

    def _read_json_body(self, allow_empty=True):
        if self._body is None and not allow_empty:
            raise ValueError("Empty request body")
        return self._body

    def _rmm_actor(self, step_up=None):
        return "synthetic-tech"

    def _rmm_group(self):
        return self._group


class RmmOpsRouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_b21_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        st = z9_rmm_agent._load_state(self.d)
        st["agents"] = {
            "ag1": {"agent_id": "ag1", "hostname": "SYN-WIN-01", "os": "windows", "customer_id": "syn-a",
                    "live_processes": [{"pid": 4, "name": "System"}], "processes_at": "2026-12-21T10:00:00Z"},
            "ag2": {"agent_id": "ag2", "hostname": "syn-lnx-02", "os": "linux", "customer_id": "syn-b"},
            "ag3": {"agent_id": "ag3", "hostname": "syn-ro-03", "os": "linux", "customer_id": "syn-b"},
        }
        for aid in ("ag1", "ag2"):  # opted in to remote execution; ag3 keeps the read-only default
            st["agents"][aid].update({"signing_key": "c3ludGhldGljLWtleS0" + aid, "revoked": False,
                                      "capabilities": {"read_only_telemetry": False, "remote_exec": True}})
        st["agents"]["ag3"]["capabilities"] = {"read_only_telemetry": True, "remote_exec": False}
        z9_rmm_agent._save_state(self.d, st)
        self.step_up = False
        self.summaries = []
        self.throttle = SimpleNamespace(begin=lambda key: 0, success=lambda key: None)
        self.router = z9_router.Router(data_dir=lambda: self.d, module_enabled=lambda d, key: True, services={
            "step_up_available": lambda: self.step_up,
            "verify_step_up": lambda tok, user: {"operator": "syn-sso"} if tok == "syn-fresh" else None,
            "verify_admin_pin": lambda pin: pin == PIN,
            "read_settings": lambda: {},
            "is_pin_enabled": lambda: True,
            "sign_in": lambda: {"throttle": self.throttle},
            "session_summary_ai": lambda: self._fake_ai,
        })
        self.router.add(z9_rmm_ops_routes)

    def _fake_ai(self, system, user):
        self.summaries.append(user)
        return {"ok": True, "text": "Synthetic summary."}

    def call(self, method, path, body=None, qs=None, group="ugrp_admins", headers=None):
        http = FakeHttp(body, group, headers)
        self.assertTrue(self.router.dispatch(http, method, A + path, qs or {}), path)
        return http.sent[-1]

    def commands(self, agent_id):
        return [c for c in z9_rmm_agent.list_rmm_agents(self.d).get("commands") or [] if c.get("agent_id") == agent_id]

    def test_route_count(self):
        self.assertEqual(len(z9_rmm_ops_routes.ROUTES), 34)
        self.assertEqual(len({(m, p) for m, p, _, _ in z9_rmm_ops_routes.ROUTES}), 34)

    def test_list_and_process_snapshot(self):
        st, res = self.call("GET", "list")
        self.assertEqual((st, sorted(a["agent_id"] for a in res["agents"])), (200, ["ag1", "ag2", "ag3"]))
        z9_rmm_agent.save_user_group(self.d, {"id": "ugrp_syn_a", "name": "Synthetic A techs", "customer_ids": ["syn-a"],
                                                  "permissions": {"rmm_scripting": True}})
        st, res = self.call("GET", "list", group="ugrp_syn_a")
        self.assertEqual([a["agent_id"] for a in res["agents"]], ["ag1"])
        self.assertEqual(self.call("GET", "list", group="ugrp_syn_missing")[0], 403)
        st, res = self.call("GET", "ops/processes", qs={"agent_id": ["ag1"]})
        self.assertEqual((st, res["processes"][0]["name"], res["os"]), (200, "System", "windows"))
        self.assertEqual(self.call("GET", "ops/processes", qs={"agent_id": ["nope"]}), (404, {"ok": False, "error": "Agent not found", "error_key": "commonErrAgentNotFound"}))

    def test_actions_queue_signed_commands(self):
        before = len(self.commands("ag2"))
        st, res = self.call("POST", "ops/logs", {"agent_id": "ag2", "unit": "sshd", "lines": 20})
        self.assertEqual(st, 200, res)
        st, res = self.call("POST", "ops/containers", {"agent_id": "ag2", "action": "list"})
        self.assertEqual(st, 200, res)
        st, res = self.call("POST", "ops/canary-deploy", {"agent_id": "ag2"})
        self.assertEqual(st, 200, res)
        names = [c.get("script_name") for c in self.commands("ag2")]
        self.assertEqual(len(names) - before, 3, names)
        for want in ("[Logs] Live Log Tail", "[Containers] list", "[Security] Deploy Ransomware Canary"):
            self.assertIn(want, names)
        self.assertEqual(self.call("POST", "ops/containers", {"agent_id": "ag2", "action": "format-disk"})[0], 400)
        st, res = self.call("POST", "ops/logs", {"agent_id": "ag3"})
        self.assertEqual((st, res.get("error_key")), (400, "commonErrRemoteExecDisabled"))
        for path in ("ops/logs", "ops/containers", "ops/canary-deploy", "ops/account-action"):
            self.assertEqual(self.call("POST", path, {"agent_id": "nope"}), (404, {"ok": False, "error": "Agent not found", "error_key": "commonErrAgentNotFound"}), path)

    def test_step_up_and_pin(self):
        self.step_up = True
        # account actions: a fresh step-up token or the Admin PIN
        body = {"agent_id": "ag1", "action": "unlock", "username": "syn-user"}
        st, res = self.call("POST", "ops/account-action", body)
        self.assertEqual((st, res.get("step_up_required")), (403, True))
        self.assertEqual(self.call("POST", "ops/account-action", {**body, "pin": "wrong"})[0], 403)
        self.assertEqual(self.call("POST", "ops/account-action", {**body, "pin": PIN})[0], 200)
        self.assertEqual(self.call("POST", "ops/account-action", body, headers={"X-Z9-StepUp-Token": "syn-fresh"})[0], 200)
        st, res = self.call("POST", "ops/account-action", {**body, "action": "accept_baseline"})
        self.assertEqual((st, res.get("error_key")), (400, "localAdminErrNoAdminScan"), "nothing to accept before a scan")
        # registry: listing needs nothing, a write needs step-up, and the refusal has its error key
        self.assertEqual(self.call("POST", "ops/registry", {"agent_id": "ag1", "action": "list", "subkey": "SOFTWARE\\Syn"})[0], 200)
        st, res = self.call("POST", "ops/registry", {"agent_id": "ag1", "action": "set", "subkey": "SOFTWARE\\Syn", "name": "x", "value": "1"})
        self.assertEqual((st, res.get("error_key"), res.get("step_up_required")), (403, "rmmOpsErrAdminPinReq", True))
        # isolate: the step-up comes before the agent lookup
        st, res = self.call("POST", "ops/isolate", {"agent_id": "nope"})
        self.assertEqual((st, res.get("error_key")), (403, "rmmOpsErrAdminPinReq"))
        st, res = self.call("POST", "ops/isolate", {"agent_id": "nope", "pin": PIN})
        self.assertEqual((st, res.get("error_key")), (404, "commonErrAgentNotFound"))
        st, res = self.call("POST", "ops/isolate", {"agent_id": "ag1", "pin": PIN, "reason": "Synthetic incident"},
                            headers={"Host": "127.0.0.1:8899"})
        self.assertEqual(st, 200, res)
        self.assertIn("[Security] Isolate Host", [c.get("script_name") for c in self.commands("ag1")])
        # safe mode, uninstall and the escrow key take only a step-up token, not the PIN
        st, res = self.call("POST", "ops/safe-mode", {"agent_id": "ag1", "action": "enter", "pin": PIN})
        self.assertEqual((st, res.get("step_up_required")), (403, True))
        self.assertEqual(self.call("POST", "apps/uninstall", {"agent_id": "ag1", "uid": "x", "pin": PIN})[0], 403)
        self.assertEqual(self.call("POST", "ops/escrow-key", {"agent_id": "ag1", "pin": PIN})[0], 403)
        self.step_up = False
        st, res = self.call("POST", "ops/safe-mode", {"agent_id": "ag1", "action": "enter"})
        self.assertEqual(st, 403)
        self.assertIn("Set one up under Settings first", res["error"])

    def test_roles_checked_in_the_handlers(self):
        for method, path, body in (("POST", "ops/action", {"agent_id": "ag1", "action": "kill_pid", "target": "4"}),
                                   ("POST", "force-update", {"agent_id": "ag1"}), ("POST", "ops/identify", {"agent_id": "ag1"}),
                                   ("POST", "ops/fim-scan", {"agent_id": "ag1"}), ("GET", "session-log", None),
                                   ("POST", "session-log/summarize", {"id": "x"})):
            st, res = self.call(method, path, body, group="ugrp_viewer")
            self.assertEqual((st, res.get("error_key")), (403, "rmmErrNoPermission"), path)

    def test_service_inventory_in_and_watchlist_out(self):
        self.assertEqual(self.call("POST", "services/callback", {"services": []})[0], 401)

        def report(status):
            inv = {"services": [{"name": "SynSpooler", "display": "Synthetic Spooler", "status": status, "startup": "auto"}]}
            with mock.patch.object(z9_rmm_agent, "authenticate_rmm_agent", return_value={"agent_id": "ag1"}):
                return self.call("POST", "services/callback", inv, headers={"Authorization": "Bearer syn"})

        st, res = report("running")
        self.assertEqual((st, res["services"], res["watched_down"]), (200, 1, 0), res)
        stored = z9_rmm_agent._load_state(self.d)["agents"]["ag1"]["service_inventory"]["services"]
        self.assertEqual([(x["name"], x["status"]) for x in stored], [("SynSpooler", "running")])
        # out: watch the service and ask for a restart; in: the next report shows it down
        st, res = self.call("POST", "services/watchlist", {"agent_id": "ag1", "watched": ["SynSpooler"]})
        self.assertEqual(st, 200, res)
        st, res = self.call("POST", "ops/services", {"agent_id": "ag1", "action": "restart", "service_name": "SynSpooler"})
        self.assertEqual(st, 200, res)
        st, res = report("stopped")
        self.assertEqual((st, res["watched_down"]), (200, 1), res)

    def test_location_stays_inside_the_roles_customers(self):
        z9_rmm_agent.save_user_group(self.d, {"id": "ugrp_syn_a", "name": "Synthetic A techs", "customer_ids": ["syn-a"],
                                                  "permissions": {"rmm_agent_admin": True}})
        st, res = self.call("POST", "location", {"agent_id": "ag1", "customer_id": "syn-b"}, group="ugrp_syn_a")
        self.assertEqual((st, res["error"]), (403, "Your role cannot manage this customer's endpoints."))
        st, res = self.call("POST", "location", {"agent_id": "ag1", "site": "Synthetic HQ"})
        self.assertEqual(st, 200, res)
        ag = next(a for a in z9_rmm_agent.list_rmm_agents(self.d)["agents"] if a["agent_id"] == "ag1")
        self.assertEqual(ag.get("customer_id"), "syn-a")

    def test_session_log_and_summary(self):
        st, res = self.call("GET", "session-log")
        self.assertEqual(st, 200, res)
        self.assertEqual(self.call("GET", "session-log/entry", qs={"id": ["nope"]})[0], 404)
        st, res = self.call("POST", "session-log/summarize", {"id": "nope"})
        self.assertEqual(st, 400, res)

    def test_snapshots_answer_for_unknown_agents(self):
        for path in ("ops/logs", "ops/admin-drift", "ops/registry", "ops/security-ops"):
            st, res = self.call("GET", path, qs={"agent_id": ["ag1"]})
            self.assertEqual(st, 200, (path, res))


if __name__ == "__main__":
    unittest.main()
