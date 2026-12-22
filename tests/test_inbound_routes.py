"""What outside systems call, on a real server: the public API (/api/v1, API key), flow webhooks and the ticket inbox (their
own secrets), remote site agents, and network probes (one-time enrollment, then their own token)."""
from __future__ import annotations

import threading
import time
import unittest
from unittest import mock

from live_server import LiveServerCase

A, B = "02:00:00:00:00:0A", "02:00:00:00:00:0B"


class InboundRouteTests(LiveServerCase):
    def setUp(self) -> None:
        self.save_map({"meta": {"version": 1, "scannedAt": "2026-12-22T08:00:00+02:00"}, "links": [], "nodes": [
            {"id": "pc", "label": "Office PC", "category": "pc", "ips": ["192.0.2.5"], "mac": f"{A} / {B}", "macs": [A, B], "online": True},
            {"id": "cam 1", "label": "Camera", "category": "camera", "ips": ["192.0.2.6"], "online": False}]})

    def nodes(self) -> dict[str, dict]:
        return {n["id"]: n for n in self.sm.load_topology()["nodes"]}

    def user(self, *permissions: str) -> dict[str, str]:
        """Headers of a signed-in Business Mode user with these permissions."""
        p = mock.patch.object(self.sm, "bm_get_session_user", lambda saved, tok: {"username": "syn", "permissions": list(permissions), "groups": []} if tok == "bm-user" else None)
        p.start()
        self.addCleanup(p.stop)
        return {"X-LanMap-Token": "bm-user"}

    # --- public API -----------------------------------------------------------------------------------------------
    def test_reading_the_public_api(self) -> None:
        st, res = self.call("GET", "/api/v1/summary")
        self.assertEqual((st, res["nodesTotal"], res["online"], res["offline"], res["version"]), (200, 2, 1, 1, 1))
        res = self.call("GET", "/api/v1/devices")[1]
        self.assertEqual((res["count"], res["devices"][0]["ips"], sorted(res["devices"][0])),
                         (2, ["192.0.2.5"], ["category", "id", "ips", "label", "mac", "online", "pingMs", "room", "vlan"]))
        self.assertEqual(self.call("GET", "/api/v1/devices/cam%201")[1]["device"]["label"], "Camera")
        self.assertEqual(self.call("GET", "/api/v1/devices/none"), (404, {"ok": False, "error": "Device not found: none"}))
        self.assertIn("/api/v1/devices", str(self.call("GET", "/api/docs")[1]["paths"]))
        for path in ("summary", "devices", "devices/pc"):
            self.assertEqual(self.call("GET", "/api/v1/" + path, token=False)[0], 401, path)

    def test_scan_and_event(self) -> None:
        with mock.patch.object(self.sm, "run_quick_scan", lambda *a, **k: {"ok": True, "online": 1}):
            self.assertEqual(self.call("POST", "/api/v1/scan", {}), (200, {"ok": True, "online": 1}))
        st, res = self.call("POST", "/api/v1/webhook/event", {"title": "Synthetic alarm", "kind": "info", "nodeId": "pc"})
        self.assertTrue(st == 200 and res["ts"])
        self.assertIn(("Synthetic alarm", "pc"), [(e["label"], e["nodeId"]) for e in self.sm._history.get_payload()["events"]])
        self.assertEqual(self.call("POST", "/api/v1/webhook/event")[0], 400)
        for path in ("scan", "webhook/event"):
            self.assertEqual(self.call("POST", "/api/v1/" + path, {}, token=False)[0], 401, path)

    def test_wake_a_device(self) -> None:
        import lannoc_automation
        sent = []
        for mod in (self.sm, lannoc_automation):
            if hasattr(mod, "send_wol_magic_packet"):
                p = mock.patch.object(mod, "send_wol_magic_packet", lambda mac, *a: sent.append(mac))
                p.start()
                self.addCleanup(p.stop)
        st, res = self.call("POST", "/api/v1/devices/office%20pc/wol", {})
        self.assertEqual((st, res["id"], sent), (200, "pc", [A, B]), res)  # every address of the device
        self.assertEqual(self.call("POST", "/api/v1/devices/cam%201/wol", {})[0], 404)
        self.assertEqual(self.raw("POST", "/api/v1/devices/pc/dance", {})[0], 404)
        self.assertEqual(self.raw("POST", "/api/v1/devices/pc/wol", {}, token=False, headers=self.user("map:read"))[0], 403)
        self.assertEqual(self.raw("POST", "/api/v1/devices/pc/wol", {}, token=False, headers=self.user("devices:power"))[0], 200)

    # --- flow webhooks --------------------------------------------------------------------------------------------
    def flow(self) -> str:
        import lannoc_automation as au
        self.sm._update_settings_under_lock(lambda cur: cur.update({"v41Flows": [{"id": "f1", "name": "Synthetic flow", "enabled": True, "nodes": [], "edges": []}]}))
        secret = self.sm._update_settings_under_lock(lambda cur: au.ensure_flow_webhook(cur, "f1"))["secret"]
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: [cur.pop(k, None) for k in ("v41Flows", "v43FlowWebhooks", "v43WebhookLog", "v43Push", "synOther", "synFlow")])
        return secret

    def test_flow_webhook(self) -> None:
        import lannoc_automation as au
        secret, free, seen = self.flow(), [], {}

        def run(saved, topology, data_dir, fid, dry_run=False, initial_ctx=None, **k):
            seen.update(initial_ctx or {}, dry=dry_run)

            def other_request():
                got = self.sm._settings_lock.acquire(timeout=1)
                free.append(got)
                if got:
                    self.sm._settings_lock.release()
            t = threading.Thread(target=other_request)
            t.start()
            t.join()
            saved["synFlow"] = "written by the flow"
            if free[-1]:  # someone saves settings while the flow runs
                self.sm._update_settings_under_lock(lambda cur: cur.update({"synOther": 1}))
            return {"trace": [{"step": 1}]}
        with mock.patch.object(au, "execute_flow", run):
            url = "/api/v41/flows/webhook/f1"
            self.assertEqual(self.raw("POST", url, {"secret": "wrong"}, token=False)[0], 401)
            self.assertEqual(self.raw("POST", url, {}, token=False)[0], 401)
            self.assertEqual((seen, self.raw("POST", "/api/v41/flows/webhook/none", {"secret": secret}, token=False)[0]), ({}, 400))
            st, res = self.call("POST", url, {"secret": secret, "ip": "192.0.2.5", "event": "Synthetic"}, token=False)
            self.assertEqual((st, res["flowName"], len(res["trace"]), seen["node.ip"], seen["dry"]), (200, "Synthetic flow", 1, "192.0.2.5", False), res)
            self.assertEqual(self.raw("POST", url, {}, token=False, headers={"X-Webhook-Secret": secret})[0], 200)
            self.assertEqual(self.raw("POST", url, {}, token=False, headers={"Authorization": "Bearer " + secret})[0], 200)
        self.assertEqual(free, [True] * 3, "the settings lock was held while the flow ran")
        now = self.sm._read_settings_file()
        self.assertEqual((now["synOther"], now["synFlow"], [e["event"] for e in now["v43WebhookLog"]], len(now["v43Push"]["inbox"])), (1, "written by the flow", ["webhook", "webhook", "Synthetic"], 3))

    # --- ticket inbox ---------------------------------------------------------------------------------------------
    def test_ticket_inbox(self) -> None:
        import lannoc_msp_ops as ops
        url = "/api/v57/tickets/webhook-inbound"
        self.assertEqual(self.raw("POST", url, {"title": "x"}, token=False)[0], 401)  # nothing set up: closed
        with ops._STATE_LOCK:
            st = ops._load_state(self.d)
            st.setdefault("psa_config", {})["inbound_secret"] = "syn-psa"
            ops._save_state(self.d, st)
        self.assertEqual(self.raw("POST", url, {"title": "x"}, token=False, headers={"X-PSA-Secret": "wrong"})[0], 401)
        st, raw, _ = self.raw("POST", url, {"title": "Synthetic ticket", "external_id": "E1"}, token=False, headers={"X-PSA-Secret": "syn-psa"})
        self.assertEqual((st, b"Synthetic ticket" in raw, b"_status" in raw), (200, True, False), raw)
        self.assertEqual(self.raw("POST", url, {"external_id": "E1", "status": "resolved"}, token=False, headers={"Authorization": "Bearer syn-psa"})[0], 200)

    def test_custom_probes_poll_now(self) -> None:
        self.assertEqual(self.call("POST", "/api/v81/noc-pro/probes/poll-now", {})[1]["ok"], True)
        self.assertEqual(self.call("POST", "/api/v81/noc-pro/probes/poll-now", {}, token=False)[0], 401)

    # --- remote site agents ---------------------------------------------------------------------------------------
    def test_site_agent_report(self) -> None:
        url = "/api/v38/agent/report"
        body = {"site": "Cabin", "agent": {"hostname": "syn"}, "hosts": [
            {"ip": "192.0.2.5", "online": False}, {"ip": "192.0.2.99", "mac": B.lower(), "online": True}, {"ip": "192.0.2.77", "hostname": "New one"}]}
        self.assertEqual(self.call("POST", url, body, token=False)[0], 401)
        self.assertEqual(self.raw("POST", url, body, token=False, headers=self.user("map:read"))[0], 403)
        self.assertEqual(set(self.nodes()), {"pc", "cam 1"})
        st, res = self.call("POST", url, body)
        # the PC is known by its address and by its second MAC: updated, not added again
        self.assertEqual((st, res["added"], res["updated"], set(self.nodes())), (200, 1, 2, {"pc", "cam 1", "agent-cabin-192-0-2-77"}), res)
        self.assertEqual(self.call("POST", url, body)[1]["added"], 0)
        self.assertEqual(self.raw("POST", url, body, token=False, headers=self.user("map:write"))[0], 200)

    def test_site_agent_report_waits_for_a_running_scan(self) -> None:
        self.sm._scan_lock.acquire()
        done = []
        t = threading.Thread(target=lambda: done.append(self.call("POST", "/api/v38/agent/report", {"hosts": [{"ip": "192.0.2.78"}]})[0]))
        try:
            t.start()
            time.sleep(0.4)
            self.assertEqual((done, "agent-remote-site-192-0-2-78" in self.nodes()), ([], False))
        finally:
            self.sm._scan_lock.release()
        t.join(10)
        self.assertEqual(done, [200])

    # --- network probes -------------------------------------------------------------------------------------------
    def test_probe_enrolls_once_and_reports(self) -> None:
        import lannoc_probe_netbrain as pn
        tok = pn.create_enrollment_token(self.d, site_name="Cabin")
        enroll = tok.get("enrollToken") or tok.get("token")
        self.assertEqual(self.call("POST", "/api/v52/probe/register", {"enrollToken": "wrong"}, token=False)[0], 401)
        self.assertEqual(self.call("POST", "/api/v52/probe/register", {}, token=False)[0], 400)
        # five at the same moment: the one-time token lets one in
        real, answers = pn._load_store, []

        def slow(data_dir):
            store = real(data_dir)
            time.sleep(0.05)
            return store
        with mock.patch.object(pn, "_load_store", slow):
            ts = [threading.Thread(target=lambda: answers.append(self.call("POST", "/api/v52/probe/register", {"enrollToken": enroll, "name": "syn"}, token=False))) for _ in range(5)]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
        self.assertEqual(sorted(st for st, _ in answers), [200, 401, 401, 401, 401])
        probe = next(r["token"] for st, r in answers if st == 200)
        report = {"hosts": [{"ip": "192.0.2.6", "online": True, "pingMs": 4}, {"ip": "192.0.2.80"}]}
        url = "/api/v52/probe/report"
        self.assertEqual(self.raw("POST", url, report, token=False, headers={"Authorization": "Bearer wrong"})[0], 401)
        st, raw, _ = self.raw("POST", url, report, token=False, headers={"Authorization": "Bearer " + probe})
        self.assertEqual((st, b"latestAgentSha256" in raw, self.nodes()["cam 1"]["online"], self.nodes()["cam 1"]["remoteProbe"]["siteName"]), (200, True, True, "Cabin"), raw)
        self.assertEqual(self.sm.load_topology()["meta"]["version"], 2)
        self.assertEqual(self.raw("POST", url, report, token=False, headers={"X-Probe-Token": probe})[0], 200)


if __name__ == "__main__":
    unittest.main()
