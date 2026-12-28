"""Batch 20: the RMM settings and fleet admin routes (z9_rmm_admin_routes) through the router, against the real RMM
state in a temp folder with synthetic data, in both directions (save, read back, delete). Only the outside calls (GitHub,
flows) are stubbed."""
import _paths  # noqa: F401
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import z9_rmm_admin_routes
import z9_rmm_agent
import z9_router


class FakeHttp:
    def __init__(self, body=None, group="ugrp_admins"):
        self.sent = []
        self.raw = []
        self._body = body
        self._group = group
        self.headers = {}

    def _send_json(self, status, payload):
        self.sent.append((int(status), payload))

    def _send_bytes(self, status, ctype, data, headers=None):
        self.raw.append((int(status), ctype, data))
        self.sent.append((int(status), None))

    def _read_json_body(self, allow_empty=True):
        if self._body is None and not allow_empty:
            raise ValueError("Empty request body")
        return self._body

    def _rmm_actor(self, step_up=None):
        return "synthetic-tech"

    def _rmm_group(self):
        return self._group


A = "/api/v56/rmm-agent/"


class RmmAdminRouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_b20_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        (self.d / "topology.json").write_text('{"nodes": [], "links": []}', encoding="utf-8")
        self.settings = {"flows": []}
        self.router = z9_router.Router(data_dir=lambda: self.d, module_enabled=lambda d, key: True, services={
            "read_settings": lambda: dict(self.settings), "load_topology": lambda: json.loads((self.d / "topology.json").read_text(encoding="utf-8")),
            "topology_path": lambda: self.d / "topology.json", "step_up_available": lambda: False,
        })
        self.router.add(z9_rmm_admin_routes)
        self.last_http = None

    def call(self, method, path, body=None, qs=None, group="ugrp_admins"):
        http = FakeHttp(body, group)
        self.last_http = http
        self.assertTrue(self.router.dispatch(http, method, A + path, qs or {}), path)
        return http.sent[-1]

    def crud(self, name, save_body, list_key, bad_body=None, delete_fail=400):
        st, res = self.call("POST", f"{name}/save", bad_body or {"name": ""})
        self.assertEqual(st, 400, (name, res))
        st, res = self.call("POST", f"{name}/save", save_body)
        self.assertEqual(st, 200, (name, res))
        st, res = self.call("GET", name)
        self.assertEqual(st, 200)
        items = [x for x in res[list_key] if x.get("name") == save_body["name"]]
        self.assertEqual(len(items), 1, (name, res))
        st, res = self.call("POST", f"{name}/delete", {"id": items[0]["id"]})
        self.assertEqual(st, 200, (name, res))
        st, res = self.call("GET", name)
        self.assertFalse([x for x in res[list_key] if x.get("name") == save_body["name"]], name)
        self.assertEqual(self.call("POST", f"{name}/save")[0], 400)  # no body
        return items[0]

    def test_customers_groups_onboarding_user_groups(self):
        self.crud("customers", {"name": "Synthetic Oy", "sites": "HQ, Branch"}, "customers")
        self.crud("groups", {"name": "Synthetic desks", "os_filter": "windows"}, "groups")
        self.crud("onboarding", {"name": "Synthetic hello", "run_type": "script", "script": "echo hi"}, "rules",
                  bad_body={"name": "x", "run_type": "nope"})
        self.crud("user-groups", {"name": "Synthetic helpdesk", "permissions": {"rmm_scripting": True}}, "groups")
        # groups/delete answers 200 even for an unknown id, as before; customers/delete for an unknown id is 400
        self.assertEqual(self.call("POST", "groups/delete", {"id": "grp_none"}), (200, {"ok": True, "deleted": False}))

    def test_scripts_log_alerts_maintenance_schedules(self):
        self.crud("scripts", {"name": "Synthetic uptime", "script": "uptime", "os": "linux"}, "scripts")
        self.crud("log-alerts", {"name": "Synthetic disk", "source_type": "syslog", "pattern": "I/O error"}, "rules")
        self.assertEqual(self.call("POST", "scripts/delete", {"id": "custom_none"}), (200, {"ok": True, "deleted": False}))
        st, res = self.call("POST", "schedules/save", {"name": "Synthetic nightly", "target_type": "nope", "target_id": "grp_x"})
        self.assertEqual(st, 400)
        st, res = self.call("POST", "schedules/save", {"name": "Synthetic nightly", "target_type": "group", "target_id": "grp_x",
                                                        "run_type": "flow", "flow_id": "flow-syn", "interval_min": 60})
        self.assertEqual(st, 200, res)
        sid = [x for x in self.call("GET", "schedules")[1]["schedules"] if x["name"] == "Synthetic nightly"][0]["id"]
        with mock.patch("z9_flow_engine.execute_flow", return_value={"ok": True, "log": ["ran"]}) as ex:
            st, res = self.call("POST", "schedules/run-now", {"id": sid})
            self.assertEqual(st, 200, res)
            self.assertEqual(ex.call_args.args[3], "flow-syn")
            self.assertEqual(ex.call_args.args[0], self.settings)
        self.assertEqual(self.call("POST", "schedules/run-now", {"id": "sch_none"})[0], 400)
        self.assertEqual(self.call("POST", "schedules/delete", {"id": sid}), (200, {"ok": True, "deleted": True}))

    def test_maintenance_windows_round_trip(self):
        # the old agent format: day names and whole hours; wrong fields are refused instead of saving a Sunday window
        for bad in ({"name": "Synthetic patch night", "days": [2], "start_time": "22:00"}, {"name": "Synthetic patch night"},
                    {"name": "Synthetic patch night", "days": ["Tue"], "start_hour": "ten"}):
            st, res = self.call("POST", "maintenance-windows/save", bad)
            self.assertEqual(st, 400, (bad, res))
        self.assertEqual(self.call("GET", "maintenance-windows")[1].get("windows"), [])
        st, res = self.call("POST", "maintenance-windows/save", {"name": "Synthetic patch night", "days": ["Tue"], "start_hour": 22, "end_hour": 0})
        self.assertEqual(st, 200, res)
        self.assertEqual((res["window"]["days"], res["window"]["start_hour"], res["window"]["end_hour"]), (["Tue"], 22, 0))
        wins = self.call("GET", "maintenance-windows")[1]
        found = [w for w in (wins.get("windows") or []) if w.get("name") == "Synthetic patch night"]
        self.assertEqual(len(found), 1, wins)
        self.assertEqual(self.call("POST", "maintenance-windows/delete", {"id": found[0]["id"]})[0], 200)

    def test_update_policy_and_github_check(self):
        st, res = self.call("POST", "update-policy", {"enabled": True, "target_version": "v5.24.0"})
        self.assertEqual(st, 200)
        pol = self.call("GET", "update-policy")[1]
        self.assertEqual((pol.get("policy") or pol).get("target_version"), "5.24.0", pol)
        with mock.patch.object(z9_rmm_agent, "fetch_github_agent_release", return_value={"ok": True, "version": "9.9.9"}) as gh:
            self.assertEqual(self.call("POST", "update-check-github"), (200, {"ok": True, "version": "9.9.9"}))
            gh.assert_called_once_with(self.d, repo="stsfin/lannoc")
        with mock.patch.object(z9_rmm_agent, "fetch_github_agent_release", side_effect=OSError("network unreachable")):
            st_err, res_err = self.call("POST", "update-check-github")
            self.assertEqual(st_err, 502)
            self.assertFalse(res_err["ok"])
            self.assertIn("network unreachable", res_err["error"])

    def test_role_checks_inside_handlers(self):
        self.call("POST", "user-groups/save", {"id": "ugrp_view", "name": "Synthetic viewers", "permissions": {}})
        for path, body in (("commands/cancel", {"cmd_id": "c1"}), ("commands/clear", {}), ("rolling-runs/abort", {"run_id": "r1"}),
                           ("log-alerts/scan", {"rule_id": "x"}), ("user-groups/signin-map", {"id": "ugrp_view"})):
            st, res = self.call("POST", path, body, group="ugrp_view")
            self.assertEqual((st, res["ok"]), (403, False), path)
            self.assertIn("permission", res["error"], path)
        # body errors come before the role check where they did before
        self.assertEqual(self.call("POST", "log-alerts/scan", None, group="ugrp_view")[0], 400)
        self.assertEqual(self.call("POST", "commands/cancel", None, group="ugrp_view")[0], 403)
        # admins pass the check and get the function's own answer
        self.assertEqual(self.call("POST", "commands/cancel", {"cmd_id": "c-none"})[0], 409)
        self.assertEqual(self.call("POST", "commands/cancel", {})[0], 409)
        self.assertEqual(self.call("POST", "commands/clear", {})[0], 200)
        self.assertEqual(self.call("POST", "rolling-runs/abort", {"run_id": "r-none"})[0], 400)
        st, res = self.call("POST", "user-groups/signin-map", {"id": "ugrp_view", "signin_groups": ["Synthetic-Helpdesk"]})
        self.assertEqual(st, 200, res)

    def test_endpoint_settings_need_a_known_agent(self):
        for path, body in (("capabilities", {"agent_id": "ag-none", "remote_exec": True}), ("disk-config", {"agent_id": "ag-none", "win_drives": ["C:"]}),
                           ("revoke", {"agent_id": "ag-none"}), ("alerts/clear", {"agent_id": "ag-none", "alert_id": "a1"}),
                           ("updates/block", {"agent_id": "ag-none", "update_id": "KB1"}), ("updates/scan", {"agent_id": "ag-none"}),
                           ("updates/install", {"agent_id": "ag-none", "install_all_unblocked": True})):
            st, res = self.call("POST", path, body)
            self.assertEqual((st, res["ok"]), (400, False), (path, res))
            self.assertEqual(self.call("POST", path)[0], 400, path)  # no body

    def test_reads(self):
        for path in ("scripts", "audit", "rolling-runs", "topology-links", "db-stats", "signing-key", "virtual-display-block", "fleet/containers"):
            st, res = self.call("GET", path)
            self.assertEqual(st, 200, (path, res))
        st, res = self.call("GET", "warranty-digest", qs={"days": ["9999"]})
        self.assertEqual(st, 200)
        st, res = self.call("GET", "warranty-digest", qs={"days": ["abc"]})
        self.assertEqual((st, res.get("error_key")), (400, "errNotANumber"))
        st, res = self.call("GET", "commands/history", qs={"agent_id": ["ag-none"], "page": ["2"], "per_page": ["5"]})
        self.assertEqual(st, 200, res)
        st, _ = self.call("GET", "compliance.csv")
        self.assertEqual(st, 200)
        self.assertTrue(self.last_http.raw[-1][1].startswith("text/csv"))
        self.assertEqual(self.call("POST", "enroll-tokens/list")[0], 200)
        self.assertEqual(self.call("POST", "enroll-tokens/revoke", {"token_id": "none"})[0], 404)
        self.assertEqual(self.call("POST", "enroll-tokens/revoke")[0], 404)  # empty body allowed, unknown id
        self.assertEqual(self.call("POST", "topology-links/confirm", {"links": []})[0] in (200, 400), True)


if __name__ == "__main__":
    unittest.main()
