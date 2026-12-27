"""Tests for rack sensors, HTTPS settings and the router."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
for sub in ("core", "map", "automation", "security", "rmm", "integrations", "iot"):
    sys.path.insert(0, str(ROOT / "modules" / sub))

import lannoc_rack_env_power
import lannoc_router
import lannoc_tls
from lannoc_common import KeyedError


class RackSensorsTlsAndRouterTests(unittest.TestCase):
    def test_rack_env_preserves_alerted_state_and_refuses_61st_sensor(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            lannoc_rack_env_power.save_rack_env_sensor(d, {"id": "s1", "name": "Temp", "type": "temp", "value": 45, "maxThreshold": 38})
            raw = lannoc_rack_env_power._load(d)
            raw["sensors"][0]["alerted"] = "critical"
            raw["sensors"][0]["lastError"] = "timeout"
            lannoc_rack_env_power.write_json(lannoc_rack_env_power._rack_env_file(d), raw)
            # Editing must preserve alerted and lastError
            lannoc_rack_env_power.save_rack_env_sensor(d, {"id": "s1", "name": "Temp Edited", "type": "temp", "value": 45, "maxThreshold": 38})
            raw2 = lannoc_rack_env_power._load(d)
            self.assertEqual(raw2["sensors"][0].get("alerted"), "critical")
            self.assertEqual(raw2["sensors"][0].get("lastError"), "timeout")
            # Fill up to 60 sensors, then 61st must raise KeyedError("rackEnvFull")
            for i in range(2, 61):
                lannoc_rack_env_power.save_rack_env_sensor(d, {"id": f"s{i}", "name": f"S{i}", "type": "temp"})
            with self.assertRaises(KeyedError) as ctx:
                lannoc_rack_env_power.save_rack_env_sensor(d, {"id": "s61", "name": "S61", "type": "temp"})
            self.assertEqual(ctx.exception.key, "rackEnvFull")
            self.assertEqual(len(lannoc_rack_env_power._load(d)["sensors"]), 60)

    def test_tls_redirect_cache_avoids_rereading_file_per_request(self):
        with tempfile.TemporaryDirectory() as td:
            mgr = lannoc_tls.TlsServerManager(Path(td), lambda *_: None)
            mgr.save_config({"redirect_http": True, "domain": "noc.example.com"})
            mgr._https_server = object()
            mgr._running_port = 8443
            with mock.patch.object(mgr, "load_config", side_effect=AssertionError("should not read disk")):
                redir, dom, port = mgr.should_redirect_http()
            self.assertEqual((redir, dom, port), (True, "noc.example.com", 8443))

    def test_tls_letsencrypt_respects_enable_https_false(self):
        with tempfile.TemporaryDirectory() as td:
            mgr = lannoc_tls.TlsServerManager(Path(td), lambda *_: None)
            mgr.save_config({"mode": "letsencrypt", "domain": "noc.example.com", "https_enabled": False})
            cert_pem, key_pem = lannoc_tls.generate_self_signed_p256_cert(["noc.example.com"], days=90)
            with mock.patch.object(lannoc_tls.AcmeV2Client, "issue_certificate", return_value=(cert_pem, key_pem)):
                res = mgr.issue_letsencrypt(domain="noc.example.com", enable_https=False)
            self.assertTrue(res["ok"])
            self.assertFalse(mgr.load_config()["https_enabled"])

    def test_router_tells_faults_from_messages_and_refuses_a_list_and_an_unknown_service(self):
        sent = []
        class FakeHttp:
            headers = {}
            def _read_json_body(self, allow_empty=False):
                return ["not", "a", "dict"]
            def _send_json(self, code, body):
                sent.append((code, body))

        import types
        r = lannoc_router.Router(lambda: Path("."), lambda *_: True)
        r.add(types.SimpleNamespace(ROUTES=[
            ("POST", "/api/boom", lambda req: {}["gone"], None),
            ("POST", "/api/refused", lambda req: (_ for _ in ()).throw(RuntimeError("The device refused the sign-in")), None),
            ("POST", "/api/obj", lambda req: req.send(200, req.body()), None),
            ("GET", "/api/svc", lambda req: req.send(200, {"v": req.service("no_such_service")}), None),
        ]))

        r.dispatch(FakeHttp(), "POST", "/api/boom", {})
        self.assertEqual((sent[-1][0], sent[-1][1]["error_key"]), (500, "errServerLog"))
        r.dispatch(FakeHttp(), "POST", "/api/refused", {})
        self.assertEqual(sent[-1], (400, {"ok": False, "error": "The device refused the sign-in"}))

        r.dispatch(FakeHttp(), "POST", "/api/obj", {})
        self.assertEqual(sent[-1][0], 400)
        self.assertEqual(sent[-1][1].get("error_key"), "errJsonObject")

        r.dispatch(FakeHttp(), "GET", "/api/svc", {})
        self.assertEqual(sent[-1][0], 500)


if __name__ == "__main__":
    unittest.main()
