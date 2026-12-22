"""The /api/v41 automation routes (SSH keys, console scripts, flows, Wake-on-LAN, boot sequences, power cost)
and the /api/v43 ones (flow webhooks, secrets, risers, quick actions, push alerts)
answered by lannoc_automation.ROUTES through the router, against synthetic settings (both directions)."""
import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_automation as auto
import lannoc_router


class FakeHttp:
    def __init__(self, body=None):
        self.sent = []
        self._body = body
        self.headers = {}

    def _send_json(self, status, payload):
        self.sent.append((int(status), payload))

    def _read_json_body(self, allow_empty=True):
        if self._body is None and not allow_empty:
            raise ValueError("Empty request body")
        return self._body


class AutomationRouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_v41_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.saved = {}
        self.writes = 0

        def update(mut):
            cur = dict(self.saved)
            res = mut(cur)          # raises before the write, like serve_map's _update_settings_under_lock
            self.saved = cur
            self.writes += 1
            return res
        self.router = lannoc_router.Router(data_dir=lambda: self.d, module_enabled=lambda d, key: True, services={
            "read_settings": lambda: dict(self.saved), "update_settings": update,
            "load_topology": lambda: {"nodes": [{"id": "nas", "label": "Synthetic NAS", "ip": "127.0.0.5", "category": "nas"}], "links": []},
        })
        self.router.add(auto)

    def call(self, method, path, body=None, qs=None):
        http = FakeHttp(body)
        self.assertTrue(self.router.dispatch(http, method, path, qs or {}), path)
        return http.sent[-1]

    def test_every_v41_path_is_on_the_router(self):
        paths = {(m, p) for m, p, *_ in auto.ROUTES if p.startswith("/api/v41/")}
        self.assertEqual(len(paths), 25)

    def test_scripts_flows_and_boot_sequences_round_trip(self):
        for kind, save_body, list_key, item_key in (
            ("scripts", {"name": "Synthetic uptime", "script": "uptime"}, "scripts", "script"),
            ("flows", {"name": "Synthetic flow", "nodes": [{"id": "t", "type": "trigger_cron", "cfg": {}}], "edges": []}, "flows", "flow"),
            ("boot-seq", {"name": "Synthetic boot", "steps": [{"mac": "02:00:00:00:00:02"}]}, "sequences", "sequence"),
        ):
            st, res = self.call("POST", f"/api/v41/{kind}", save_body)
            self.assertEqual(st, 200, res)
            iid = res[item_key]["id"]
            st, res = self.call("GET", f"/api/v41/{kind}")
            self.assertIn(iid, [x["id"] for x in res[list_key]])
            st, res = self.call("POST", f"/api/v41/{kind}/delete", {"id": iid})
            self.assertEqual(st, 200)
            self.assertNotIn(iid, [x["id"] for x in res[list_key]])  # flows also lists the built-in examples

    def test_failed_save_writes_nothing_and_answers_400(self):
        st, res = self.call("POST", "/api/v41/boot-seq", {"name": ""})
        self.assertEqual((st, res["ok"]), (400, False))
        self.assertEqual(self.writes, 0)
        st, res = self.call("POST", "/api/v41/power/cost", {"rate": "abc"})
        self.assertEqual(st, 400)
        self.assertEqual(self.writes, 0)
        st, _ = self.call("POST", "/api/v41/flows", None)
        self.assertEqual(st, 400)

    def test_power_cost_saves_and_reads_back(self):
        st, res = self.call("POST", "/api/v41/power-cost/rate", {"rateEurKwh": 9, "extraDevices": [{"label": "Synthetic fridge", "watts": 80}, {"label": "", "watts": 1}]})
        self.assertEqual(st, 200)
        self.assertEqual(self.saved["v41PowerRateEur"], 5.0, "clamped to 5 €/kWh")
        self.assertEqual(self.saved["v41PowerCfg"]["extraDevices"], [{"label": "Synthetic fridge", "watts": 80.0}])
        for path, qs in (("/api/v41/power-cost", {}), ("/api/v41/power/cost", {"rate": ["0.2"]})):
            st, res = self.call("GET", path, qs=qs)
            self.assertEqual(st, 200)
        self.assertEqual(res["rateEurKwh"], 0.2)

    def test_flow_run_and_wol_pass_their_arguments(self):
        with mock.patch.object(auto, "execute_flow", return_value={"ok": True, "trace": []}) as ex:
            self.call("POST", "/api/v41/flows/run", {"id": "f1"})
        self.assertEqual(ex.call_args.args[3], "f1")
        self.assertTrue(ex.call_args.kwargs["dry_run"], "dry run unless asked otherwise")
        with mock.patch.object(auto, "send_wol_magic_packet", return_value={"ok": True}) as wol:
            self.call("POST", "/api/v41/wol/send", {"mac": "02:00:00:00:00:01"})
        self.assertEqual(wol.call_args.args, ("02:00:00:00:00:01", "255.255.255.255", 9))
        st, res = self.call("GET", "/api/v41/flows/templates")
        self.assertTrue(res["templates"])

    def test_ssh_keys(self):
        st, res = self.call("POST", "/api/v41/ssh-keys/import", {"name": "bad", "privateKey": "nope"})
        self.assertEqual(st, 400)
        st, res = self.call("GET", "/api/v41/ssh-keys")
        self.assertEqual((st, res["keys"]), (200, []))

    def test_every_v43_path_is_on_the_router(self):
        paths = {(m, p) for m, p, *_ in auto.ROUTES if p.startswith("/api/v43/")}
        self.assertEqual(len(paths), 14)

    def test_flow_webhook_rotate_toggle_delete(self):
        st, res = self.call("POST", "/api/v41/flows", {"name": "Synthetic hook flow", "nodes": [{"id": "t", "type": "trigger_webhook", "cfg": {}}], "edges": []})
        fid = res["flow"]["id"]
        writes = self.writes
        st, res = self.call("GET", "/api/v43/flow-webhooks")
        first = next(w for w in res["webhooks"] if w["flowId"] == fid)["secret"]
        self.assertEqual(self.writes, writes + 1, "listing stores the secrets it creates")
        st, res = self.call("POST", "/api/v43/flow-webhooks/rotate", {"flowId": fid})
        self.assertNotEqual(res["webhook"]["secret"], first)
        self.assertEqual(self.saved["v43FlowWebhooks"][fid]["secret"], res["webhook"]["secret"])
        st, res = self.call("POST", "/api/v43/flow-webhooks/toggle", {"flowId": fid, "enabled": False})
        self.assertFalse(self.saved["v43FlowWebhooks"][fid]["enabled"])
        st, res = self.call("POST", "/api/v43/flow-webhooks/delete", {"flowId": fid})
        self.assertEqual((st, res["deleted"]), (200, True))
        st, res = self.call("GET", "/api/v43/flow-webhooks")
        self.assertNotIn(fid, [w["flowId"] for w in res["webhooks"]])
        writes = self.writes
        st, res = self.call("POST", "/api/v43/flow-webhooks/rotate", {})
        self.assertEqual((st, self.writes), (400, writes))

    def test_secrets_risers_and_push(self):
        with mock.patch.dict("os.environ", {"Z9SYN_KEY": "synthetic-value"}):
            st, res = self.call("POST", "/api/v43/secrets/config", {"envPrefix": "Z9SYN_"})
            self.assertIn("Z9SYN_KEY", res["matchingEnvVars"])
            st, res = self.call("POST", "/api/v43/secrets/test", {"ref": "${ENV:Z9SYN_KEY}"})
        self.assertEqual((res["ok"], res["length"]), (True, 15))
        self.assertNotIn("synthetic", str(res))
        st, res = self.call("GET", "/api/v43/secrets/config")
        self.assertEqual(res["envPrefix"], "Z9SYN_")

        st, res = self.call("POST", "/api/v43/risers", {"fromNodeId": "nas", "toNodeId": "sw", "fromFloor": "1", "toFloor": "2"})
        rid = res["riser"]["id"]
        self.assertIn(rid, [r["id"] for r in res["risers"]])
        st, res = self.call("GET", "/api/v43/risers")
        self.assertIn(rid, [r["id"] for r in res["risers"]])
        st, res = self.call("POST", "/api/v43/risers/delete", {"id": rid})
        self.assertNotIn(rid, [r["id"] for r in res["risers"]])
        writes = self.writes
        st, _ = self.call("POST", "/api/v43/risers", {"fromNodeId": "nas", "toNodeId": "nas"})
        self.assertEqual((st, self.writes), (400, writes))

        st, res = self.call("POST", "/api/v43/push/config", {"notifyRogueArp": False})
        self.assertFalse(res["notifyRogueArp"])
        st, res = self.call("POST", "/api/v43/push/test", None)
        self.assertEqual(res["push"]["inbox"][0]["id"], res["event"]["id"])
        st, res = self.call("GET", "/api/v43/push/config")
        self.assertEqual(len(res["inbox"]), 1)
        st, res = self.call("GET", "/api/v43/quick-actions")
        self.assertEqual((st, res["summary"]["total"]), (200, 1))


if __name__ == "__main__":
    unittest.main()
