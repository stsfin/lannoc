"""Tests for scheduled DNSBL blocklist checks and listed-target alerting."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "security", "automation", "map"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lannoc_dnsbl_audit as dnsbl  # noqa: E402


class TestDnsblScheduleAndAlerting(unittest.TestCase):
    def test_config_round_trip_schedule_and_alert_flag(self):
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            res = dnsbl.save_dnsbl_audit_config(
                dd,
                {"domains": ["mail.example.com"], "schedule_hours": 6, "alert_on_listed": True},
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["config"]["schedule_hours"], 6)
            self.assertTrue(res["config"]["alert_on_listed"])

            # Clamped bounds and toggling off
            res2 = dnsbl.save_dnsbl_audit_config(dd, {"schedule_hours": 999, "alert_on_listed": False})
            self.assertEqual(res2["config"]["schedule_hours"], 168)
            self.assertFalse(res2["config"]["alert_on_listed"])

    def test_scheduled_run_fires_alert_once_per_24h_and_respects_interval(self):
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            dnsbl.save_dnsbl_audit_config(
                dd,
                {"domains": ["mail.example.com"], "schedule_hours": 6, "alert_on_listed": True},
            )
            alerts_sent: list[tuple] = []

            def _fake_notify(kind, node_id, label, detail):
                alerts_sent.append((kind, node_id, label, detail))
                return True

            with mock.patch.object(dnsbl, "mail_servers", return_value=[]), \
                 mock.patch("socket.gethostbyname", return_value="198.51.100.10"), \
                 mock.patch.object(dnsbl, "lookup_dnsbl", side_effect=lambda ip, z: (z == "zen.spamhaus.org", "127.0.0.2" if z == "zen.spamhaus.org" else "")), \
                 mock.patch("lannoc_net_intel.check_public_net_intel", return_value={"ipv4": "", "asn": ""}):
                # First scheduled tick: never checked before -> runs and alerts
                out1 = dnsbl.maybe_run_scheduled_dnsbl_audit(dd, notify_fn=_fake_notify)
                self.assertIsNotNone(out1)
                self.assertEqual(out1["total_listed"], 1)
                self.assertTrue(out1["alerted"])
                self.assertEqual(len(alerts_sent), 1)
                self.assertEqual(alerts_sent[0][0], "dnsbl_listed")
                self.assertIn("zen.spamhaus.org", alerts_sent[0][3])

                # 1 hour later (< 6h schedule): skipped
                out2 = dnsbl.maybe_run_scheduled_dnsbl_audit(dd, notify_fn=_fake_notify, now_epoch=time.time() + 3600)
                self.assertIsNone(out2)

                # 7 hours later (>= 6h schedule): runs again, same hit within 24h -> deduplicated (no spam)
                out3 = dnsbl.maybe_run_scheduled_dnsbl_audit(dd, notify_fn=_fake_notify, now_epoch=time.time() + 7 * 3600)
                self.assertIsNotNone(out3)
                self.assertFalse(out3["alerted"])
                self.assertEqual(len(alerts_sent), 1)

    def test_alert_not_sent_when_alert_on_listed_disabled(self):
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            dnsbl.save_dnsbl_audit_config(
                dd,
                {"domains": ["mail.example.com"], "schedule_hours": 1, "alert_on_listed": False},
            )
            alerts_sent: list[tuple] = []
            with mock.patch.object(dnsbl, "mail_servers", return_value=[]), \
                 mock.patch("socket.gethostbyname", return_value="198.51.100.10"), \
                 mock.patch.object(dnsbl, "lookup_dnsbl", return_value=(True, "127.0.0.2")), \
                 mock.patch("lannoc_net_intel.check_public_net_intel", return_value={"ipv4": "", "asn": ""}):
                out = dnsbl.maybe_run_scheduled_dnsbl_audit(dd, notify_fn=lambda *a: alerts_sent.append(a) or True)
                self.assertIsNotNone(out)
                self.assertEqual(out["total_listed"], 1)
                self.assertFalse(out["alerted"])
                self.assertEqual(alerts_sent, [])

    def _alert(self, results, state, **kw):
        out = dnsbl._maybe_send_listed_alert([{"target": t, "resolved_ip": "198.51.100.10", "listed": bool(z), "listed_zones": z} for t, z in results], state, alert_on_listed=True, **kw)
        return out["alerted"], out

    def test_what_was_told_is_not_told_again_the_same_day(self):
        notify = mock.Mock(return_value=True)
        first, st = self._alert([("a.example", ["z1", "z2"])], {}, notify_fn=notify)
        fewer, st = self._alert([("a.example", ["z1"])], st, notify_fn=notify)  # z2 did not answer
        back, st = self._alert([("a.example", ["z1", "z2"])], st, notify_fn=notify)
        clean, st = self._alert([("a.example", [])], st, notify_fn=notify)
        more, st = self._alert([("a.example", ["z1", "z3"])], st, notify_fn=notify)
        self.assertEqual((first, fewer, back, clean, more), (True, False, False, False, True))
        st["alerted_at"] = "2026-01-01T00:00:00+00:00"
        self.assertTrue(self._alert([("a.example", ["z1"])], st, notify_fn=notify)[0], "still listed the next day")
        for odd in ({"alerted_hits": "x"}, {"alerted_hits": ["a.example z1"], "alerted_at": "2999-01-01T00:00:00+00:00"}):
            self.assertTrue(self._alert([("a.example", ["z1"])], odd, notify_fn=notify)[0])

    def test_with_the_alerts_of_the_server(self):
        """The server's own notify says whether the alert goes out, so that the next check knows it was told."""
        import serve_map as sm
        with mock.patch.object(sm, "_orig_alerts_notify", return_value=True) as sent, mock.patch.object(sm, "is_in_maintenance", return_value=False), \
                mock.patch.object(sm, "load_topology", return_value={}):
            done, st = self._alert([("a.example", ["z1"])], {}, notify_fn=sm._alerts.notify)
            again, _ = self._alert([("a.example", ["z1"])], st, notify_fn=sm._alerts.notify)
            self.assertEqual((done, again, sent.call_count), (True, False, 1))
            sent.return_value = False  # alerts are switched off: tell it when they are on again
            self.assertFalse(self._alert([("a.example", ["z1"])], {}, notify_fn=sm._alerts.notify)[0])

    def test_an_alert_that_waits_counts_as_told(self):
        import lannoc_alert_routing as routing
        settings, log = {"alertRouting": {"enabled": True, "url": "https://routing.example.test/secret"}}, []
        self.addCleanup(routing.configure_retry_queue, None, settings_getter=lambda: {})
        routing.configure_retry_queue(None, settings_getter=lambda: settings)
        with mock.patch("urllib.request.urlopen", side_effect=OSError("https://routing.example.test/secret")):
            self.assertTrue(self._alert([("a.example", ["z1"])], {}, settings=settings, log=log.append)[0])
        self.assertNotIn("secret", " ".join(log))

    def test_a_check_that_fails_is_not_repeated_every_minute(self):
        stop = threading.Event()
        with mock.patch.object(dnsbl, "maybe_run_scheduled_dnsbl_audit", side_effect=ValueError("nothing to check")) as run:
            mine = pathlib.Path("only-this-test")  # the server of another test can still run its own scheduler
            t = dnsbl.start_dnsbl_scheduler(mine, stop, poll_seconds=0.01)
            time.sleep(0.3)
            stop.set()
            t.join(5)
        self.assertEqual([c.args[0] for c in run.call_args_list].count(mine), 1)


if __name__ == "__main__":
    unittest.main()
