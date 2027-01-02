"""Business Mode routes (/api/v34/business/*, login/logout excepted) answered by business_mode.ROUTES through
the router, against a throwaway SQLite database and synthetic users (both directions)."""
import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import business_mode as bm
import z9_router


class Headers(dict):
    def get(self, k, default=None):
        return super().get(k, default)


class FakeHttp:
    def __init__(self, body=None, token="", admin=True):
        self._report_admin_ok = lambda: admin
        self.sent = []
        self._body = body
        self.headers = Headers({"X-Z9-Token": token} if token else {})

    def _send_json(self, status, payload):
        self.sent.append((int(status), payload))

    def _read_json_body(self, allow_empty=True):
        if self._body is None and not allow_empty:
            raise ValueError("Empty request body")
        return self._body


class BusinessModeRouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_bm_routes_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.saved = {}
        no_folder = mock.patch.object(bm, "local_dir", None)  # another test of this run may have started a server
        no_folder.start()
        self.addCleanup(no_folder.stop)

        def update(mut):
            cur = dict(self.saved)
            res = mut(cur)
            self.saved = cur
            return res
        self.router = z9_router.Router(data_dir=lambda: self.d, module_enabled=lambda d, k: True, services={
            "read_settings": lambda: dict(self.saved), "update_settings": update,
            "load_topology": lambda: {"nodes": [{"id": "n1", "label": "Synthetic NAS"}], "links": []},
        })
        self.router.add(bm)

    def call(self, method, path, body=None, token="", admin=True):
        http = FakeHttp(body, token, admin)
        self.assertTrue(self.router.dispatch(http, method, path, {}), path)
        return http.sent[-1]

    def test_the_picked_encryption_is_used_by_every_step(self):
        """Test, migrate and the check before Business Mode is turned on open the same connection."""
        dsn, used = "postgresql://synthetic:pw@db.example.test:5432/lanmap", []
        with mock.patch.object(bm, "test_pg_connection", lambda d: used.append(d) or {"ok": True}), \
                mock.patch.object(bm, "migrate_json_to_pg", lambda cur, topo, override_dsn="": used.append(override_dsn) or {"ok": True}), \
                mock.patch.object(bm, "check_ready", used.append), mock.patch("z9_data_store.copy_records"):
            for path in ("test", "migrate", "config"):
                st, res = self.call("POST", f"/api/v34/business/{path}", {"dsn": dsn, "tlsMode": "verify-full", "enabled": True})
                self.assertEqual(st, 200, res)
        self.assertEqual(used, [bm.apply_tls_mode(dsn, "verify-full")] * 3)
        self.assertNotEqual(used[0], dsn)
        self.assertEqual(self.saved["businessMode"]["dsn"], used[0])

    def test_config_users_sessions_and_prefs(self):
        dsn = "sqlite://" + str(self.d / "bm.db").replace("\\", "/")
        # turning it on before anyone can sign in would lock everyone out
        st, res = self.call("POST", "/api/v34/business/config", {"dsn": dsn, "enabled": True})
        self.assertEqual((st, res["error_key"], self.saved), (400, "bmErrNotReady", {}))
        self.assertTrue(self.call("POST", "/api/v34/business/migrate", {"dsn": dsn})[1]["ok"])
        st, res = self.call("POST", "/api/v34/business/config", {"dsn": dsn, "enabled": True, "sessionTtlHours": 0})
        self.assertEqual((st, res["config"]["engine"], res["config"]["sessionTtlHours"]), (200, "sqlite", 24))
        self.assertEqual(self.call("GET", "/api/v34/business/config")[1]["config"]["hasDsn"], True)
        self.assertTrue(self.call("POST", "/api/v34/business/test", {})[1]["ok"])
        self.assertTrue(self.call("POST", "/api/v34/business/migrate", {})[1]["ok"])
        groups = self.call("GET", "/api/v34/business/users")[1]["groups"]
        gid = next(g["id"] for g in groups if g["name"] == "Viewers")
        st, res = self.call("POST", "/api/v34/business/users", {"username": "synthetic.viewer", "password": "Synthetic-pass-1", "groupIds": [gid]})
        self.assertEqual(st, 200, res)
        self.assertEqual(self.call("POST", "/api/v34/business/users", {"username": ""})[0], 400)

        tok = bm.login_user(self.saved, "synthetic.viewer", "Synthetic-pass-1")["token"]
        st, me = self.call("GET", "/api/v34/business/me", token=tok)
        self.assertEqual((me["enabled"], me["user"]["username"]), (True, "synthetic.viewer"))
        st, res = self.call("POST", "/api/v34/business/prefs", {"lang": "sv", "dateFormat": "ymd", "panel": "left"}, token=tok)
        self.assertEqual(st, 200)
        self.assertEqual(self.call("GET", "/api/v34/business/prefs", token=tok)[1]["prefs"], {"lang": "sv", "dateFormat": "ymd", "panel": "left"})
        self.assertEqual(self.call("POST", "/api/v34/business/prefs", {"timeFormat": "25h"}, token=tok)[0], 400)
        self.assertEqual(self.call("POST", "/api/v34/business/prefs", {"lang": "sv"})[0], 401)
        self.assertEqual(self.call("GET", "/api/v34/business/prefs")[1]["prefs"], {})

        sess = self.call("GET", "/api/v34/business/sessions")[1]["sessions"]
        prefix = next(x["token_prefix"] for x in sess if x["username"] == "synthetic.viewer")
        self.assertEqual(self.call("POST", "/api/v34/business/sessions/revoke", {"tokenPrefix": prefix})[0], 200)
        self.assertIsNone(self.call("GET", "/api/v34/business/me", token=tok)[1]["user"])
        uid = next(u["id"] for u in self.call("GET", "/api/v34/business/users")[1]["users"] if u["username"] == "synthetic.viewer")
        self.assertEqual(self.call("POST", "/api/v34/business/users/delete", {"id": uid})[0], 200)
        self.assertNotIn("synthetic.viewer", [u["username"] for u in self.call("GET", "/api/v34/business/users")[1]["users"]])

    def start(self):
        """Business Mode with its admin, and an empty Viewer account; returns {group name: id}."""
        dsn = "sqlite://" + str(self.d / "bm.db").replace("\\", "/")
        bm.migrate_json_to_pg({}, {"nodes": [], "links": []}, override_dsn=dsn)
        self.assertEqual(self.call("POST", "/api/v34/business/config", {"dsn": dsn, "enabled": True})[0], 200)
        groups = {g["name"]: g["id"] for g in self.users()["groups"]}
        self.assertEqual(self.save(username="syn.viewer", password="Synthetic-pass-1", groupIds=[groups["Viewers"]])[0], 200)
        return groups

    def users(self):
        return self.call("GET", "/api/v34/business/users")[1]

    def user(self, name):
        return next(u for u in self.users()["users"] if u["username"] == name)

    def save(self, token="", **body):
        return self.call("POST", "/api/v34/business/users", body, token=token)

    def test_changing_an_account_keeps_what_is_not_sent(self):
        self.start()
        before = self.user("admin")
        self.assertEqual(self.save(username="admin", password="Synthetic-pass-2")[0], 200)
        after = self.user("admin")
        self.assertEqual((after["display_name"], after["groupIds"], after["is_active"]), (before["display_name"], before["groupIds"], before["is_active"]))
        self.assertIn("users:manage", bm.login_user(self.saved, "admin", "Synthetic-pass-2")["user"]["permissions"])

    def test_the_last_administrator_stays(self):
        groups = self.start()
        for change in ({"groupIds": []}, {"groupIds": [groups["Viewers"]]}, {"isActive": False}):
            st, res = self.save(username="admin", **change)
            self.assertEqual((st, res["error_key"]), (400, "bmErrLastAdmin"), change)
        self.assertEqual(self.save(username="syn.boss", password="Synthetic-pass-3", groupIds=self.user("admin")["groupIds"])[0], 200)
        self.assertEqual(self.save(username="admin", isActive=False)[0], 200)
        st, res = self.call("POST", "/api/v34/business/users/delete", {"id": self.user("syn.boss")["id"]})
        self.assertEqual((st, res["error_key"]), (400, "bmErrLastAdmin"))

    def test_refused_accounts(self):
        self.start()
        for want, body in (("bmErrNeedPw", {"username": "syn.new"}), ("bmErrNeedName", {"username": " "}), ("bmErrNameTaken", {"username": "SYN.Viewer", "password": "x"}),
                           ("bmErrNoUser", {"username": "syn.viewer", "groupIds": [9999]}), ("helpErrAdminPwNotAllowed", {"username": "admin", "password": "admin"})):
            st, res = self.save(**body)
            self.assertEqual((st, res["error_key"]), (400, want))
        self.assertTrue(self.user("syn.viewer")["groupIds"])  # the refused change did not take the groups away
        for uid, want in ((9999, "bmErrNoUser"), (self.user("admin")["id"], "bmErrAdminDelete")):
            st, res = self.call("POST", "/api/v34/business/users/delete", {"id": uid})
            self.assertEqual((st, res["error_key"]), (400, want))

    def test_a_new_password_ends_the_other_sessions(self):
        self.start()
        mine, other = (bm.login_user(self.saved, "syn.viewer", "Synthetic-pass-1")["token"] for _ in range(2))
        self.assertEqual(self.save(token=mine, username="syn.viewer", password="Synthetic-pass-4")[0], 200)
        self.assertEqual([bool(bm.get_session_user(self.saved, tok)) for tok in (mine, other)], [True, False])
        self.assertEqual(self.save(username="syn.viewer", isActive=False)[0], 200)
        self.assertFalse(bm.get_session_user(self.saved, mine))

    def test_readers_do_not_see_accounts_sessions_or_the_database(self):
        self.start()
        tok = bm.login_user(self.saved, "syn.viewer", "Synthetic-pass-1")["token"]
        self.assertEqual(self.call("GET", "/api/v34/business/users", token=tok, admin=False)[0], 403)
        self.assertEqual(self.call("GET", "/api/v34/business/config", token=tok, admin=False)[1]["config"]["dsnMasked"], "")
        st, res = self.call("GET", "/api/v34/business/sessions", token=tok, admin=False)
        self.assertTrue(st == 403 or not res["sessions"], res)
        self.assertEqual(self.call("GET", "/api/v34/business/users", token=tok)[0], 200)  # an administrator does

    def test_no_password_in_the_masked_address(self):
        for dsn in ("postgresql://syn:se@cr@et@127.0.0.1/z9", "postgresql://syn@127.0.0.1/z9?password=secret&sslmode=prefer", "mssql://sa:secret@127.0.0.1/z9?Pwd=cret"):
            shown = bm.get_business_public_config({"businessMode": {"dsn": dsn}})["dsnMasked"]
            self.assertNotIn("cr", shown, dsn)
            self.assertIn("127.0.0.1/z9", shown)

    def test_list_errors_stay_400_not_500(self):
        # no database configured: the list GETs answered 400 before the move, and still do
        for path in ("/api/v34/business/users", "/api/v34/business/sessions"):
            st, res = self.call("GET", path)
            self.assertEqual((st, res["ok"]), (400, False), path)


if __name__ == "__main__":
    unittest.main()
