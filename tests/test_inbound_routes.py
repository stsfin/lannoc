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

    def test_events_are_kept_short_and_need_a_text(self) -> None:
        url = "/api/v1/webhook/event"
        for body in ({}, ["x"], {"kind": "info"}):
            self.assertEqual(self.call("POST", url, body)[0], 400, body)
        self.assertEqual(self.call("POST", url, {"title": "T" * 5000, "detail": "D" * 9000, "nodeId": "n" * 900, "kind": "<b>odd"})[0], 200)
        e = self.sm._history.get_payload()["events"][0]
        self.assertEqual((len(e["label"]), len(e["detail"]), len(e["nodeId"]), e["kind"]), (180, 2000, 120, "info"))

    def test_description_of_the_api(self) -> None:
        spec = self.call("GET", "/api/docs")[1]
        self.assertEqual(spec["info"]["title"], "Z9 Control Center API")
        schemes = spec["components"]["securitySchemes"]
        for path, ops in spec["paths"].items():
            for method, op in ops.items():
                self.assertTrue(op["responses"]["200"]["description"], path)  # OpenAPI asks for the answers of every call
                self.assertTrue(all(name in schemes for sec in op.get("security", spec["security"]) for name in sec), path)
                self.assertEqual("{" in path, bool(op.get("parameters")), path)
                url = path.replace("{id}", "pc").replace("{flowId}", "none")
                self.assertNotEqual(self.raw(method.upper(), url, {} if method == "post" else None, token=False)[0], 404, path)

    def test_devices_with_one_address_field(self) -> None:
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [{"id": "x", "label": "X", "ip": "192.0.2.8", "macs": [A, B], "online": True}]})
        dev = self.call("GET", "/api/v1/devices")[1]["devices"][0]
        self.assertEqual((dev["ips"], dev["mac"]), (["192.0.2.8"], f"{A} / {B}"))

    def test_wake_a_device(self) -> None:
        import lannoc_public_api
        sent = []
        p = mock.patch.object(lannoc_public_api, "send_wol_magic_packet", sent.append)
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
        import lannoc_flow_webhooks as au
        self.sm._update_settings_under_lock(lambda cur: cur.update({"v41Flows": [{"id": "f1", "name": "Synthetic flow", "enabled": True, "nodes": [], "edges": []}]}))
        secret = self.sm._update_settings_under_lock(lambda cur: au.ensure_flow_webhook(cur, "f1"))["secret"]
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: [cur.pop(k, None) for k in ("v41Flows", "v43FlowWebhooks", "v43WebhookLog", "v43Push", "synOther", "synFlow")])
        return secret

    def test_flow_webhook(self) -> None:
        import lannoc_flow_webhooks as au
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
            self.assertEqual((seen, self.raw("POST", "/api/v41/flows/webhook/none", {"secret": secret}, token=False)[0]), ({}, 401))
            st, res = self.call("POST", url, {"secret": secret, "ip": "192.0.2.5", "event": "Synthetic"}, token=False)
            self.assertEqual((st, res["flowName"], len(res["trace"]), seen["node.ip"], seen["dry"]), (200, "Synthetic flow", 1, "192.0.2.5", False), res)
            self.assertEqual(self.raw("POST", url, {}, token=False, headers={"X-Webhook-Secret": secret})[0], 200)
            self.assertEqual(self.raw("POST", url, {}, token=False, headers={"Authorization": "Bearer " + secret})[0], 200)
        self.assertEqual(free, [True] * 3, "the settings lock was held while the flow ran")
        now = self.sm._read_settings_file()
        self.assertEqual((now["synOther"], now["synFlow"], [e["event"] for e in now["v43WebhookLog"]], len(now["v43Push"]["inbox"])), (1, "written by the flow", ["webhook", "webhook", "Synthetic"], 3))

    def test_flow_webhook_with_odd_input(self) -> None:
        import lannoc_flow_webhooks
        secret, url, dry = self.flow(), "/api/v41/flows/webhook/f1", []
        with mock.patch.object(lannoc_flow_webhooks, "execute_flow", lambda *a, dry_run=False, **k: dry.append(dry_run) or {"trace": []}):
            self.assertEqual(self.raw("POST", url, {"secret": "v\u00e4\u00e4r\u00e4"}, token=False)[0], 401)
            for said in ("false", "0", False, None, "true", True, 1):
                self.assertEqual(self.raw("POST", url, {"secret": secret, "dryRun": said}, token=False)[0], 200)
            self.assertEqual(dry, [False] * 4 + [True] * 3)
            for named in ("203.0.113.9, 192.0.2.1", "<b>" + "x" * 400):
                self.raw("POST", url, {"secret": secret}, token=False, headers={"X-Forwarded-For": named})
            self.assertEqual([e["sourceIp"] for e in self.sm._read_settings_file()["v43WebhookLog"][:2]], ["127.0.0.1", "127.0.0.1 \u2190 203.0.113.9"])
            # turned off: only who has the secret is told
            self.sm._update_settings_under_lock(lambda cur: lannoc_flow_webhooks.set_flow_webhook_enabled(cur, "f1", False))
            told = [self.raw("POST", url, {"secret": s}, token=False)[1] for s in ("wrong", secret)]
        self.assertEqual([b"disabled" in t for t in told], [False, True])

    # --- ticket inbox ---------------------------------------------------------------------------------------------
    def test_ticket_inbox(self) -> None:
        import lannoc_enterprise_store as ops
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

    def test_ticket_inbox_with_the_numbers_of_the_helpdesk(self) -> None:
        import lannoc_enterprise_store
        import lannoc_tickets
        url, pushed = "/api/v57/tickets/webhook-inbound", []
        with lannoc_enterprise_store._STATE_LOCK:
            st = lannoc_enterprise_store._load_state(self.d)
            st["tickets"], st["psa_config"] = [], {"enabled": True, "webhook_url": "http://192.0.2.200/in", "inbound_secret": "syn-psa", "auto_push_on_create": True, "auto_push_on_update": True}
            lannoc_enterprise_store._save_state(self.d, st)

        def send(body, **headers):
            return self.call("POST", url, body, token=False, headers=headers or {"X-PSA-Secret": "syn-psa"})
        with mock.patch.object(lannoc_tickets, "_push_psa_webhook", lambda psa, event, ticket: pushed.append(event) or {"pushed": True}):
            st, res = send({"id": 4711, "title": "From the desk"})  # its own number, not one of Z9
            first = res["ticket"]
            self.assertEqual((st, first["external_id"], first["title"]), (200, "4711", "From the desk"))
            self.assertEqual([send({"id": 4711, "status": s})[1]["ticket"]["status"] for s in ("In progress", "On hold", "Solved", "nonsense")],
                             ["in_progress", "pending", "resolved", "resolved"])
            # the helpdesk keeps Z9's number as its outside number
            mine = lannoc_tickets.create_ticket(self.d, {"title": "Made in Z9"}, actor="admin")["ticket"]
            res = send({"id": 88, "external_id": mine["id"], "status": "closed"}, Authorization="bearer syn-psa")[1]
            self.assertEqual((res["ticket"]["id"], res["ticket"]["external_id"], res["ticket"]["status"]), (mine["id"], "88", "closed"))
            self.assertEqual(send({"id": 99, "title": "Late", "status": "resolved"})[1]["ticket"]["status"], "resolved")
            self.assertEqual(send({"ticket_id": "TKT-GONE00", "status": "closed"}), (400, {"ok": False, "error": "Ticket not found"}))
            self.assertEqual(pushed, ["ticket.created"], "what the helpdesk sent went back to it")
            # the same new ticket five times at once
            ts = [threading.Thread(target=send, args=({"external_id": "E9", "title": "Once"},)) for _ in range(5)]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
        self.assertEqual(len([t for t in lannoc_enterprise_store._load_state(self.d)["tickets"] if t["external_id"] == "E9"]), 1)
        self.assertEqual(self.call("POST", url, {}, token=False, headers={"X-PSA-Secret": "v\u00e4"})[0], 401)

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

    def test_site_agent_report_reaches_the_browser(self) -> None:
        url, version = "/api/v38/agent/report", lambda: self.sm.load_topology()["meta"]["version"]
        self.assertEqual(self.call("POST", url, ["x"])[0], 200)
        body = {"site": "C", "hosts": [{"ip": "<img src=x>", "hostname": "bad"}, {"ip": "192.0.2.91", "hostname": "H" * 900}]}
        self.assertEqual(self.call("POST", url, body)[1]["added"], 1)
        self.assertEqual(len(self.nodes()["agent-c-192-0-2-91"]["label"]), 64)
        self.assertEqual(version(), 2)  # a browser keeps its own copy of the map until it goes up
        self.call("POST", url, body)
        self.assertEqual(version(), 2)  # nothing new
        self.call("POST", url, {"site": "C", "hosts": []})
        self.assertEqual(version(), 3)  # it went offline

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
        import lannoc_probe_hub as pn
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
