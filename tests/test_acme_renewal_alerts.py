"""Synthetic tests for ACME renewal failure and recovery alerts."""
from __future__ import annotations

import _paths  # noqa: F401
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import lannoc_alert_followup as af
import lannoc_dns_certificates as certs
import lannoc_dns_control as dc


class TestAcmeRenewalAlerts(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="z9_acme_alert_")
        self.d = Path(self._tmp.name)
        dc.save_provider(self.d, {
            "id": "cf_a",
            "name": "Cloudflare",
            "type": "CLOUDFLAREAPI",
            "creds": {"apitoken": "cf_secret_token_for_alert_test"},
        })
        saved = certs.save_acme_cert(self.d, {
            "provider_id": "cf_a",
            "email": "ops@example.com",
            "domains": ["app.example.com", "*.app.example.com"],
            "accept_tos": True,
        })
        self.assertTrue(saved["ok"], saved)
        self.cid = saved["cert"]["id"]

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _issued_before(self) -> None:
        """Only a certificate that was issued here once is renewed automatically."""
        st = certs._load_state(self.d)
        st["acme_certs"][self.cid]["last_renewed_at"] = "2020-01-01T00:00:00+00:00"
        certs._save_state(self.d, st)

    def _alert_of_due_run(self) -> str:
        alerts: list[tuple] = []
        certs.run_due_renewals(self.d, notify_fn=lambda *a: alerts.append(a))
        self.assertEqual([a[0] for a in alerts], ["acme_renew_failed"])
        return alerts[0][3]

    def test_a_missing_program_or_provider_is_told_too(self) -> None:
        self._issued_before()
        with mock.patch.object(certs, "_find_binary", return_value=""):
            self.assertIn("lego is not installed", self._alert_of_due_run())
        st = certs._load_state(self.d)
        st["providers"].clear()
        certs._save_state(self.d, st)
        with mock.patch.object(certs, "_find_binary", return_value="/usr/bin/lego"):
            self.assertIn("no longer exists", self._alert_of_due_run())

    def test_a_timeout_is_told_with_its_reason(self) -> None:
        self._issued_before()

        def fake_lego_hangs(argv, **kw):
            if "--help" in argv:
                return subprocess.CompletedProcess(argv, 0, stdout="  run\n  renew\n", stderr="")
            raise subprocess.TimeoutExpired(argv, kw["timeout"])

        with mock.patch.object(certs, "_find_binary", return_value="/usr/bin/lego"), \
             mock.patch.object(certs.subprocess, "run", side_effect=fake_lego_hangs):
            text = self._alert_of_due_run()
        self.assertIn("no answer after 180 seconds", text)
        self.assertNotIn("--dns", text)

    def test_the_button_reaches_the_alert_sender(self) -> None:
        sent = object()
        req = mock.Mock(data_dir=self.d)
        req.body.return_value = {"id": self.cid}
        req.require_step_up.return_value = (True, None)
        req.alert_callback.return_value = sent
        with mock.patch.object(certs, "run_acme_renew", return_value={"ok": True}) as run:
            certs.route_acme_renew(req)
        self.assertIs(run.call_args.kwargs["notify_fn"], sent)

    def test_failure_alert_includes_reason_and_days_left_then_recovery_alert_fires(self) -> None:
        alerts: list[tuple] = []
        now = time.time()
        have_12d = {
            "domains": ["*.app.example.com", "app.example.com"],
            "from": now - 78 * 86400,
            "to": now + 12 * 86400 + 3600,
            "staging": False,
        }

        def fake_lego_fail(argv, **kw):
            if "--help" in argv:
                return subprocess.CompletedProcess(argv, 0, stdout="  run\n  renew\n", stderr="")
            return subprocess.CompletedProcess(argv, 1, stdout="", stderr="DNS propagation timeout for _acme-challenge.app.example.com")

        def fake_lego_ok(argv, **kw):
            if "--help" in argv:
                return subprocess.CompletedProcess(argv, 0, stdout="  run\n  renew\n", stderr="")
            return subprocess.CompletedProcess(argv, 0, stdout="certificate renewed", stderr="")

        with mock.patch.object(certs, "_find_binary", return_value="/usr/bin/lego"), \
             mock.patch.object(certs, "_issued", return_value=have_12d), \
             mock.patch.object(certs.subprocess, "run", side_effect=fake_lego_fail):
            pressed = certs.run_acme_renew(self.d, self.cid, notify_fn=lambda *a: alerts.append(a))
            self.assertFalse(pressed["ok"])
            self.assertEqual(alerts, [])  # whoever pressed the button sees the error on the page
            self._issued_before()
            res_fail = certs.run_due_renewals(self.d, notify_fn=lambda *a: alerts.append(a))[0]

        self.assertFalse(res_fail["ok"])
        self.assertEqual(len(alerts), 1)
        kind, nid, label, detail = alerts[0]
        self.assertEqual(kind, "acme_renew_failed")
        self.assertIn(self.cid, nid)
        self.assertIn("app.example.com", label)
        self.assertIn("12 day(s) remaining", detail)
        self.assertIn("DNS propagation timeout", detail)
        self.assertNotIn("cf_secret_token_for_alert_test", detail)

        # Now renewal succeeds -> recovery alert fires
        have_89d = dict(have_12d, from_=now, to=now + 89 * 86400 + 3600)
        with mock.patch.object(certs, "_find_binary", return_value="/usr/bin/lego"), \
             mock.patch.object(certs, "_issued", return_value=have_89d), \
             mock.patch.object(certs.subprocess, "run", side_effect=fake_lego_ok):
            res_ok = certs.run_acme_renew(self.d, self.cid, notify_fn=lambda *a: alerts.append(a))

        self.assertTrue(res_ok["ok"], res_ok)
        self.assertEqual(len(alerts), 2)
        self.assertEqual(alerts[1][0], "acme_renew_recovered")
        self.assertIn("89 day(s) remaining", alerts[1][3])

        # Subsequent normal success does NOT fire another recovery alert
        with mock.patch.object(certs, "_find_binary", return_value="/usr/bin/lego"), \
             mock.patch.object(certs, "_issued", return_value=have_89d), \
             mock.patch.object(certs.subprocess, "run", side_effect=fake_lego_ok):
            res_ok2 = certs.run_acme_renew(self.d, self.cid, notify_fn=lambda *a: alerts.append(a))

        self.assertTrue(res_ok2["ok"])
        self.assertEqual(len(alerts), 2)

    def test_followup_event_mapping(self) -> None:
        self.assertEqual(af.EVENT_OF_KIND.get("acme_renew_failed"), "sslExpiry")
        self.assertEqual(af.EVENT_OF_KIND.get("acme_renew_recovered"), "sslExpiry")
        self.assertIn("acme_renew_recovered", af.GOOD_NEWS)


if __name__ == "__main__":
    unittest.main()
