"""What an alert starts: the Alert Routing channel and helpdesk tickets."""
from __future__ import annotations

import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_alert_followup as af
import lannoc_branding_psa as psa
from http_recorder import Recorder


class AlertFollowUpTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_followup_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.rec = Recorder(lambda m, p, b: (201, {"ticket": {"id": 77}}) if p.startswith("/api/v2/tickets") else (200, {}))
        self.addCleanup(self.rec.close)
        af._LAST_SENT.clear()
        self.saved = {"alertRouting": {"enabled": True, "preset": "generic", "url": self.rec.url + "/hook"},
                      "v48Ticketing": {"enabled": True, "provider": "zendesk", "baseUrl": self.rec.url, "email": "a@example.test", "apiToken": "t"}}
        self.log: list[str] = []

    def go(self, kind: str, node: str = "nas", **kw) -> dict:
        return af.follow_up(self.d, self.saved, kind, node, "NAS", f"{kind} text", self.log.append, **kw)

    def paths(self) -> list[tuple[str, str]]:
        return [(m, p) for m, p, _, _ in self.rec.calls]

    def test_outage_and_recovery(self) -> None:
        self.assertEqual(self.go("critical_offline"), {"routed": True, "ticket": True}, self.log)
        self.assertEqual(self.go("critical_offline"), {"routed": False, "ticket": True}, "within the pause: no second message")
        t, = psa.list_psa_tickets(self.d)
        self.assertEqual((t["hitCount"], t["remoteId"], t["remoteBase"], t["source"]), (2, "77", self.rec.url, "outage"))
        node = {"id": "nas", "online": False}
        self.assertEqual(af.resolve_recovered(self.d, self.saved, {"nodes": [node]}), 0)
        node.update(online=True, services=[{"port": 443, "ok": False}])
        self.assertEqual(af.resolve_recovered(self.d, self.saved, {"nodes": [node]}), 0, "a service is still down")
        node["services"][0]["ok"] = True
        self.assertEqual(af.resolve_recovered(self.d, self.saved, {"nodes": [node]}), 1)
        self.assertEqual(self.paths()[-1], ("PUT", "/api/v2/tickets/77.json"))
        self.assertEqual((psa.list_psa_tickets(self.d)[0]["status"], af.resolve_recovered(self.d, self.saved, {"nodes": [node]})), ("resolved", 0))

    def test_switches(self) -> None:
        self.saved["alertRouting"]["events"] = {"outage": False, "unknownMac": True, "sslExpiry": False, "drift": False}
        self.saved["v48Ticketing"]["autoCreateOnOutage"] = False
        self.assertEqual(self.go("wan_down", "wan"), {"routed": False, "ticket": False})
        self.assertEqual(self.go("tls_expiring"), {"routed": False, "ticket": False})
        self.assertEqual(self.go("new_mac"), {"routed": True, "ticket": False})
        self.assertEqual(self.go("roam"), {"routed": False, "ticket": False})
        self.assertFalse(af.wants(self.saved, "drift"))
        self.saved["v48Ticketing"]["autoCreateOnOutage"] = True
        self.assertFalse(self.go("critical_offline", tickets_on=False)["ticket"])
        self.assertEqual(self.go("critical_offline")["ticket"], True)
        self.saved["v48Ticketing"]["autoResolveOnRecovery"] = False
        self.assertEqual(af.resolve_recovered(self.d, self.saved, {"nodes": [{"id": "nas", "online": True}]}), 0)

    def test_a_dead_channel_is_logged_and_tried_again(self) -> None:
        with mock.patch.object(af, "send_routed_alert", side_effect=OSError("https://secret.example.test")):
            self.assertFalse(self.go("new_mac")["routed"])
        self.assertTrue(self.log and "secret" not in self.log[0], self.log)
        self.assertTrue(self.go("new_mac")["routed"])

    def test_the_server_calls_it_even_when_the_main_alerts_are_off(self) -> None:
        import serve_map as sm
        with mock.patch.object(sm, "_saved_settings", lambda: self.saved), mock.patch.object(sm, "DATA_DIR", self.d), \
                mock.patch.object(sm, "_orig_alerts_notify"), mock.patch.object(sm._modules_cfg, "is_module_enabled", lambda d, k: True):
            started = []
            real = af.start
            with mock.patch.object(sm._alert_followup, "start", side_effect=lambda *a: started.append(real(*a))):
                sm._alerts.notify("wan_down", "wan", "Internet", "Internet is down", "2026-01-01T00:00:00Z")
            started[0].join(10)
        self.assertEqual([p for _, p in self.paths()], ["/hook", "/api/v2/tickets.json"])


if __name__ == "__main__":
    unittest.main()
