"""Printer, quarantine list, client networks, flows and approvals over a real Z9 server and a made-up printer."""
import base64
import unittest

from http_recorder import Recorder
from live_server import LiveServerCase


def printer(method, path, body):
    if path == "/api/v1/storage":
        return 200, {"storage_list": [{"path": "/usb/", "free_space": 5}]}
    if path.startswith("/api/v1/files/usb/gone"):
        return 404, {}
    if method == "GET" and path.startswith("/api/v1/files/"):
        return 200, {"children": [{"name": "A.GCO", "type": "PRINT_FILE"}]}
    return 200, {}


class AutomationLiveRouteTests(LiveServerCase):
    def setUp(self):
        self.rec = Recorder(printer)
        self.addCleanup(self.rec.close)

    def test_the_printer_is_found_on_the_map(self):
        self.prusa()
        host = self.rec.url.split("//")[1].split(":")[0]
        for nodes, want in (([{"id": "a", "ips": ["192.0.2.8"]}, {"id": "b", "ips": [host]}], "b"),            # by its address
                            ([{"id": "a", "ips": ["192.0.2.8"]}, {"id": "p", "label": "Prusa MK4", "ips": ["192.0.2.9"]}], "p"),  # the map has an old one
                            ([{"id": "p", "label": "Prusa A"}, {"id": "q", "vendor": "Prusa Research"}], ""),      # which of the two?
                            ([{"id": "iot-9", "ips": ["192.0.2.8"]}], "")):
            self.save_map({"nodes": [{"label": "", **n} for n in nodes], "links": []})
            self.assertEqual(self.call("GET", "/api/v50/prusa/status")[1]["nodeId"], want)

    def test_nas_values_go_only_to_the_nas(self):
        from lannoc_metrics_probes import plan_metrics_targets
        cfg = {"truenasHost": "https://192.0.2.50"}
        jobs = lambda *nodes: [j["nodeId"] for j in plan_metrics_targets({"nodes": list(nodes)}, cfg)]
        self.assertEqual(jobs({"id": "tv", "ips": ["192.0.2.2"]}, {"id": "nas-old", "ips": ["192.0.2.7"]}), [])
        self.assertEqual(jobs({"id": "tv", "ips": ["192.0.2.2"]}, {"id": "n", "ips": ["192.0.2.50"]}), ["n"])
        self.assertEqual(jobs({"id": "tv", "ips": ["192.0.2.2"]}, {"id": "n", "label": "TrueNAS"}), ["n"])

    def prusa(self, on=True):
        self.sm._update_settings_under_lock(lambda s: s.update({"integrations": {"prusaEnabled": on, "prusaHost": self.rec.url, "prusaApiKey": "synthetic-key"}}))

    def test_printer_reads_and_writes(self):
        self.prusa()
        self.assertEqual(self.call("GET", "/api/v50/prusa/storage")[1]["storage_list"][0]["free_space"], 5)
        self.assertEqual(len(self.call("GET", "/api/v50/prusa/files?storage=usb&path=Parts/My%20box")[1]["children"]), 1)
        st, r = self.call("POST", "/api/v50/prusa/upload", {"storage": "usb", "path": "Parts/ä box.gcode", "contentBase64": base64.b64encode(b"G28\n").decode()})
        self.assertEqual((st, r["size"]), (200, 4), r)
        self.assertEqual(self.call("POST", "/api/v50/prusa/start-print", {"storage": "usb", "path": "A.GCO"})[0], 200)
        self.assertEqual(self.call("POST", "/api/v50/prusa/job-action", {"action": "pause", "jobId": 7})[0], 200)
        self.assertEqual([(m, p) for m, p, *_ in self.rec.calls], [
            ("GET", "/api/v1/storage"), ("GET", "/api/v1/files/usb/Parts/My%20box"), ("PUT", "/api/v1/files/usb/Parts/%C3%A4%20box.gcode"),
            ("POST", "/api/v1/files/usb/A.GCO"), ("PUT", "/api/v1/job/7/pause")])
        self.assertEqual({c[3].get("X-Api-Key") or c[3].get("X-api-key") for c in self.rec.calls}, {"synthetic-key"})

    def test_printer_refusals(self):
        self.prusa()
        st, r = self.call("POST", "/api/v50/prusa/start-print", {"storage": "usb", "path": "gone.gcode"})
        self.assertEqual((st, r["error_key"]), (400, "errPrusaReach"))
        self.assertEqual(self.call("POST", "/api/v50/prusa/start-print", {"path": "../../secret"})[0], 400)
        self.assertEqual(len(self.rec.calls), 1)
        for body in ({"action": "explode", "jobId": 1}, {"action": "stop", "jobId": "1/../2"}):
            self.assertEqual(self.call("POST", "/api/v50/prusa/job-action", body)[0], 400)
        self.prusa(on=False)
        n = len(self.rec.calls)
        self.assertEqual(self.call("GET", "/api/v50/prusa/storage")[1]["error_key"], "errPrusaOff")
        self.assertEqual(len(self.rec.calls), n, "a printer that is off is not called")

    def test_quarantine_list(self):
        st, r = self.call("POST", "/api/v50/quarantine", {"target": "02-00-00-AA-BB-CC", "reason": "Synthetic"})
        self.assertEqual((st, r["blocked"], r["record"]["mac"]), (200, False, "02:00:00:aa:bb:cc"))
        self.call("POST", "/api/v50/quarantine", {"target": "020000aabbcc"})
        self.assertEqual(len(self.call("GET", "/api/v50/quarantine")[1]["quarantined"]), 1, "the same device once")
        self.assertEqual(self.call("POST", "/api/v50/quarantine", {"target": "my laptop"})[1]["error_key"], "errIpOrMac")
        self.assertEqual(self.call("POST", "/api/v50/quarantine", {"target": "02:00:00:aa:bb:cc", "release": True})[1]["quarantined"], [])

    def test_client_networks_can_be_added_renamed_and_deleted(self):
        r = self.call("POST", "/api/v50/workspaces", {"name": "Synthetic client", "itglueOrgId": "123"})[1]
        ws = next(w for w in r["workspaces"] if w["name"] == "Synthetic client")
        self.assertEqual((r["activeId"], ws["active"]), ("default", False))
        r = self.call("POST", "/api/v50/workspaces", {"renameId": ws["id"], "newName": "Renamed"})[1]
        self.assertIn("Renamed", [w["name"] for w in r["workspaces"]])
        r = self.call("POST", "/api/v50/workspaces", {"deleteId": ws["id"]})[1]
        self.assertNotIn(ws["id"], [w["id"] for w in r["workspaces"]])

    def test_visitors_get_names_but_no_scripts_and_cannot_save(self):
        f = {"id": "secretive", "name": "Synthetic flow", "nodes": [{"id": "c", "type": "trigger_cron", "cfg": {"cron": "0 3 * * *", "target": "192.0.2.3"}},
                                                                    {"id": "s", "type": "act_bash_ssh", "cfg": {"script": "echo hidden-text"}}], "edges": []}
        self.assertEqual(self.call("POST", "/api/v41/flows", f)[0], 200)
        self.assertIn("hidden-text", str(self.call("GET", "/api/v41/flows")[1]))
        st, r = self.call("GET", "/api/v41/flows", token=False)
        if st == 200:
            mine = next(x for x in r["flows"] if x["id"] == "secretive")
            self.assertNotIn("hidden-text", str(r))
            self.assertNotIn("192.0.2.3", str(r))
            self.assertEqual((mine["limited"], mine["nodes"][0]["cfg"]), (True, {"cron": "0 3 * * *"}))
            self.assertEqual(self.call("POST", "/api/v41/flows", mine)[1]["error_key"], "errFlowLimited")
        else:
            self.assertEqual(st, 401)
        self.assertEqual(self.call("POST", "/api/v41/flows", f, token=False)[0], 401)

    def test_yes_and_no_go_on_along_their_own_connections(self):
        nodes = [{"id": "g", "type": "logic_approval", "cfg": {}}, *({"id": i, "type": "logic_time_window", "cfg": {}} for i in ("yes", "no"))]
        self.call("POST", "/api/v41/flows", {"id": "gate", "name": "gate", "nodes": nodes,
                                             "edges": [{"from": "g", "to": "yes", "branch": "ok"}, {"from": "g", "to": "no", "branch": "fail"}]})
        for answer, went in (("approve", "yes"), ("deny", "no")):
            self.assertTrue(self.call("POST", "/api/v41/flows/run", {"id": "gate", "dryRun": False})[1]["paused"])
            wait = next(a for a in self.call("GET", "/api/v50/approvals")[1]["approvals"] if a["status"] == "pending")
            st, r = self.call("POST", "/api/v50/approvals/decide", {"id": wait["id"], "decision": answer})
            self.assertEqual((st, [t["nodeId"] for t in r["resumed"]["trace"]]), (200, [went]))
            self.assertNotIn("ctx", r["approval"])


if __name__ == "__main__":
    unittest.main()
