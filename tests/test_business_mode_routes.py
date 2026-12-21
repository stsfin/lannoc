"""Business Mode routes (/api/v34/business/*, login/logout excepted) answered by business_mode.ROUTES through
the router, against a throwaway SQLite database and synthetic users (both directions)."""
import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path

import business_mode as bm
import lannoc_router


class Headers(dict):
    def get(self, k, default=None):
        return super().get(k, default)


class FakeHttp:
    def __init__(self, body=None, token=""):
        self.sent = []
        self._body = body
        self.headers = Headers({"X-LanMap-Token": token} if token else {})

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

        def update(mut):
            cur = dict(self.saved)
            res = mut(cur)
            self.saved = cur
            return res
        self.router = lannoc_router.Router(data_dir=lambda: self.d, module_enabled=lambda d, k: True, services={
            "read_settings": lambda: dict(self.saved), "update_settings": update,
            "load_topology": lambda: {"nodes": [{"id": "n1", "label": "Synthetic NAS"}], "links": []},
        })
        self.router.add(bm)

    def call(self, method, path, body=None, token=""):
        http = FakeHttp(body, token)
        self.assertTrue(self.router.dispatch(http, method, path, {}), path)
        return http.sent[-1]

    def test_login_and_logout_stay_in_serve_map(self):
        paths = {p for _m, p, *_ in bm.ROUTES}
        self.assertEqual(len(bm.ROUTES), 13)
        self.assertNotIn("/api/v34/business/login", paths)
        self.assertNotIn("/api/v34/business/logout", paths)

    def test_config_users_sessions_and_prefs(self):
        dsn = "sqlite://" + str(self.d / "bm.db").replace("\\", "/")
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

    def test_list_errors_stay_400_not_500(self):
        # no database configured: the list GETs answered 400 before the move, and still do
        for path in ("/api/v34/business/users", "/api/v34/business/sessions"):
            st, res = self.call("GET", path)
            self.assertEqual((st, res["ok"]), (400, False), path)


if __name__ == "__main__":
    unittest.main()
