"""Synthetic tests for unified Google Drive backup settings migration and single-store behavior."""
from __future__ import annotations

import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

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

    def test_the_card_alone_is_enough_to_sign_in_and_to_upload(self) -> None:
        import lannoc_gdrive_backup as gd
        self.call("POST", "/api/v52/cloud-backup/config", {"gdriveClear": True})
        self.call("POST", "/api/v52/cloud-backup/config", {"gdriveClientId": "cid-card", "gdriveClientSecret": "secret-card"})
        st, res = self.call("GET", "/api/cloud-backup/oauth-url?origin=https://z9.example.com")
        self.assertIn("client_id=cid-card", res["url"])
        state = urllib.parse.parse_qs(urllib.parse.urlsplit(res["url"]).query)["state"][0]
        asked = []

        def exchange(*a):
            asked.append(a[:3])
            return {"refreshToken": "ref-card", "accessToken": "acc-card"}
        with mock.patch.object(gd, "exchange_gdrive_oauth_code", exchange):
            st, page, _ = self.raw("GET", f"/api/cloud-backup/oauth-callback?code=syn&state={state}", token=False)
        self.assertEqual((st, b"lanmap-gdrive-oauth-ok" in page, asked), (200, True, [("cid-card", "secret-card", "syn")]))
        used = []
        with mock.patch.object(gd, "cloud_backup_gdrive", lambda d, cfg: used.append(cfg) or {"ok": True, "fileName": "x.zip"}):
            self.call("POST", "/api/cloud-backup", {})
            gd.run_auto_backup(self.d, self.d, self.sm._read_settings_file(), lambda m: None)
        self.assertEqual([(c["refreshToken"], c["enabled"]) for c in used], [("ref-card", True)] * 2)
        # cleared: nothing is left, also not what the old card had saved
        self.sm._update_settings_under_lock(lambda cur: cur.update(googleDrive={"refreshToken": "old", "enabled": True}))
        st, res = self.call("POST", "/api/v52/cloud-backup/config", {"gdriveClear": True})
        self.assertEqual((st, res["config"]["saved"], res["config"]["gdriveEnabled"]), (200, [], False))
        self.assertFalse(gd.drive_settings(self.d, self.sm._read_settings_file()).get("refreshToken"))


if __name__ == "__main__":
    unittest.main()
