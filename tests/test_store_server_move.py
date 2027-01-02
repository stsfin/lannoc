"""Tests for moving from the Microsoft Store version to a Z9 server (same computer and another computer)."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import io
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "packaging" / "windows") not in sys.path:
    sys.path.insert(0, str(ROOT / "packaging" / "windows"))

import business_mode as bm  # noqa: E402
import z9_server_move as move  # noqa: E402
import z9_win_service  # noqa: E402
from live_server import LiveServerCase  # noqa: E402
from z9_account_pin import save_pin  # noqa: E402
from z9_backup_offsite import encrypt_backup_bytes  # noqa: E402


def _make_step_up(case: LiveServerCase) -> str:
    import z9_rmm_agent as rmm
    return rmm.issue_step_up_token(case.d)["step_up_token"]


class StoreMoveExportTests(LiveServerCase):
    def setUp(self):
        super().setUp()
        store = mock.patch.dict(os.environ, {"Z9_STORE_APP": "1"})
        store.start()
        self.addCleanup(store.stop)

    def test_requires_auth_passphrase_and_step_up(self):
        # Unauthenticated
        st, _ = self.call("POST", "/api/store-app/move-export", {"passphrase": "move-secret-2027"}, token=False)
        self.assertEqual(st, 401)

        # Too-short passphrase
        st, body = self.call("POST", "/api/store-app/move-export", {"passphrase": "short"})
        self.assertEqual(st, 400)
        self.assertEqual(body.get("error_key"), "storeMoveErrPass")

        # Missing Step-Up confirmation
        st, _ = self.call("POST", "/api/store-app/move-export", {"passphrase": "move-secret-2027"})
        self.assertEqual(st, 403)

        # Read-only role cannot export move archive
        step = _make_step_up(self)
        st, _ = self.call(
            "POST",
            "/api/store-app/move-export",
            {"passphrase": "move-secret-2027"},
            headers={"X-Z9-StepUp-Token": step, "X-Z9-Rmm-Group": "readonly"},
        )
        self.assertEqual(st, 403)

    def test_export_produces_valid_move_archive(self):
        self.save_map({
            "nodes": [
                {"id": "gw-1", "name": "Edge-GW", "ip": "192.0.2.10", "type": "router"},
                {"id": "sw-1", "name": "Core-SW", "ip": "198.51.100.20", "type": "switch"},
            ],
            "links": [{"source": "gw-1", "target": "sw-1"}],
        })
        step = _make_step_up(self)
        st, raw, hdrs = self.raw(
            "POST",
            "/api/store-app/move-export",
            {"passphrase": "Move-Secret-2027!"},
            headers={"X-Z9-StepUp-Token": step},
        )
        self.assertEqual(st, 200, raw[:200])
        disp = hdrs.get("Content-Disposition", "")
        self.assertIn("z9-move-to-server-", disp)
        self.assertIn(".z9bak", disp)

        found = move.put_aside(self.d, raw, "Move-Secret-2027!")
        self.assertEqual((found["devices"], found["accounts"]), (2, 1))

    def test_only_the_store_version_makes_one(self):
        with mock.patch.dict(os.environ, {"Z9_STORE_APP": ""}):
            st, _ = self.call("POST", "/api/store-app/move-export", {"passphrase": "Move-Secret-2027!"}, headers={"X-Z9-StepUp-Token": _make_step_up(self)})
        self.assertEqual(st, 400)

    def test_setup_restore_refused_after_setup(self):
        st, _ = self.call(
            "POST",
            "/api/auth/setup-restore",
            {"setupToken": "anything", "data": "", "passphrase": "Move-Secret-2027!"},
            token=False,
        )
        self.assertEqual(st, 409)


class StoreMoveFirstSetupRestoreTests(LiveServerCase):
    first = None  # Start in first-setup mode (no accounts yet)

    PASS = " Move-Archive-Pass-2027! "

    def _store(self) -> Path:
        """The data folder of a synthetic Store version."""
        tmp = tempfile.TemporaryDirectory(prefix="z9_store_src_")
        self.addCleanup(tmp.cleanup)
        src = Path(tmp.name)
        with mock.patch.object(bm, "local_dir", lambda: src):
            bm.add_first_administrator({}, "storeadmin", "Store-Move-2027!")
        save_pin(src, "storeadmin", "482600")
        some = {
            "topology.json": {"nodes": [{"id": "n-1", "name": "Store-Router", "ip": "192.0.2.42"}, {"id": "n-2", "name": "Store-Switch", "ip": "198.51.100.42"}], "links": []},
            "settings.json": {"siteName": "Synthetic Store Site", "security": {}},
            "rmm_agents.json": {"agents": {"ep-move-1": {"id": "ep-move-1", "hostname": "workstation-01"}}},
            "rmm_ed25519_key.json": {"private_hex": "a" * 64, "public_hex": "b" * 64},
            "proxmox_hosts.json": {"hosts": ["synthetic"]},
            "store-app.json": {"network": True}, "auth_sessions.json": {"old": 1},
            "tls/tls_config.json": {"mode": "off"}, "backups/old.json": {"big": 1},
        }
        for name, data in some.items():
            (src / name).parent.mkdir(exist_ok=True)
            (src / name).write_text(json.dumps(data), encoding="utf-8")
        (src / "z9.log").write_text("old", encoding="utf-8")
        db = sqlite3.connect(src / "rmm_hot.db")
        db.executescript("PRAGMA journal_mode=WAL; CREATE TABLE t (x); INSERT INTO t VALUES (7);")
        self.addCleanup(db.close)
        return src

    def _load(self, blob: bytes, passphrase: str = PASS, token: str = "") -> tuple:
        token = token or (self.d / "setup-token.txt").read_text(encoding="utf-8").strip()
        return self.call("POST", "/api/auth/setup-restore", {"setupToken": token, "data": base64.b64encode(blob).decode(), "passphrase": passphrase}, token=False)

    def test_the_whole_folder_moves(self):  # after test_files_that_are_refused: the server of this class is set up by it
        src = self._store()
        blob = move.pack(src, (src / "topology.json", src / "settings.json"), self.PASS)
        self.assertEqual(self._load(blob, token="wrong-token")[0], 401)
        self.assertEqual(self._load(b"")[1]["error_key"], "storeMoveErrNoFile")
        self.assertEqual(self._load(blob, "Wrong-Passphrase-999")[1]["error_key"], "offsiteErrOpen")
        self.assertFalse((self.d / "move-in").exists())

        asked = threading.Event()
        with mock.patch("z9_admin_pin_routes.start_again", side_effect=asked.set) as again:
            st, res = self._load(blob)
            asked.wait(10)  # the answer comes first; without this, the real restart could end the whole test run
        self.assertEqual((st, res.get("devices"), res.get("endpoints"), res.get("accounts")), (200, 2, 1, 1), res)
        again.assert_called_once()

        # What the next start does. A log that the old database left must not be written into the new one.
        (self.d / "rmm_hot.db-wal").write_bytes(b"old")
        main = (self.d / "topology.json", self.d / "settings.json")
        self.assertTrue(move.take_in(self.d, main, ROOT))
        self.assertFalse(move.take_in(self.d, main, ROOT))
        for name in ("topology.json", "settings.json", "rmm_agents.json", "rmm_ed25519_key.json", "proxmox_hosts.json", "account_pins.json", "tls/tls_config.json"):
            self.assertEqual((self.d / name).read_bytes(), (src / name).read_bytes(), name)
        for name in ("store-app.json", "backups/old.json", "setup-token.txt", "move-in", "rmm_hot.db-wal"):
            self.assertFalse((self.d / name).exists(), name)
        db = sqlite3.connect(self.d / "rmm_hot.db")
        self.assertEqual(db.execute("SELECT x FROM t").fetchone(), (7,))  # was only in the log of the database
        db.close()

        st, login = self.call("POST", "/api/v34/business/login", {"username": "storeadmin", "password": "Store-Move-2027!"}, token=False)
        self.assertEqual(st, 200, login)
        self.assertEqual(self._load(blob, token="x")[0], 409)

    def _packed(self, files: dict[str, bytes]) -> bytes:
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as zf:
            for name, data in files.items():
                zf.writestr(name, data)
        return encrypt_backup_bytes(out.getvalue(), self.PASS)

    def test_files_that_are_refused(self):
        src = self._store()
        topo, accounts = (src / "topology.json").read_bytes(), bm.local_accounts_file(src)
        for bad in ("../evil.json", "/evil.json", "C:/evil.json", "a/../../evil.json", "move-in/x.json", "setup-token.txt"):
            st, res = self._load(self._packed({"topology.json": topo, "accounts.db": accounts, bad: b"{}"}))
            self.assertEqual((st, res.get("error_key")), (400, "standbyErrHaFile"), bad)
        for files, key in (({"topology.json": topo}, "storeMoveErrNoAccounts"), ({"topology.json": topo, "accounts.db": b"no database"}, "storeMoveErrNoAccounts"),
                           ({"topology.json": b"[]", "accounts.db": accounts}, "standbyErrHaFile"), ({"accounts.db": accounts}, "standbyErrHaFile")):
            self.assertEqual(self._load(self._packed(files))[1].get("error_key"), key, list(files))
        self.assertEqual(self._load(encrypt_backup_bytes(b"no zip", self.PASS))[1].get("error_key"), "standbyErrHaFile")
        self.assertEqual([p.name for p in self.d.glob("move-in*")], [])

    def test_too_much_data_is_said(self):
        src = self._store()
        with mock.patch.object(move, "MAX_FILE", 100), self.assertRaises(move.KeyedError) as said:
            move.pack(src, (src / "topology.json", src / "settings.json"), self.PASS)
        self.assertEqual(said.exception.refusal()["error_key"], "storeMoveErrBig")


class StoreSameComputerCopyTests(unittest.TestCase):
    def test_copy_data_from_store_folder_is_safe_and_idempotent(self):
        with tempfile.TemporaryDirectory(prefix="z9_store_copy_") as tmp:
            base = Path(tmp)
            store_dir = base / "store"
            server_dir = base / "server"
            store_dir.mkdir()
            server_dir.mkdir()

            # Missing topology.json -> False
            self.assertFalse(z9_win_service.copy_data(store_dir, server_dir))

            (store_dir / "topology.json").write_text(json.dumps({"nodes": [{"id": "n1", "ip": "192.0.2.1"}]}), encoding="utf-8")
            (store_dir / "settings.json").write_text(json.dumps({"siteName": "Store Copy"}), encoding="utf-8")
            (store_dir / "accounts.json").write_text(json.dumps({"users": [{"username": "admin"}]}), encoding="utf-8")
            (store_dir / "z9.log").write_text("old store log", encoding="utf-8")
            (store_dir / "images").mkdir()
            (store_dir / "images" / "floor.png").write_bytes(b"\x89PNG\r\n\x1a\n")

            # First copy succeeds, skips logs, keeps source intact
            self.assertTrue(z9_win_service.copy_data(store_dir, server_dir))
            self.assertTrue((server_dir / "topology.json").is_file())
            self.assertTrue((server_dir / "settings.json").is_file())
            self.assertTrue((server_dir / "accounts.json").is_file())
            self.assertTrue((server_dir / "images" / "floor.png").is_file())
            self.assertFalse((server_dir / "z9.log").exists())
            self.assertTrue((store_dir / "topology.json").is_file())

            # Second copy does NOT overwrite existing server topology
            (server_dir / "settings.json").write_text(json.dumps({"siteName": "Server Edited"}), encoding="utf-8")
            self.assertFalse(z9_win_service.copy_data(store_dir, server_dir))
            self.assertEqual(json.loads((server_dir / "settings.json").read_text(encoding="utf-8"))["siteName"], "Server Edited")


if __name__ == "__main__":
    unittest.main()
