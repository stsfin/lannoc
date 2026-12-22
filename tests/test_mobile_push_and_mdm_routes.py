"""Mobile push (ntfy, Gotify) and the MDM connectors (Intune, Workspace ONE) against faked servers."""
from __future__ import annotations

import io
import json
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
        return mock.patch.object(urllib.request, "urlopen", self)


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
        with mock.patch.object(urllib.request, "urlopen", side_effect=OSError("synthetic: refused")):
            st, res = self.call("POST", V + "mobile-push/test")
        self.assertEqual((st, bool(res.get("error_key"))), (400, True), res)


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
        with mock.patch.object(urllib.request, "urlopen", side_effect=OSError("synthetic: offline")):
            for p in ("intune", "workspace_one"):
                st, res = self.call("POST", V + "mdm/sync", {"provider": p})
                self.assertEqual((st, bool(res.get("error_key"))), (400, True), res)
        (self.d / "mdm_connectors.json").unlink()
        for p in ("intune", "workspace_one"):
            st, res = self.call("POST", V + "mdm/sync", {"provider": p})
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), res)


if __name__ == "__main__":
    unittest.main()
