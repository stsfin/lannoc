"""Business Mode's first admin gets a random password, shown once; the old default "admin" is refused
(synthetic SQLite databases, new installs and an older one that still has admin / admin)."""
import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path

import business_mode as bm


class AdminPasswordTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_bm_pw_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def _saved(self, name="bm.db"):
        return {"businessMode": {"enabled": True, "dsn": "sqlite://" + str(self.d / name).replace("\\", "/")}}

    def test_first_migration_makes_a_random_password_shown_once(self):
        saved = self._saved()
        first = bm.migrate_json_to_pg(saved, {"nodes": [], "links": []})
        pw = first["defaultPassword"]
        self.assertEqual(first["defaultUser"], "admin")
        self.assertNotEqual(pw, "admin")
        self.assertGreaterEqual(len(pw), 16)
        self.assertTrue(bm.login_user(saved, "admin", pw)["token"])
        with self.assertRaises(ValueError):
            bm.login_user(saved, "admin", "admin")
        again = bm.migrate_json_to_pg(saved, {"nodes": [], "links": []})
        self.assertNotIn("defaultPassword", again, "a second migration shows no password")
        self.assertFalse(bm.list_users_and_groups(saved)["adminHasDefaultPassword"])
        other = bm.migrate_json_to_pg(self._saved("other.db"), {"nodes": [], "links": []})
        self.assertNotEqual(other["defaultPassword"], pw)

    def test_old_install_with_admin_admin_is_refused_until_changed(self):
        saved = self._saved()
        bm.migrate_json_to_pg(saved, {"nodes": [], "links": []})
        with bm.open_db_client(saved["businessMode"]["dsn"]) as pg:  # how older versions left it
            pg.query(f"UPDATE lanmap_users SET password_hash = {bm.sql_lit(bm._hash_password('admin'))} WHERE username = 'admin';")
        self.assertTrue(bm.list_users_and_groups(saved)["adminHasDefaultPassword"])
        with self.assertRaises(ValueError) as cm:
            bm.login_user(saved, "admin", "admin")
        self.assertEqual(str(cm.exception), bm.DEFAULT_ADMIN_PW_REFUSED)
        with self.assertRaises(ValueError) as cm:
            bm.upsert_user(saved, {"username": "admin", "password": "admin"})
        self.assertEqual(str(cm.exception), bm.ADMIN_PW_NOT_ALLOWED)
        bm.upsert_user(saved, {"username": "admin", "password": "Synthetic-new-pass-1"})
        self.assertFalse(bm.list_users_and_groups(saved)["adminHasDefaultPassword"])
        self.assertTrue(bm.login_user(saved, "admin", "Synthetic-new-pass-1")["token"])
        sess = bm.list_sessions_and_audit(saved)
        self.assertIn("auth.login_refused_default_password", str(sess))

    def test_other_users_may_still_use_any_password(self):
        saved = self._saved()
        bm.migrate_json_to_pg(saved, {"nodes": [], "links": []})
        bm.upsert_user(saved, {"username": "synthetic.user", "password": "admin"})
        self.assertTrue(bm.login_user(saved, "synthetic.user", "admin")["token"])
        with self.assertRaises(ValueError) as cm:
            bm.login_user(saved, "admin", "wrong")
        self.assertEqual(str(cm.exception), "Invalid username or password")


if __name__ == "__main__":
    unittest.main()
