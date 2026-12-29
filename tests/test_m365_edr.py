"""What is read from Microsoft 365, SentinelOne, Huntress and Bitdefender, against made-up services on this computer."""
from __future__ import annotations

import base64
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from live_server import REAL_URLOPEN, LiveServerCase

import z9_edr_services as edr
import z9_m365_edr as hub
import z9_m365_reader as m365
from z9_common import KeyedError

I = "/api/v56/integrations/"
ALERT = {"id": "a1", "title": "Synthetic malware", "severity": "high", "createdDateTime": "2026-12-01T10:00:00Z", "alertWebUrl": "https://example.com/a1",
         "evidence": [{"@odata.type": "#microsoft.graph.security.userEvidence"}, {"@odata.type": "#microsoft.graph.security.deviceEvidence", "deviceDnsName": "syn-pc.example.com"}]}


class Service:
    """answers: {path: answer, (status, answer) or bytes}"""

    def __init__(self, case: unittest.TestCase, answers: dict[str, Any]) -> None:
        self.answers, self.asked = answers, []
        me = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                u = urlsplit(self.path)
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
                me.asked.append((u.path, {k: v[0] for k, v in parse_qs(u.query).items()}, dict(self.headers), body))
                got = me.answers.get(u.path, (404, {"error": {"message": "not made up"}}))
                status, out = got if isinstance(got, tuple) else (200, got)
                raw = out if isinstance(out, bytes) else json.dumps(out).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            do_POST = do_GET

            def log_message(self, *a: Any) -> None:
                pass
        srv = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{srv.server_port}"
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        case.addCleanup(srv.server_close)
        case.addCleanup(srv.shutdown)


def tenant(case: unittest.TestCase) -> Service:
    s = Service(case, {})
    g = "/v1.0/"
    s.answers = {
        "/syn-tenant/oauth2/v2.0/token": {"access_token": "syn-token"},
        g + "users/$count": b"\xef\xbb\xbf42",
        g + "reports/authenticationMethods/userRegistrationDetails": {"value": [{"userType": "member", "isMfaCapable": True, "isAdmin": True}, {"userType": "guest"}],
                                                                       "@odata.nextLink": s.url + g + "page2"},
        g + "page2": {"value": [{"userType": "member", "isMfaCapable": False, "isAdmin": True}, {"userType": "member", "isMfaCapable": False}], "@odata.nextLink": "https://example.com/elsewhere"},
        g + "subscribedSkus": {"value": [{"skuPartNumber": "SYN_E3", "consumedUnits": 7, "prepaidUnits": {"enabled": 10}, "capabilityStatus": "Enabled"},
                                         {"skuPartNumber": "SYN_OLD", "capabilityStatus": "Deleted"}]},
        g + "security/alerts_v2": {"value": [ALERT]},
    }
    for name, value in (("GRAPH", s.url + g), ("LOGIN", s.url + "/")):
        p = mock.patch.object(m365, name, value)
        p.start()
        case.addCleanup(p.stop)
    p = mock.patch("urllib.request.urlopen", REAL_URLOPEN)
    p.start()
    case.addCleanup(p.stop)
    return s


class ReaderTests(unittest.TestCase):
    def test_a_tenant(self) -> None:
        s = tenant(self)
        got = m365.read_tenant("syn-tenant", "app", "sec&ret")
        self.assertEqual((got["users"], got["two_factor"], got["refused"]), (42, {"users": 3, "without": 2, "admins_without": 1}, {}))
        self.assertEqual(got["licences"], [{"name": "SYN_E3", "used": 7, "bought": 10}])
        self.assertEqual([(a["id"], a["device"], a["severity"], a["url"]) for a in got["alerts"]], [("a1", "syn-pc.example.com", "high", "https://example.com/a1")])
        self.assertEqual(parse_qs(s.asked[0][3])["client_secret"], ["sec&ret"])
        self.assertEqual({a[2].get("Authorization") for a in s.asked[1:]}, {"Bearer syn-token"})
        count = next(a for a in s.asked if a[0].endswith("$count"))
        self.assertEqual((count[2]["Consistencylevel" if "Consistencylevel" in count[2] else "ConsistencyLevel"], count[1]["$filter"]), ("eventual", "accountEnabled eq true and userType eq 'Member'"))

    def test_a_missing_permission_does_not_hide_the_rest(self) -> None:
        s = tenant(self)
        s.answers["/v1.0/security/alerts_v2"] = (403, {"error": {"message": "Missing scope"}})
        got = m365.read_tenant("syn-tenant", "app", "s")
        self.assertEqual((got["users"], "alerts" in got, got["refused"]["alerts"]["error_params"]["detail"]), (42, False, "Missing scope"))
        for path in s.answers:
            if path.startswith("/v1.0/"):
                s.answers[path] = (403, {"error": {"message": "No"}})
        with self.assertRaises(KeyedError):
            m365.read_tenant("syn-tenant", "app", "s")
        s.answers["/syn-tenant/oauth2/v2.0/token"] = (401, {"error": "invalid_client", "error_description": "Wrong secret"})
        with self.assertRaisesRegex(KeyedError, "Wrong secret"):
            m365.read_tenant("syn-tenant", "app", "s")

    def test_sentinelone(self) -> None:
        s = Service(self, {"/web/api/v2.1/threats": {"data": [{"threatInfo": {"threatId": "7", "threatName": "syn.exe", "confidenceLevel": "malicious", "identifiedAt": "2026-12-01T10:00:00Z"},
                                                               "agentRealtimeInfo": {"agentComputerName": "SYN-PC"}}, {"threatInfo": None}]}})
        rows = edr.SERVICES["sentinelone"].read(s.url, "k")
        self.assertEqual(rows[0], {"id": "7", "title": "syn.exe", "severity": "high", "device": "SYN-PC", "at": "2026-12-01T10:00:00Z", "url": ""})
        self.assertEqual((s.asked[0][2]["Authorization"], s.asked[0][1]["incidentStatuses"]), ("ApiToken k", "unresolved,in_progress"))

    def test_huntress(self) -> None:
        s = Service(self, {"/v1/incident_reports": {"incident_reports": [{"id": 5, "subject": "CRITICAL - syn", "severity": "critical", "sent_at": "2026-12-01T10:00:00Z"}]}})
        self.assertEqual([(r["id"], r["severity"]) for r in edr.SERVICES["huntress"].read(s.url, "key:secret")], [("5", "critical")])
        self.assertEqual((base64.b64decode(s.asked[0][2]["Authorization"][6:]), s.asked[0][1]["status"]), (b"key:secret", "sent"))
        with self.assertRaises(KeyedError):
            edr.SERVICES["huntress"].read(s.url, "only-a-key")

    def test_bitdefender(self) -> None:
        path = "/api/v1.2/jsonrpc/incidents"
        s = Service(self, {path: {"result": {"items": [{"incidentId": "i1", "incidentNumber": 3, "incidentType": "incident", "priority": "medium", "created": "2026-12-01T10:00:00Z",
                                                        "incidentLink": "javascript:x", "details": {"detectionName": "Syn.Gen", "computerName": "SYN-PC"}},
                                                       {"incidentId": "i2", "incidentNumber": 4, "incidentType": "extendedIncident", "priority": "high"}]}}})
        rows = edr.SERVICES["bitdefender"].read(s.url + "/api", "k")
        self.assertEqual([(r["title"], r["severity"], r["url"]) for r in rows], [("Syn.Gen", "medium", ""), ("extendedIncident 4", "high", "")])
        self.assertEqual((base64.b64decode(s.asked[0][2]["Authorization"][6:]), json.loads(s.asked[0][3])["method"]), (b"k:", "getIncidentsList"))
        s.answers[path] = {"error": {"message": "Server error", "data": {"details": "No licence"}}}
        with self.assertRaisesRegex(KeyedError, "No licence"):
            edr.SERVICES["bitdefender"].read(s.url + "/api", "k")
        s.answers[path] = (401, {})
        with self.assertRaises(KeyedError):
            edr.SERVICES["bitdefender"].read(s.url + "/api", "k")
        s.answers[path] = b"<html>"
        with self.assertRaises(KeyedError):
            edr.SERVICES["bitdefender"].read(s.url + "/api", "k")


class HubTests(LiveServerCase):
    def setUp(self) -> None:
        for f in ("z9_phase27_ext.json", "cloud_security.json"):
            (self.d / f).unlink(missing_ok=True)
        self.alerts: list = []
        self.rows = [{"id": "1", "title": "old", "severity": "high", "device": "", "at": "", "url": ""}]
        p = mock.patch.object(edr, "open_alerts", side_effect=lambda *a: list(self.rows))
        self.read = p.start()
        self.addCleanup(p.stop)

    def save(self, **more: Any) -> tuple[int, dict]:
        return self.call("POST", I + "edr/save", {"vendor": "huntress", "api_key": "k:syn-secret", **more})

    def service(self) -> dict:
        return self.call("GET", I + "summary")[1]["edr_connectors"][0]

    def test_only_new_and_serious_alerts_are_news(self) -> None:
        self.assertEqual(self.save()[0], 200)
        note = lambda *a: self.alerts.append(a[1])
        self.assertEqual((hub.read_due(self.d, note), self.alerts), (1, []), "what was open before is no news")
        self.assertEqual(hub.read_due(self.d, note), 0, "not due again within the hour")
        self.rows += [{**self.rows[0], "id": "2", "severity": "critical"}, {**self.rows[0], "id": "3", "severity": "low"}]
        hub.read_now(self.d, notify_fn=note)
        hub.read_now(self.d, notify_fn=note)
        self.assertEqual(self.alerts, ["edr:huntress:2"])
        self.assertEqual(len(self.service()["reading"]["alerts"]), 3)

    def test_an_error_is_shown_beside_the_last_reading(self) -> None:
        self.save()
        self.assertEqual(self.call("POST", I + "read", {"key": "edr:huntress"})[1]["reading"]["error"], None)
        self.read.side_effect = KeyedError("commonWrFailed", "Huntress did not answer: x", {"vendor": "Huntress", "detail": "x"})
        got = self.call("POST", I + "read", {"key": "edr:huntress"})[1]["reading"]
        self.assertEqual((got["error"]["error_key"], len(got["alerts"])), ("commonWrFailed", 1))
        self.assertEqual(self.call("POST", I + "read", {"key": "edr:sentinelone"})[1]["error_key"], "m365ErrNotSet")

    def test_settings(self) -> None:
        self.assertEqual(self.save()[1]["connector"]["api_url"], "https://api.huntress.io")
        self.assertNotIn("syn-secret", json.dumps(self.service()))
        self.assertEqual(self.save(api_key="", api_url="https://example.com")[1]["error_key"], "errSecretNewAddress", "a key goes only where it was meant to go")
        self.assertEqual(self.save(api_url="http://api.huntress.io")[1]["error_key"], "m365ErrUrl")
        self.assertEqual(self.call("POST", I + "edr/save", {"vendor": "sentinelone", "api_key": "k"})[1]["error_key"], "m365ErrUrl")
        self.assertEqual(self.save(remove=True)[0], 200)
        self.assertEqual(self.call("GET", I + "summary")[1]["edr_connectors"], [])
        self.assertEqual(self.call("POST", I + "read", {"key": "edr:huntress"}, token=False)[0], 401)

    def test_a_tenant_is_read_and_removed(self) -> None:
        body = {"customer_id": "syn-a", "tenant_id": "t1", "client_id": "app", "client_secret": "syn-secret"}
        self.assertEqual(self.call("POST", I + "m365/save", body)[0], 200)
        with mock.patch.object(m365, "read_tenant", return_value={"users": 4, "refused": {}, "alerts": []}) as read:
            self.assertEqual(self.call("POST", I + "read", {"key": "m365:syn-a"})[1]["reading"]["users"], 4)
        self.assertEqual(read.call_args.args, ("t1", "app", "syn-secret"))
        self.call("POST", I + "m365/save", {**body, "tenant_id": "t2", "client_secret": "__KEEP__"})
        self.assertIsNone(self.call("GET", I + "summary")[1]["m365_tenants"][0]["reading"], "of another tenant")
        self.call("POST", I + "m365/save", {"customer_id": "syn-a", "remove": True})
        self.assertEqual(self.call("GET", I + "summary")[1]["m365_tenants"], [])


if __name__ == "__main__":
    unittest.main()
