"""Tests for configurable TLS certificate warning threshold on probed services."""
from __future__ import annotations

import _paths  # noqa: F401
import unittest
from unittest import mock

import z9_digest
import z9_services
from live_server import LiveServerCase


class TestServiceCertWarningThreshold(LiveServerCase):
    def test_save_load_clamp_and_reject_bad_cert_warn_days(self) -> None:
        # Default is 14
        st, got = self.call("GET", "/api/settings")
        self.assertEqual(st, 200)
        self.assertEqual(got["alerts"]["certWarnDays"], 14)

        # Save a custom threshold and read it back
        st, _ = self.call("POST", "/api/settings", {"alerts": {"certWarnDays": 30}})
        self.assertEqual(st, 200)
        st, got = self.call("GET", "/api/settings")
        self.assertEqual(st, 200)
        self.assertEqual(got["alerts"]["certWarnDays"], 30)

        # Clamped to 1..180
        self.call("POST", "/api/settings", {"alerts": {"certWarnDays": 999}})
        self.assertEqual(self.call("GET", "/api/settings")[1]["alerts"]["certWarnDays"], 180)
        self.call("POST", "/api/settings", {"alerts": {"certWarnDays": 0}})
        self.assertEqual(self.call("GET", "/api/settings")[1]["alerts"]["certWarnDays"], 1)

        # Invalid type rejected (400), and unauthenticated write rejected (401)
        st_bad, _ = self.call("POST", "/api/settings", {"alerts": {"certWarnDays": "not-a-number"}})
        self.assertEqual(st_bad, 400)
        st_unauth, _ = self.call("POST", "/api/settings", {"alerts": {"certWarnDays": 21}}, token=False)
        self.assertEqual(st_unauth, 401)

        # Restore default
        self.call("POST", "/api/settings", {"alerts": {"certWarnDays": 14}})

    def test_service_check_and_digest_follow_configured_threshold(self) -> None:
        topo = {
            "meta": {"version": 1, "subnet": "192.0.2.0/24"},
            "links": [],
            "nodes": [
                {
                    "id": "syn-https",
                    "label": "Synthetic Web",
                    "online": True,
                    "ips": ["192.0.2.20"],
                    "ports": [443],
                    "services": [],
                }
            ],
        }
        self.save_map(topo)

        def fake_probe(nid, _ips, port, name, proto, _timeout, checked_at):
            return nid, {
                "port": port, "name": name, "proto": proto, "ok": True,
                "statusCode": 200, "latencyMs": 5, "certDaysLeft": 25,
                "checkedAt": checked_at,
            }

        notified: list[tuple[str, str]] = []
        with mock.patch.object(z9_services, "_probe_service", side_effect=fake_probe), \
             mock.patch.object(self.sm._alerts, "notify", side_effect=lambda kind, nid, *a: notified.append((kind, nid))):
            # With threshold 14 days, a 25-day cert must NOT fire tls_expiring
            self.call("POST", "/api/settings", {"alerts": {"certWarnDays": 14}})
            st, _ = self.call("POST", "/api/service-check", {"nodeIds": ["syn-https"]})
            self.assertEqual(st, 200)
            self.assertEqual([k for k, _ in notified if k == "tls_expiring"], [])

            # With threshold 30 days, the same 25-day cert MUST fire tls_expiring
            self.call("POST", "/api/settings", {"alerts": {"certWarnDays": 30}})
            st, _ = self.call("POST", "/api/service-check", {"nodeIds": ["syn-https"]})
            self.assertEqual(st, 200)
            self.assertEqual([(k, n) for k, n in notified if k == "tls_expiring"], [("tls_expiring", "syn-https")])

        # Digest also follows cert_warn_days
        topo_now = self.sm.load_topology()
        self.assertEqual(z9_digest.digest_facts(topo_now, cert_warn_days=14)["certs"], [])
        self.assertEqual(len(z9_digest.digest_facts(topo_now, cert_warn_days=30)["certs"]), 1)

        # Restore default
        self.call("POST", "/api/settings", {"alerts": {"certWarnDays": 14}})


if __name__ == "__main__":
    unittest.main()
