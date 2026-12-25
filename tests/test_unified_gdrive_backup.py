"""Synthetic tests for unified Google Drive backup settings migration and single-store behavior."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import live_server
import lannoc_cloud_backup as cb


class TestUnifiedGdriveBackup(unittest.TestCase):
    def test_legacy_google_drive_settings_migrate_into_unified_store(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            legacy = {
                "googleDrive": {
                    "enabled": True,
                    "clientId": "cid-123.apps.googleusercontent.com",
                    "clientSecret": "csec-xyz",
                    "refreshToken": "1//refresh-abc",
                    "folderId": "folder-999",
                }
            }
            migrated = cb.migrate_legacy_gdrive_settings(dd, legacy)
            self.assertTrue(migrated)
            gd = cb.export_gdrive_dict(dd)
            self.assertTrue(gd["enabled"])
            self.assertEqual(gd["clientId"], "cid-123.apps.googleusercontent.com")
            self.assertEqual(gd["refreshToken"], "1//refresh-abc")
            self.assertEqual(gd["folderId"], "folder-999")

            # Subsequent migration does not overwrite newer unified values
            cb.save_cloud_backup_config(dd, {"gdriveFolderId": "folder-new"})
            self.assertFalse(cb.migrate_legacy_gdrive_settings(dd, legacy))
            self.assertEqual(cb.export_gdrive_dict(dd)["folderId"], "folder-new")

            # A sign-in that was removed stays removed
            cfg = cb._load(dd)
            for k in ("gdriveClientId", "gdriveClientSecret", "gdriveRefreshToken"):
                cfg.pop(k, None)
            cb.write_json(cb._cloud_backup_file(dd), cfg)
            self.assertFalse(cb.migrate_legacy_gdrive_settings(dd, legacy))
            self.assertFalse(cb.export_gdrive_dict(dd)["refreshToken"])


class TestUnifiedGdriveLive(live_server.LiveServerCase):
    def test_unified_config_roundtrip_and_secret_redaction(self) -> None:
        st, saved = self.call("POST", "/api/v52/cloud-backup/config", {
            "gdriveEnabled": True,
            "gdriveClientId": "cid-live",
            "gdriveClientSecret": "super-secret",
            "gdriveRefreshToken": "1//live-ref",
            "gdriveFolderId": "fld-1",
        })
        self.assertEqual(st, 200)
        self.assertTrue(saved["ok"])
        st_g, got = self.call("GET", "/api/v52/cloud-backup/config")
        self.assertEqual(st_g, 200)
        cfg = got["config"]
        self.assertEqual(cfg["gdriveFolderId"], "fld-1")
        self.assertNotIn("gdriveClientSecret", cfg)
        self.assertIn("gdriveClientSecret", cfg["saved"])
        self.assertIn("gdriveRefreshToken", cfg["saved"])


if __name__ == "__main__":
    unittest.main()
