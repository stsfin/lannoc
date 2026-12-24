"""Mobile push (ntfy, Gotify) and the MDM connectors (Intune, Workspace ONE) against faked servers."""
from __future__ import annotations

import contextlib
import http.server
import io
import json
import threading
import time
import unittest
import urllib.request
from email.header import decode_header
from unittest import mock

from live_server import LiveServerCase

V = "/api/v60/"


class FakeNet:
    """Answers urlopen from a function and keeps what was asked."""

    def __init__(self, answer) -> None:
        self.answer, self.asked = answer, []

    def __call__(self, req: urllib.request.Request, timeout: float = 0) -> io.BytesIO:
        for k, v in req.header_items():
            v.encode("latin-1")  # as http.client does
        self.asked.append(req)
        return io.BytesIO(json.dumps(self.answer(req.full_url)).encode())

    def on(self):
        return outgoing(self)


def outgoing(answer):
    """Every way out of these two modules goes to answer(request, timeout=…)."""
    stack = contextlib.ExitStack()
    for target in ("urllib.request.urlopen", "lannoc_mobile_push.open_url", "lannoc_mdm_connectors.open_url"):
        stack.enter_context(mock.patch(target, answer, create=True))
    return stack


def offline(*_a, **_k):
    raise OSError("synthetic: refused")


class MobilePushTests(LiveServerCase):
    def setUp(self) -> None:
        (self.d / "mobile_push_v60.json").unlink(missing_ok=True)

    def test_nothing_is_sent_before_setup(self) -> None:
        st, res = self.call("POST", V + "mobile-push/test")
        self.assertEqual((st, bool(res.get("error_key"))), (400, True), res)

    def test_both_services_get_the_message(self) -> None:
        st, res = self.call("POST", V + "mobile-push/config", {"ntfy_url": "https://ntfy.example", "ntfy_topic": "syn", "ntfy_token": "syn-n",
                                                              "gotify_url": "https://gotify.example/", "gotify_token": "syn-g"})
        self.assertEqual((st, res["config"]["ntfy_has_token"], res["config"]["gotify_has_token"]), (200, True, True))
        self.assertNotIn("syn-g", json.dumps(self.call("GET", V + "mobile-push/config")[1]))
        net = FakeNet(lambda url: {})
        with net.on():
            st, res = self.call("POST", V + "mobile-push/test", {"title": "Hälytys 警报", "message": "Ä"})
        self.assertEqual((st, res["sent"]), (200, ["ntfy", "gotify"]), res)
        ntfy, gotify = net.asked
        self.assertEqual((ntfy.full_url, ntfy.data.decode(), ntfy.get_header("Authorization")), ("https://ntfy.example/syn", "Ä", "Bearer syn-n"))
        raw, enc = decode_header(ntfy.get_header("Title"))[0]
        self.assertEqual(raw.decode(enc or "utf-8"), "Hälytys 警报")
        self.assertNotIn("syn-g", gotify.full_url, "addresses end up in proxy logs")
        self.assertEqual(json.loads(gotify.data)["title"], "Hälytys 警报")

    def test_the_test_message_carries_the_right_name(self) -> None:
        self.call("POST", V + "mobile-push/config", {"ntfy_topic": "syn"})
        net = FakeNet(lambda url: {})
        with net.on():
            self.call("POST", V + "mobile-push/test")
        self.assertIn("Z9 Control Center", net.asked[0].get_header("Title"))

    def test_a_failure_is_reported(self) -> None:
        self.call("POST", V + "mobile-push/config", {"ntfy_topic": "syn"})
        with outgoing(offline):
            st, res = self.call("POST", V + "mobile-push/test")
        self.assertEqual((st, bool(res.get("error_key"))), (400, True), res)

    def test_the_token_stays_with_the_server_it_was_entered_for(self) -> None:
        self.call("POST", V + "mobile-push/config", {"ntfy_url": "https://ntfy.example", "ntfy_topic": "syn", "ntfy_token": "syn-n",
                                                     "gotify_url": "https://gotify.example", "gotify_token": "syn-g"})
        for body in ({"ntfy_url": "https://elsewhere.example", "ntfy_token": "__KEEP__"}, {"ntfy_url": "https://elsewhere.example"},
                     {"gotify_url": "https://elsewhere.example", "gotify_token": "__KEEP__"}):
            st, res = self.call("POST", V + "mobile-push/config", body)
            self.assertEqual((st, res.get("error_key")), (400, "errSecretNewAddress"), res)
        self.assertEqual(self.call("POST", V + "mobile-push/config", {"ntfy_url": "https://elsewhere.example", "ntfy_token": "syn-new"})[0], 200)

    def test_a_redirect_does_not_get_the_token(self) -> None:
        got = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self.send_response(302)
                self.send_header("Location", "/elsewhere")
                self.end_headers()

            def do_GET(self) -> None:
                got.append(self.headers.get("Authorization"))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *_a) -> None:
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.call("POST", V + "mobile-push/config", {"ntfy_url": f"http://127.0.0.1:{srv.server_port}", "ntfy_topic": "syn", "ntfy_token": "syn-n"})
        self.assertEqual((self.call("POST", V + "mobile-push/test")[0], got), (400, []))

    def test_one_of_two_failing_is_said(self) -> None:
        self.call("POST", V + "mobile-push/config", {"ntfy_topic": "syn", "gotify_url": "https://gotify.example", "gotify_token": "syn-g"})

        def answer(req, timeout=0):
            if "gotify" in req.full_url:
                raise OSError("synthetic: refused")
            return io.BytesIO(b"{}")
        with outgoing(answer):
            st, res = self.call("POST", V + "mobile-push/test")
        self.assertEqual((st, res["sent"], len(res["errors"])), (200, ["ntfy"], 1))

    def test_the_topic_is_for_administrators(self) -> None:
        # On ntfy.sh whoever knows the topic reads the messages.
        self.call("POST", V + "mobile-push/config", {"ntfy_topic": "syn-secret-topic"})
        with mock.patch.dict(self.sm._security_settings, {"requireLogin": False}):
            self.assertNotIn("syn-secret-topic", json.dumps(self.call("GET", V + "mobile-push/config", token=False)[1]))

    def test_only_web_addresses(self) -> None:
        self.assertEqual(self.call("POST", V + "mobile-push/config", {"ntfy_url": "file:///etc"})[0], 400)


class MdmTests(LiveServerCase):
    def setUp(self) -> None:
        for f in ("mdm_connectors.json", "mdm_devices.json"):
            (self.d / f).unlink(missing_ok=True)
        self.call("POST", V + "mdm/config", {"intune_tenant_id": "syn-t", "intune_client_id": "syn-c", "intune_client_secret": "syn-s",
                                             "ws1_api_url": "https://ws1.example", "ws1_tenant_code": "syn-w", "ws1_client_secret": "syn-o"})

    def sync(self, provider: str, answer) -> tuple[int, dict]:
        net = FakeNet(answer)
        with net.on():
            out = self.call("POST", V + "mdm/sync", {"provider": provider})
        self.asked = net.asked
        return out

    @staticmethod
    def graph(pages: list[list[dict]]):
        nxt = "https://graph.microsoft.com/v1.0/deviceManagement/managedDevices?page="

        def answer(url: str) -> dict:
            if "login.microsoftonline.com" in url:
                return {"access_token": "syn-token"}
            i = int(url[len(nxt):]) if url.startswith(nxt) else 0
            return {"value": pages[i], **({"@odata.nextLink": nxt + str(i + 1)} if i + 1 < len(pages) else {})}
        return answer

    def test_the_secrets_are_never_sent_back(self) -> None:
        res = self.call("GET", V + "mdm/devices")[1]
        self.assertEqual((res["config"]["intune_has_secret"], res["count"]), (True, 0))
        self.assertNotIn("syn-s", json.dumps(res))

    def test_every_page_of_intune_is_read(self) -> None:
        st, res = self.sync("intune", self.graph([[{"id": "1", "deviceName": "SYN-1", "serialNumber": "s1", "isEncrypted": True}], [{"id": "2", "deviceName": "SYN-2"}]]))
        self.assertEqual((st, res["synced"]), (200, 2), res)
        d = {x["name"]: x for x in self.call("GET", V + "mdm/devices")[1]["devices"]}
        self.assertEqual((d["SYN-1"]["serial"], d["SYN-1"]["encrypted"]), ("S1", True))
        self.assertEqual((d["SYN-2"]["encrypted"], d["SYN-2"]["last_sync"]), (None, ""), "what the MDM did not say stays unknown")

    def test_the_token_stays_with_microsoft(self) -> None:
        def answer(url: str) -> dict:
            return {"access_token": "syn-token"} if "login." in url else {"value": [], "@odata.nextLink": "https://elsewhere.example/x"}
        self.sync("intune", answer)
        self.assertNotIn("elsewhere", " ".join(r.full_url for r in self.asked))

    def test_a_removed_device_leaves_the_list(self) -> None:
        self.sync("intune", self.graph([[{"id": "1", "deviceName": "SYN-1"}, {"id": "2", "deviceName": "SYN-2"}]]))
        self.sync("workspace_one", lambda url: {"Devices": [{"Id": {"Value": 7}, "DeviceFriendlyName": "SYN-W"}], "Total": 1})
        self.sync("intune", self.graph([[{"id": "2", "deviceName": "SYN-2"}]]))
        self.assertEqual({x["name"] for x in self.call("GET", V + "mdm/devices")[1]["devices"]}, {"SYN-2", "SYN-W"})

    def test_every_page_of_workspace_one_is_read(self) -> None:
        def answer(url: str) -> dict:
            page = 1 if "page=1" in url else 0
            return {"Devices": [{"Id": {"Value": page * 500 + i}, "DeviceFriendlyName": f"W{page}-{i}"} for i in range(500 if page == 0 else 3)], "Total": 503}
        self.assertEqual(self.sync("workspace_one", answer)[1]["synced"], 503)

    def test_refusals_can_be_translated(self) -> None:
        with outgoing(offline):
            for p in ("intune", "workspace_one"):
                st, res = self.call("POST", V + "mdm/sync", {"provider": p})
                self.assertEqual((st, bool(res.get("error_key"))), (400, True), res)
        (self.d / "mdm_connectors.json").unlink()
        for p in ("intune", "workspace_one"):
            st, res = self.call("POST", V + "mdm/sync", {"provider": p})
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), res)

    def test_the_secret_stays_with_the_address_it_was_entered_for(self) -> None:
        st, res = self.call("POST", V + "mdm/config", {"ws1_api_url": "https://elsewhere.example", "ws1_client_secret": "__KEEP__"})
        self.assertEqual((st, res.get("error_key")), (400, "errSecretNewAddress"), res)
        self.assertEqual(self.call("POST", V + "mdm/config", {"ws1_api_url": "https://elsewhere.example", "ws1_client_secret": "syn-new"})[0], 200)
        self.assertEqual(self.call("POST", V + "mdm/config", {"ws1_api_url": "ftp://elsewhere.example", "ws1_client_secret": "syn-new"})[0], 400)

    def test_workspace_one_signs_in_with_a_client(self) -> None:
        self.call("POST", V + "mdm/config", {"ws1_client_id": "syn-client", "ws1_token_url": "https://auth.example/connect/token", "ws1_client_secret": "syn-o"})
        st, res = self.sync("workspace_one", lambda url: {"access_token": "syn-fresh"} if "auth.example" in url else {"Devices": [{"Id": {"Value": 1}}], "Total": 1})
        self.assertEqual((st, res.get("synced")), (200, 1), res)
        first, second = self.asked[0], self.asked[-1]
        self.assertIn(b"grant_type=client_credentials", first.data)
        self.assertEqual(second.get_header("Authorization"), "Bearer syn-fresh")

    def test_a_connector_that_is_on_syncs_by_itself(self) -> None:
        import lannoc_mdm_connectors as mdm
        net = FakeNet(self.graph([[{"id": "1", "deviceName": "SYN-1"}]]))
        with net.on():
            self.assertEqual(mdm.sync_due_connectors(self.d), 0, "both are off")
            self.call("POST", V + "mdm/config", {"intune_enabled": True})
            self.assertEqual(mdm.sync_due_connectors(self.d), 1)
            self.assertEqual(mdm.sync_due_connectors(self.d), 0, "not again within six hours")
            self.assertEqual(mdm.sync_due_connectors(self.d, now=time.time() + 7 * 3600), 1)
        res = self.call("GET", V + "mdm/devices")[1]
        self.assertEqual((res["count"], bool(res["state"]["intune"]["synced_at"]), res["state"]["intune"].get("error")), (1, True, None))

    def test_a_failed_sync_is_remembered_and_keeps_the_devices(self) -> None:
        self.sync("intune", self.graph([[{"id": "1", "deviceName": "SYN-1"}]]))
        with outgoing(offline):
            self.call("POST", V + "mdm/sync", {"provider": "intune"})
        res = self.call("GET", V + "mdm/devices")[1]
        self.assertEqual((res["count"], bool(res["state"]["intune"]["error"]["error_key"]), bool(res["state"]["intune"]["synced_at"])), (1, True, True))

    def test_a_disconnected_mdm_leaves_no_devices(self) -> None:
        self.sync("intune", self.graph([[{"id": "1", "deviceName": "SYN-1"}]]))
        self.call("POST", V + "mdm/config", {"intune_tenant_id": ""})
        self.assertEqual(self.call("GET", V + "mdm/devices")[1]["count"], 0, "they are billed")

    def test_a_role_limited_to_customers_sees_no_mdm_devices(self) -> None:
        import lannoc_rmm_agent as rmm
        rmm.save_user_group(self.d, {"id": "ugrp_syn_mdm_a", "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True}})
        self.sync("intune", self.graph([[{"id": "1", "deviceName": "SYN-1", "userPrincipalName": "ann@b.example"}]]))
        raw = self.raw("GET", V + "mdm/devices", headers={"X-LanMap-Rmm-Group": "ugrp_syn_mdm_a"})[1]
        self.assertNotIn("ann@b.example", raw.decode())

    def test_an_unknown_provider_is_refused(self) -> None:
        st, res = self.call("POST", V + "mdm/sync", {"provider": "jamf"})
        self.assertEqual((st, bool(res.get("error_key")), self.call("POST", V + "mdm/config", {"intune_enabled": "false"})[1].get("config", {}).get("intune_enabled")),
                         (400, True, False), res)


if __name__ == "__main__":
    unittest.main()
