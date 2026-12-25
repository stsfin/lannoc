"""Tests for full-state encrypted offsite backups (tickets, racks, history, images, secret key) and Google Drive pruning."""
from __future__ import annotations

import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import lannoc_backup_offsite as offsite  # noqa: E402
import lannoc_gdrive_backup as gdrive  # noqa: E402


class OffsiteFullAndGdrivePruneTests(unittest.TestCase):
    def test_offsite_archive_bundles_tickets_racks_history_images_and_secret_key(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "v57_enterprise.json").write_text(json.dumps({"tickets": [{"id": "T1"}]}), encoding="utf-8")
            (d / "rack_cabinets.json").write_text(json.dumps({"cabinets": [{"id": "R1"}]}), encoding="utf-8")
            (d / "history.json").write_text(json.dumps([{"ts": "2026-01-01T00:00:00Z"}]), encoding="utf-8")
            (d / ".z9_secrets.key").write_text("ab" * 32 + "\n", encoding="utf-8")
            img_dir = d / "images"
            img_dir.mkdir()
            (img_dir / "floor1.png").write_bytes(b"\x89PNG\r\n\x1a\nsyn-img")

            topo = {"nodes": [{"id": "n1", "label": "Core"}], "links": []}
            # Encrypted archive includes secret_keys
            fname, enc_blob = offsite.build_snapshot_archive(d, topo, passphrase="strong-pass")
            self.assertTrue(fname.endswith(".enc"))
            unpacked = offsite.open_snapshot_archive(enc_blob, "strong-pass")
            self.assertEqual(unpacked["files"]["v57_enterprise.json"]["tickets"][0]["id"], "T1")
            self.assertEqual(unpacked["files"]["rack_cabinets.json"]["cabinets"][0]["id"], "R1")
            self.assertEqual(len(unpacked["files"]["history.json"]), 1)
            self.assertEqual(base64.b64decode(unpacked["images"]["floor1.png"]), b"\x89PNG\r\n\x1a\nsyn-img")
            self.assertEqual(unpacked["secret_keys"][".z9_secrets.key"], "ab" * 32)

            # Unencrypted archive must NOT include secret_keys
            _, gz_blob = offsite.build_snapshot_archive(d, topo, passphrase="")
            unpacked_plain = offsite.open_snapshot_archive(gz_blob, "")
            self.assertNotIn("secret_keys", unpacked_plain)

    def test_a_file_that_cannot_be_read_stops_the_backup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "v57_enterprise.json").write_text("{broken", encoding="utf-8")
            with self.assertRaises(offsite.KeyedError) as no:
                offsite.build_snapshot_archive(d, {"nodes": [], "links": []}, passphrase="strong-pass")
            self.assertEqual(no.exception.key, "offsiteErrFile")

    def test_restored_secrets_are_encrypted_with_the_key_of_this_server(self) -> None:
        import lannoc_offsite_restore as restore
        from lannoc_secret_box import decrypt_text, encrypt_text, load_or_create_key
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            one, two = Path(a), Path(b)
            wiki = {"pages": [{"id": "p", "secret": encrypt_text(one, "syn-secret", purpose="runbook-secret-v1")}]}
            own = encrypt_text(two, "syn-own", purpose="runbook-secret-v1")
            got = restore._with_own_key(two, wiki, load_or_create_key(one).hex())["pages"][0]["secret"]
            self.assertEqual(decrypt_text(two, got, purpose="runbook-secret-v1"), "syn-secret")
            self.assertEqual(decrypt_text(two, own, purpose="runbook-secret-v1"), "syn-own", "what was here stays readable")

    def test_gdrive_prunes_older_backups_beyond_keep(self) -> None:
        deleted_urls: list[str] = []

        def fake_ask_google(req, timeout):
            return {
                "files": [
                    {"id": "f1", "name": "Lannoc-cloud-2026-12-25-1000.zip"},
                    {"id": "f2", "name": "Lannoc-cloud-2026-12-24-1000.zip"},
                    {"id": "f3", "name": "Lannoc-cloud-2026-12-23-1000.zip"},
                    {"id": "f4", "name": "Lannoc-cloud-2026-12-22-1000.zip"},
                ]
            }

        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b""

        def fake_urlopen(req, timeout=15.0):
            deleted_urls.append((req.get_method(), req.full_url))
            return FakeResp()

        with mock.patch.object(gdrive, "_ask_google", side_effect=fake_ask_google), \
             mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            removed = gdrive._prune_old_gdrive_backups("tok-123", folder_id="fld-9", keep=2)

        self.assertEqual(removed, 2)
        self.assertEqual(
            deleted_urls,
            [
                ("DELETE", "https://www.googleapis.com/drive/v3/files/f3"),
                ("DELETE", "https://www.googleapis.com/drive/v3/files/f4"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
