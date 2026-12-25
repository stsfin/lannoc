"""Synthetic bidirectional tests for scheduled encrypted HA sync, tamper rejection, and sync age."""
from __future__ import annotations

import unittest

import live_server
import lannoc_ha_snapshot


class TestHaEnvelopeCrypto(unittest.TestCase):
    def test_encrypt_decrypt_roundtrip_and_tamper_rejection(self) -> None:
        snap = {
            "ok": True,
            "generated_at": "2026-12-25T19:00:00Z",
            "sha256": "abc",
            "files": {"topology.json": {"nodes": [{"id": f"n{i}", "label": "X" * 200} for i in range(500)]}},
        }
        secret = "super-secret-ha-sync-key-2026"
        env = lannoc_ha_snapshot.encrypt_ha_envelope(snap, secret)
        self.assertEqual(env["v"], 1)
        self.assertEqual(env["enc"], "zlib+hmac-sha256")
        dec = lannoc_ha_snapshot.decrypt_ha_envelope(env, secret)
        self.assertEqual(len(dec["files"]["topology.json"]["nodes"]), 500)

        # Wrong secret rejected
        with self.assertRaises(PermissionError):
            lannoc_ha_snapshot.decrypt_ha_envelope(env, "wrong-secret-ha-sync-key-2026")

        # Tampered ciphertext rejected
        bad_env = dict(env)
        bad_env["ct"] = ("A" if env["ct"][0] != "A" else "B") + env["ct"][1:]
        with self.assertRaises(PermissionError):
            lannoc_ha_snapshot.decrypt_ha_envelope(bad_env, secret)


class TestHaScheduledSyncLive(live_server.LiveServerCase):
    def test_sync_config_secret_redaction_and_encrypted_push_receive(self) -> None:
        secret = "standby-shared-secret-9999"
        # 1. Non-HTTPS non-loopback rejected
        st_bad, bad = self.call("POST", "/api/v63/ha/sync-config", {
            "enabled": True,
            "peer_url": "http://192.168.50.20:8765",
            "interval_min": 10,
            "shared_secret": secret,
        })
        self.assertEqual(st_bad, 400)
        self.assertFalse(bad["ok"])

        # 2. Save valid config (loopback allowed for test) -> secret redacted on GET
        st_ok, cfg = self.call("POST", "/api/v63/ha/sync-config", {
            "enabled": True,
            "peer_url": self.base,
            "interval_min": 10,
            "shared_secret": secret,
        })
        self.assertEqual(st_ok, 200)
        self.assertTrue(cfg["shared_secret_set"])
        self.assertNotIn("shared_secret", cfg)

        # 3. __KEEP__ preserves secret
        st_keep, cfg2 = self.call("POST", "/api/v63/ha/sync-config", {
            "enabled": True,
            "peer_url": self.base,
            "interval_min": 5,
            "shared_secret": "__KEEP__",
        })
        self.assertEqual(st_keep, 200)
        self.assertTrue(cfg2["shared_secret_set"])
        self.assertEqual(cfg2["interval_min"], 5)

        # 4. Build encrypted snapshot and POST to /api/v63/ha/push-receive WITHOUT Admin PIN
        _, topo = self.call("GET", "/api/topology")
        snap = lannoc_ha_snapshot.export_ha_sync_snapshot(self.d, topo)
        env = lannoc_ha_snapshot.encrypt_ha_envelope(snap, secret)
        st_rx, rx = self.call("POST", "/api/v63/ha/push-receive", env, token=False)
        self.assertEqual(st_rx, 200)
        self.assertTrue(rx["ok"])
        self.assertIn("topology.json", rx["applied_files"])

        # 5. Wrong secret rejected with 403
        bad_env = lannoc_ha_snapshot.encrypt_ha_envelope(snap, "other-wrong-secret-123456")
        st_rej, _ = self.call("POST", "/api/v63/ha/push-receive", bad_env, token=False)
        self.assertEqual(st_rej, 403)

        # 6. Health & sync-config report last_received_at and last_sync_age_sec
        st_h, health = self.call("GET", "/api/v63/ha/db-health")
        self.assertEqual(st_h, 200)
        self.assertTrue(health["realtime_sync_ready"])
        self.assertTrue(health["last_received_at"])
        self.assertIsNotNone(health["last_sync_age_sec"])


if __name__ == "__main__":
    unittest.main()
