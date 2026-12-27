"""Tests for secrets in rack sensors and bundles, Let's Encrypt, FTPS, and the confirmation for Remote Exec."""
from __future__ import annotations

import ftplib
import ssl
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import sys
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
for sub in ("core", "map", "automation", "security", "rmm", "integrations", "iot"):
    sys.path.insert(0, str(ROOT / "modules" / sub))

import lannoc_acme
import lannoc_guest_wifi_delivery
import lannoc_rack_env_power
import lannoc_settings_bundle
import lannoc_tls
from live_server import LiveServerCase


class SecretsAndCertificatesTests(unittest.TestCase):
    def test_rack_env_masks_snmp_community_and_preserves_on_edit(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            res = lannoc_rack_env_power.save_rack_env_sensor(d, {
                "id": "s1",
                "name": "Temp 1",
                "rack": "R1",
                "type": "temp",
                "source": "snmp",
                "entityId": "snmp://supersecret@192.168.50.10/1.3.6.1.4.1.1",
            })
            self.assertEqual(res["sensors"][0]["entityId"], "snmp://***@192.168.50.10/1.3.6.1.4.1.1")
            # Editing name while passing back masked entityId must preserve the real community on disk
            lannoc_rack_env_power.save_rack_env_sensor(d, {
                "id": "s1",
                "name": "Temp 1 Renamed",
                "rack": "R1",
                "type": "temp",
                "source": "snmp",
                "entityId": "snmp://***@192.168.50.10/1.3.6.1.4.1.1",
            })
            raw = lannoc_rack_env_power._load(d)
            self.assertEqual(raw["sensors"][0]["entityId"], "snmp://supersecret@192.168.50.10/1.3.6.1.4.1.1")
            self.assertEqual(raw["sensors"][0]["name"], "Temp 1 Renamed")

    def test_a_community_with_an_at_sign_is_hidden_whole(self):
        self.assertEqual(lannoc_rack_env_power._mask_entity_id("snmp", "snmp://pa@ss@192.168.50.10/1.3.6"), "snmp://***@192.168.50.10/1.3.6")

    def test_migration_bundle_scrubs_numeric_secrets_and_path_webhooks(self):
        with tempfile.TemporaryDirectory() as td:
            settings = {
                "pin": 123456,
                "enabled": True,
                "secretPort": 9999,
                "discordUrl": "https://discord.com/api/webhooks/123456789/AbCdEfGhIjKlMnOpQrStUvWxYz",
                "slackUrl": "https://hooks." + "slack.com/services/T00000000/B00000000/" + "X" * 24,
                "tgUrl": "https://api.telegram.org/bot123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11/sendMessage",
            }
            out = lannoc_settings_bundle.export_config_bundle("5.38.0", {"nodes": [], "links": []}, settings, Path(td), include_secrets=False)
            s = out["settings"]
            self.assertEqual((s["pin"], s["secretPort"]), ("", ""))
            here = {"pin": 777777, "secretPort": 1111, "discordUrl": settings["discordUrl"]}
            lannoc_settings_bundle.merge_bundle_settings(here, s)
            self.assertEqual((here["pin"], here["secretPort"], here["discordUrl"]), (777777, 1111, settings["discordUrl"]), "an import keeps the saved ones")
            self.assertTrue(s["enabled"])
            self.assertNotIn("AbCdEfGhIj", s["discordUrl"])
            self.assertNotIn("XXXXXXXX", s["slackUrl"])
            self.assertNotIn("ABC-DEF1234", s["tgUrl"])

    def test_tls_acme_lock_blocks_concurrent_issuance(self):
        with tempfile.TemporaryDirectory() as td:
            mgr = lannoc_tls.TlsServerManager(Path(td), lambda *_: None)
            mgr._acme_lock.acquire()
            try:
                res = mgr.issue_letsencrypt(domain="example.com")
                self.assertFalse(res["ok"])
                self.assertEqual(res.get("error_key"), "tlsErrAcmeBusy")
            finally:
                mgr._acme_lock.release()

    def test_tls_status_hides_acme_email_from_non_admin(self):
        with tempfile.TemporaryDirectory() as td:
            mgr = lannoc_tls.TlsServerManager(Path(td), lambda *_: None)
            mgr.update_config({"acme_email": "ops@example.com"})
            sent = []
            class FakeReq:
                def __init__(self, admin):
                    self._admin = admin
                def service(self, name):
                    return mgr
                def is_admin(self):
                    return self._admin
                def send(self, code, body):
                    sent.append((code, body))
            lannoc_tls._route_status(FakeReq(False))
            self.assertEqual(sent[-1][1]["config"]["acme_email"], "")
            lannoc_tls._route_status(FakeReq(True))
            self.assertEqual(sent[-1][1]["config"]["acme_email"], "ops@example.com")

    def test_acme_account_key_atomic_creation(self):
        with tempfile.TemporaryDirectory() as td:
            key_path = Path(td) / "acme_account.pem"
            client = lannoc_acme.AcmeV2Client("https://example.invalid/dir", key_path, lannoc_acme.AcmeChallengeStore())
            d, x, y = client._load_or_create_account_key()
            self.assertTrue(key_path.exists())
            self.assertFalse(key_path.with_suffix(".pem.tmp").exists())
            # Second load returns the same key
            self.assertEqual(client._load_or_create_account_key(), (d, x, y))

    def test_ftps_delivery_passes_verified_ssl_context(self):
        captured = {}
        class DummyFtp:
            def __init__(self, *args, **kwargs):
                captured["context"] = kwargs.get("context")
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def connect(self, *a, **kw): pass
            def login(self, *a, **kw): pass
            def prot_p(self): pass
            def set_pasv(self, v): pass
            def cwd(self, d): pass
            def storbinary(self, cmd, fp): pass
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            import lannoc_guest_wifi_settings
            lannoc_guest_wifi_settings.save_guest_wifi_config(d, {
                "ssid": "Guest", "password": "Password123", "security": "WPA",
                "ftpProtocol": "ftps", "ftpHost": "192.168.50.5", "ftpPort": 21,
                "ftpUser": "u", "ftpPass": "p", "ftpFormat": "png",
            })
            with mock.patch.object(ftplib, "FTP_TLS", DummyFtp):
                res = lannoc_guest_wifi_delivery.push_guest_wifi_ftp(d)
            self.assertTrue(res["ok"])
            ctx = captured.get("context")
            self.assertIsInstance(ctx, ssl.SSLContext)
            self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(ctx.check_hostname)


class ExecConfirmationAndGuestWifiTests(LiveServerCase):
    def test_rmm_enable_remote_exec_requires_step_up_and_disable_does_not(self):
        # Enroll a synthetic agent
        tok_body = self.sm.create_enrollment_token(self.d, label="sec-test")
        enr_code, enr_body = self.call("POST", "/api/v56/rmm-agent/register", {
            "enroll_token": tok_body["token"],
            "hostname": "syn-sec-host",
            "os": "linux",
            "agent_version": "5.38.0",
        }, token=False)
        self.assertEqual(enr_code, 200, enr_body)
        aid = enr_body["agent_id"]

        # Enabling remote_exec without step-up must be refused with 403
        code, body = self.call("POST", "/api/v56/rmm-agent/capabilities", {"agent_id": aid, "remote_exec": True})
        self.assertEqual(code, 403)

        # Obtain a fresh step-up token via Admin PIN and enable remote_exec
        su_code, su_body = self.call("POST", "/api/v56/rmm-agent/step-up", {"pin": "live-test-pin-1"})
        self.assertEqual(su_code, 200, su_body)
        code2, body2 = self.call(
            "POST",
            "/api/v56/rmm-agent/capabilities",
            {"agent_id": aid, "remote_exec": True},
            headers={"X-LanMap-StepUp-Token": su_body["step_up_token"]},
        )
        self.assertEqual(code2, 200, body2)
        self.assertTrue(body2.get("ok"))

        # Disabling remote_exec does not require step-up
        code3, body3 = self.call("POST", "/api/v56/rmm-agent/capabilities", {"agent_id": aid, "remote_exec": False})
        self.assertEqual(code3, 200, body3)
        self.assertTrue(body3.get("ok"))

    def test_guest_wifi_qr_accepts_session_cookie_when_public_off(self):
        # Turn off publicInfoscreen
        code, body = self.call("POST", "/api/v47/guest-wifi", {"publicInfoscreen": False, "ssid": "PrivGuest"})
        self.assertEqual(code, 200)
        # Anonymous request gets 404
        c_anon, _, _ = self.raw("GET", "/guest-wifi/qr.svg", token=False)
        self.assertEqual(c_anon, 404)
        # Signed-in cookie request succeeds with 200
        cookie_name = self.sm.SESSION_COOKIE_NAME
        c_cookie, raw, _ = self.raw("GET", "/guest-wifi/qr.svg", token=False, headers={"Cookie": f"{cookie_name}={self.token}"})
        self.assertEqual(c_cookie, 200)
        self.assertIn(b"<svg", raw)


if __name__ == "__main__":
    unittest.main()
