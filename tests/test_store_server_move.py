"""Tests for moving from the Microsoft Store version to a Z9 server (same computer and another computer)."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "packaging" / "windows") not in sys.path:
    sys.path.insert(0, str(ROOT / "packaging" / "windows"))

import business_mode as bm  # noqa: E402
from live_server import LiveServerCase  # noqa: E402
from z9_backup_offsite import build_snapshot_archive, open_snapshot_archive  # noqa: E402
import z9_win_service  # noqa: E402


def _make_step_up(case: LiveServerCase) -> str:
    import z9_rmm_agent as rmm
    return rmm.issue_step_up_token(case.d)["step_up_token"]


class StoreMoveExportTests(LiveServerCase):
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

        bundle = open_snapshot_archive(raw, "Move-Secret-2027!")
        ips = {n["ip"] for n in (bundle.get("topology") or {}).get("nodes") or []}
        self.assertEqual(ips, {"192.0.2.10", "198.51.100.20"})
        users = (bundle.get("accounts") or {}).get("users") or []
        self.assertTrue(any(u.get("username") == "admin" for u in users))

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

    def _build_synthetic_move_file(self, passphrase: str) -> bytes:
        with tempfile.TemporaryDirectory(prefix="z9_store_src_") as tmp:
            src = Path(tmp)
            old_env = os.environ.get("DATA_DIR")
            try:
                os.environ["DATA_DIR"] = str(src)
                bm.forget_local_accounts()
                bm.add_first_administrator({}, "storeadmin", "Store-Move-2027!")
                (src / "settings.json").write_text(
                    json.dumps({"siteName": "Synthetic Store Site", "security": {}}, indent=2),
                    encoding="utf-8",
                )
                (src / "rmm_agents.json").write_text(
                    json.dumps({"agents": {"ep-move-1": {"id": "ep-move-1", "hostname": "workstation-01", "ip": "203.0.113.15"}}}),
                    encoding="utf-8",
                )
                topo = {
                    "nodes": [
                        {"id": "n-1", "name": "Store-Router", "ip": "192.0.2.42", "type": "router"},
                        {"id": "n-2", "name": "Store-Switch", "ip": "198.51.100.42", "type": "switch"},
                    ],
                    "links": [{"source": "n-1", "target": "n-2"}],
                }
                _, blob = build_snapshot_archive(src, topo, passphrase=passphrase)
                return blob
            finally:
                if old_env is None:
                    os.environ.pop("DATA_DIR", None)
                else:
                    os.environ["DATA_DIR"] = old_env
                bm.forget_local_accounts()

    def test_first_start_move_restore_end_to_end(self):
        passphrase = "Move-Archive-Pass-2027!"
        blob = self._build_synthetic_move_file(passphrase)
        b64 = base64.b64encode(blob).decode("ascii")
        setup_tok = (self.d / "setup-token.txt").read_text(encoding="utf-8").strip()

        # Negative: wrong setup token -> 401
        st, _ = self.call(
            "POST",
            "/api/auth/setup-restore",
            {"setupToken": "wrong-token", "data": b64, "passphrase": passphrase},
            token=False,
        )
        self.assertEqual(st, 401)
        self.sm._auth_throttle._state.clear()

        # Negative: empty file -> 400
        st, body = self.call(
            "POST",
            "/api/auth/setup-restore",
            {"setupToken": setup_tok, "data": "", "passphrase": passphrase},
            token=False,
        )
        self.assertEqual(st, 400)
        self.assertEqual(body.get("error_key"), "storeMoveErrNoFile")

        # Negative: invalid base64 -> 400
        st, _ = self.call(
            "POST",
            "/api/auth/setup-restore",
            {"setupToken": setup_tok, "data": "!!!not-base64!!!", "passphrase": passphrase},
            token=False,
        )
        self.assertEqual(st, 400)

        # Negative: wrong passphrase -> 400
        st, _ = self.call(
            "POST",
            "/api/auth/setup-restore",
            {"setupToken": setup_tok, "data": b64, "passphrase": "Wrong-Passphrase-999"},
            token=False,
        )
        self.assertEqual(st, 400)
        self.sm._auth_throttle._state.clear()

        # Happy path: restore move file on first start
        st, res = self.call(
            "POST",
            "/api/auth/setup-restore",
            {"setupToken": setup_tok, "data": b64, "passphrase": passphrase},
            token=False,
        )
        self.assertEqual(st, 200, res)
        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("devices"), 2)
        self.assertEqual(res.get("endpoints"), 1)
        self.assertEqual(res.get("accounts"), 1)
        self.assertFalse((self.d / "setup-token.txt").exists())

        # Second attempt is refused with 409 because setup is now complete
        st, _ = self.call(
            "POST",
            "/api/auth/setup-restore",
            {"setupToken": setup_tok, "data": b64, "passphrase": passphrase},
            token=False,
        )
        self.assertEqual(st, 409)

        # Sign in with the moved administrator account and verify topology
        st, login = self.call(
            "POST",
            "/api/v34/business/login",
            {"username": "storeadmin", "password": "Store-Move-2027!"},
            token=False,
        )
        self.assertEqual(st, 200, login)
        new_tok = login["token"]

        st, topo = self.call("GET", "/api/topology", headers={"X-Z9-Token": new_tok}, token=False)
        self.assertEqual(st, 200, topo)
        ips = {n["ip"] for n in topo.get("nodes") or []}
        self.assertEqual(ips, {"192.0.2.42", "198.51.100.42"})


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
