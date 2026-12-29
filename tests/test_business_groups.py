"""Tests for Business Mode custom security groups create, update, lockout guard, and delete."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import business_mode as bm  # noqa: E402


class BusinessSecurityGroupsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dsn = f"sqlite:///{Path(self.tmp.name) / 'bm.db'}"
        self.saved = {"businessMode": {"enabled": True, "dsn": self.dsn}}
        bm.migrate_json_to_pg(self.saved, {"nodes": [], "links": []})

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_create_edit_and_delete_custom_group(self) -> None:
        res = bm.upsert_group(
            self.saved,
            {"name": "Helpdesk L1", "description": "Read + power", "permissions": ["map:read", "devices:power", "bogus:perm"]},
            actor="admin",
        )
        self.assertTrue(res["ok"])
        gid = res["id"]

        listed = bm.list_users_and_groups(self.saved)["groups"]
        hd = next(g for g in listed if g["id"] == gid)
        self.assertEqual(hd["name"], "Helpdesk L1")
        self.assertEqual(hd["permissions"], ["map:read", "devices:power"])

        # Edit existing group permissions
        bm.upsert_group(
            self.saved,
            {"name": "Helpdesk L1", "description": "Read + audit", "permissions": ["map:read", "audit:read"]},
            actor="admin",
        )
        hd2 = next(g for g in bm.list_users_and_groups(self.saved)["groups"] if g["id"] == gid)
        self.assertEqual(hd2["permissions"], ["map:read", "audit:read"])
        self.assertEqual(hd2["description"], "Read + audit")

        # Delete custom group
        self.assertTrue(bm.delete_group(self.saved, gid, actor="admin")["ok"])
        self.assertFalse(any(g["id"] == gid for g in bm.list_users_and_groups(self.saved)["groups"]))

    def test_administrators_group_is_protected_against_lockout_and_delete(self) -> None:
        with self.assertRaises(ValueError):
            bm.upsert_group(self.saved, {"name": "Administrators", "permissions": ["map:read"]})
        with self.assertRaises(ValueError):  # without it nobody counts as an administrator any more, and the first setup comes up
            bm.upsert_group(self.saved, {"name": "Administrators", "permissions": ["map:read", "users:manage"]})
        self.assertTrue(bm.has_administrator(self.saved))
        admins = next(g for g in bm.list_users_and_groups(self.saved)["groups"] if g["name"] == "Administrators")
        with self.assertRaises(ValueError):
            bm.delete_group(self.saved, admins["id"])

    def test_the_group_of_the_last_administrator_keeps_its_rights(self) -> None:
        both = ["users:manage", "settings:write"]
        gid = bm.upsert_group(self.saved, {"name": "Leads", "permissions": both})["id"]
        with bm._open_accounts(self.saved) as pg:
            pg.query("DELETE FROM lanmap_user_groups;")
        bm.upsert_user(self.saved, {"username": "syn-lead", "password": "Synthetic-pass-1", "groupIds": [gid]})
        with self.assertRaises(ValueError):
            bm.upsert_group(self.saved, {"name": "Leads", "permissions": ["map:read"]})
        with self.assertRaises(ValueError):
            bm.delete_group(self.saved, gid)
        with bm._open_accounts(self.saved) as pg:
            self.assertEqual(len(bm._administrators(pg)), 1)
        other = bm.upsert_group(self.saved, {"name": "Other leads", "permissions": both})["id"]
        bm.upsert_user(self.saved, {"username": "syn-two", "password": "Synthetic-pass-1", "groupIds": [other]})
        self.assertTrue(bm.delete_group(self.saved, gid)["ok"])


if __name__ == "__main__":
    unittest.main()
