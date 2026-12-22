"""Unit tests for the feature router (modules/core/lannoc_router.py)."""
import _paths  # noqa: F401

import contextlib
import io
import types
import unittest
from http import HTTPStatus
from pathlib import Path

import lannoc_router
import route_inventory


class FakeHttp:
    """Stands in for serve_map's request handler: records what the route answered."""

    def __init__(self, body=None, headers=None):
        self.sent = []
        self._body = body
        self.headers = headers or {}

    def _send_json(self, status, payload):
        self.sent.append((int(status), payload))

    def _read_json_body(self, allow_empty=True):
        if self._body is None and not allow_empty:
            raise ValueError("Request body required")
        return self._body

    def _rmm_actor(self, step_up=None):
        return f"admin+{step_up['user']}" if step_up else "admin"


def feature(*routes, name="test_feature"):
    return types.SimpleNamespace(__name__=name, ROUTES=list(routes))


class TestRouter(unittest.TestCase):
    def setUp(self):
        self.enabled = {"dns_zones": True}
        self.step_up_on = False
        self.router = lannoc_router.Router(
            data_dir=lambda: Path("/tmp/z9-test"),
            module_enabled=lambda d, key: self.enabled.get(key, True),
            services={"step_up_available": lambda: self.step_up_on,
                      "verify_step_up": lambda tok: {"user": "ann"} if tok == "good" else None},
        )

    def test_routes_to_handler_with_request(self):
        seen = {}

        def handler(req):
            seen.update(path=req.path, method=req.method, data_dir=req.data_dir, qs=req.qs, body=req.body())
            req.send_result({"ok": True})

        self.router.add(feature(("POST", "/api/x", handler, "dns_zones")))
        http = FakeHttp(body={"a": 1})
        self.assertTrue(self.router.dispatch(http, "POST", "/api/x", {"q": ["1"]}))
        self.assertEqual(seen, {"path": "/api/x", "method": "POST", "data_dir": Path("/tmp/z9-test"),
                                "qs": {"q": ["1"]}, "body": {"a": 1}})
        self.assertEqual(http.sent, [(200, {"ok": True})])

    def test_errors_answer_without_python_words(self):
        def number(req):
            int("abc")

        def broken(req):
            [].get("x")

        def told(req):
            raise ValueError("Pick a device first.")

        self.router.add(feature(("POST", "/api/n", number, None), ("GET", "/api/n", number, None), ("POST", "/api/b", broken, None),
                                ("GET", "/api/b", broken, None), ("POST", "/api/t", told, None)))
        http, log = FakeHttp(), io.StringIO()
        with contextlib.redirect_stderr(log):
            for method, path in (("POST", "/api/n"), ("GET", "/api/n"), ("POST", "/api/b"), ("GET", "/api/b"), ("POST", "/api/t")):
                self.router.dispatch(http, method, path)
        self.assertEqual([(st, p.get("error_key")) for st, p in http.sent],
                         [(400, "errNotANumber"), (400, "errNotANumber"), (400, "errServerLog"), (500, "errServerLog"), (400, None)])
        self.assertEqual(http.sent[4][1]["error"], "Pick a device first.")
        self.assertNotIn("attribute", str(http.sent))
        self.assertIn("[GET /api/b]", log.getvalue())
        self.assertIn("has no attribute 'get'", log.getvalue())

    def test_unknown_route_falls_through(self):
        self.router.add(feature(("GET", "/api/x", lambda r: None, None)))
        http = FakeHttp()
        self.assertFalse(self.router.dispatch(http, "GET", "/api/y"))
        self.assertFalse(self.router.dispatch(http, "POST", "/api/x"))  # same path, other method
        self.assertEqual(http.sent, [])

    def test_switched_off_module_answers_403_without_calling_handler(self):
        called = []
        self.router.add(feature(("GET", "/api/x", lambda r: called.append(1), "dns_zones")))
        self.enabled["dns_zones"] = False
        http = FakeHttp()
        self.assertTrue(self.router.dispatch(http, "GET", "/api/x"))
        self.assertEqual(called, [])
        status, payload = http.sent[0]
        self.assertEqual(status, 403)
        self.assertEqual(payload["error_key"], "moduleDisabled")
        self.assertEqual(payload["module"], "dns_zones")
        # and back on: the handler runs again
        self.enabled["dns_zones"] = True
        self.router.dispatch(FakeHttp(), "GET", "/api/x")
        self.assertEqual(called, [1])

    def test_always_on_route_ignores_switches(self):
        self.enabled = {}
        self.router._module_enabled = lambda d, key: False  # everything off
        self.router.add(feature(("GET", "/api/x", lambda r: r.send(200, {"ok": True}), None)))
        http = FakeHttp()
        self.router.dispatch(http, "GET", "/api/x")
        self.assertEqual(http.sent, [(200, {"ok": True})])

    def test_handler_errors_answer_like_the_legacy_chain(self):
        def boom(req):
            raise RuntimeError("bad input")

        self.router.add(feature(("GET", "/api/g", boom, None), ("POST", "/api/p", boom, None)))
        g, p = FakeHttp(), FakeHttp()
        self.router.dispatch(g, "GET", "/api/g")
        self.router.dispatch(p, "POST", "/api/p")
        self.assertEqual(g.sent, [(500, {"ok": False, "error": "bad input"})])
        self.assertEqual(p.sent, [(400, {"ok": False, "error": "bad input"})])

    def test_missing_body_is_a_400_on_post(self):
        self.router.add(feature(("POST", "/api/p", lambda r: r.body(allow_empty=False), None)))
        http = FakeHttp(body=None)
        self.router.dispatch(http, "POST", "/api/p")
        self.assertEqual(http.sent[0][0], 400)

    def test_send_result_uses_fail_status(self):
        self.router.add(feature(("POST", "/api/p", lambda r: r.send_result({"ok": False}, HTTPStatus.NOT_FOUND), None)))
        http = FakeHttp(body={})
        self.router.dispatch(http, "POST", "/api/p")
        self.assertEqual(http.sent, [(404, {"ok": False})])

    def test_prefix_routes_longest_wins_and_exact_beats_prefix(self):
        hit = []
        self.router.add(feature(
            ("GET", "/api/a/*", lambda r: hit.append("short"), None),
            ("GET", "/api/a/b/*", lambda r: hit.append("long"), None),
            ("GET", "/api/a/b/c", lambda r: hit.append("exact"), None),
        ))
        for path in ("/api/a/x", "/api/a/b/x", "/api/a/b/c"):
            self.router.dispatch(FakeHttp(), "GET", path)
        self.assertEqual(hit, ["short", "long", "exact"])
        self.assertEqual({(r.path, r.prefix) for r in self.router.routes()},
                         {("/api/a/", True), ("/api/a/b/", True), ("/api/a/b/c", False)})

    def test_bad_or_duplicate_routes_are_refused(self):
        self.router.add(feature(("GET", "/api/x", lambda r: None, None), name="first"))
        with self.assertRaisesRegex(ValueError, "already registered by first"):
            self.router.add(feature(("GET", "/api/x", lambda r: None, None), name="second"))
        with self.assertRaisesRegex(ValueError, "unsupported method"):
            self.router.add(feature(("PUT", "/api/y", lambda r: None, None)))
        with self.assertRaisesRegex(ValueError, "must start with"):
            self.router.add(feature(("GET", "api/y", lambda r: None, None)))
        with self.assertRaisesRegex(ValueError, "not callable"):
            self.router.add(feature(("GET", "/api/y", None, None)))

    def test_step_up(self):
        results = []

        def handler(req):
            body = req.body(allow_empty=True)
            ok, stp = req.require_step_up(body, "Fresh step-up needed.", "someStepUpKey")
            if ok:
                results.append(req.actor(stp))
                req.send(200, {"ok": True})

        self.router.add(feature(("POST", "/api/s", handler, None)))
        # step-up not set up: goes on without a token
        self.router.dispatch(FakeHttp(body={}), "POST", "/api/s")
        # set up, no token: 403 with the feature's error key, handler stops
        self.step_up_on = True
        denied = FakeHttp(body={})
        self.router.dispatch(denied, "POST", "/api/s")
        self.assertEqual(denied.sent[0][0], 403)
        self.assertEqual(denied.sent[0][1]["error_key"], "someStepUpKey")
        self.assertTrue(denied.sent[0][1]["step_up_required"])
        # token in the header, then in the body
        self.router.dispatch(FakeHttp(body={}, headers={"X-LanMap-StepUp-Token": "good"}), "POST", "/api/s")
        self.router.dispatch(FakeHttp(body={"step_up_token": "good"}), "POST", "/api/s")
        self.assertEqual(results, ["admin", "admin+ann", "admin+ann"])


class TestEnforcedSwitches(unittest.TestCase):
    def test_a_switch_that_is_not_enforced_stays_open(self):
        import types
        calls = []
        feat = types.SimpleNamespace(__name__="feat", ROUTES=[
            ("GET", "/a", lambda req: (calls.append("a"), req.send(200, {"ok": True})), "stats"),
            ("GET", "/b", lambda req: (calls.append("b"), req.send(200, {"ok": True})), "dns_zones"),
        ])
        r = lannoc_router.add_all(lannoc_router.Router(data_dir=lambda: Path("."), module_enabled=lambda d, k: False,
                                                       enforced_modules={"dns_zones"}), [feat])
        h = FakeHttp()
        self.assertTrue(r.dispatch(h, "GET", "/a"))
        self.assertEqual(h.sent[-1][0], 200)
        self.assertTrue(r.dispatch(h, "GET", "/b"))
        self.assertEqual(h.sent[-1][0], 403)
        self.assertEqual(calls, ["a"])
        self.assertFalse(r.enforces(None))


class TestServeMapRouter(unittest.TestCase):
    def test_every_routed_feature_registers_cleanly(self):
        import serve_map
        for f in serve_map.ROUTED_FEATURES:
            self.assertTrue(getattr(f, "ROUTES", None), f"{f.__name__} has no ROUTES")
        self.assertEqual(len(serve_map.ROUTER.routes()), sum(len(f.ROUTES) for f in serve_map.ROUTED_FEATURES))

    def test_serve_map_services_resolve(self):
        """Services are looked up per request, so a wrong name only fails when a route uses it. Call each one."""
        import serve_map
        svc = serve_map.ROUTER._services
        self.assertEqual(set(svc), {"step_up_available", "verify_step_up", "read_settings", "apply_settings", "update_settings", "notify_alert", "load_topology", "topology_path", "netflow", "save_topology", "local_ai", "run_report_schedule", "raw_integrations", "send_wol", "wol_subnet_override", "ping_one", "is_wan_node", "scan_lock", "app_dir", "topology_loader", "history_payload", "backups", "tls_manager", "verify_admin_pin", "session_summary_ai", "is_pin_enabled", "oidc_enabled", "admin_token_valid", "sign_in", "port", "smart_home", "network_clients", "home_router", "new_macs", "alert_settings", "live_poll_seconds", "stop_event", "log", "caller", "app_version", "build", "shown_settings", "images", "setup_tools", "mac_lookup", "node_macs", "history", "alerts", "device_status_changed", "wan_latency", "new_oauth_state", "take_oauth_state", "forget_new_macs_on_map", "save_runtime_settings", "update_and_apply_settings"})
        state = svc["new_oauth_state"]()("syn", "https://z9.example.com/cb")
        self.assertIsNone(svc["take_oauth_state"]()("other", state))
        self.assertEqual(svc["take_oauth_state"]()("syn", state)[1], "https://z9.example.com/cb")
        self.assertIsNone(svc["take_oauth_state"]()("syn", state))
        self.assertIn("dirigera", svc["smart_home"]())
        self.assertIsInstance(svc["is_pin_enabled"](), bool)
        self.assertIsInstance(svc["oidc_enabled"](), bool)
        self.assertIs(svc["admin_token_valid"]()("syn-not-a-token"), False)
        self.assertIs(svc["sign_in"]()["auth"], serve_map._auth)
        self.assertIsInstance(svc["port"](), int)
        self.assertIsInstance(svc["step_up_available"](), bool)
        self.assertIs(svc["verify_admin_pin"](""), False)
        self.assertTrue(callable(svc["session_summary_ai"]()))
        self.assertIsInstance(svc["read_settings"](), dict)
        self.assertTrue(callable(svc["update_settings"]))
        self.assertIs(svc["apply_settings"](), serve_map._update_settings_and_apply)
        self.assertFalse(svc["verify_step_up"]("not-a-real-token"))
        self.assertIsInstance(svc["topology_path"](), Path)
        self.assertIsNotNone(svc["netflow"]())
        self.assertTrue(callable(svc["save_topology"]()))
        self.assertIsInstance(svc["local_ai"](), dict)
        self.assertTrue(callable(svc["run_report_schedule"]()))
        self.assertIsInstance(svc["raw_integrations"](), dict)
        self.assertIs(svc["send_wol"](), serve_map.send_wol)
        self.assertIsInstance(svc["wol_subnet_override"](), str)
        self.assertIs(svc["ping_one"](), serve_map.ping_one)
        self.assertIs(svc["is_wan_node"](), serve_map.is_wan_node)
        self.assertIs(svc["scan_lock"](), serve_map._scan_lock)
        self.assertEqual(svc["app_dir"](), serve_map.APP_DIR)
        self.assertIs(svc["topology_loader"](), serve_map.load_topology)
        self.assertIs(svc["backups"](), serve_map._backups)
        self.assertIsInstance(svc["history_payload"](), dict)
        from unittest import mock
        with mock.patch.object(serve_map._alerts, "notify") as notify:
            svc["notify_alert"]("baseline_drift", "sw1", "Config Drift: 192.168.50.2", "changed", "2026-12-21T00:00:00Z")
        notify.assert_called_once_with("baseline_drift", "sw1", "Config Drift: 192.168.50.2", "changed", "2026-12-21T00:00:00Z")

    def test_route_modules_are_real_switches(self):
        import serve_map
        import lannoc_modules
        bad = [f"{r.method} {r.path}: {r.module}" for r in serve_map.ROUTER.routes()
               if r.module is not None and r.module not in lannoc_modules.MODULE_KEYS]
        self.assertEqual(bad, [])

    def test_send_bytes_delegates_to_http_and_swallows_broken_pipe(self):
        calls = []

        class _HttpWithSendBytes:
            headers = {}
            def _send_bytes(self, status, ctype, data, extra=None):
                calls.append((status, ctype, data, extra))
            def _send_json(self, status, payload):
                calls.append(("json", status, payload))

        req = lannoc_router.Request(_HttpWithSendBytes(), "GET", "/x", {}, Path("."), {})
        req.send_bytes(200, "application/pdf", b"%PDF", {"X-Test": "1"})
        self.assertEqual(calls, [(200, "application/pdf", b"%PDF", {"X-Test": "1"})])

        class _BrokenPipeHttp:
            headers = {}
            class _W:
                def write(self, _):
                    raise BrokenPipeError("client gone")
            wfile = _W()
            def send_response(self, _): pass
            def send_header(self, *_): pass
            def end_headers(self): pass
            def _send_json(self, status, payload):
                raise AssertionError(f"Should not send JSON after BrokenPipe: {status} {payload}")

        r = lannoc_router.Router(lambda: Path("."), lambda _d, _m: True)
        class _Mod:
            ROUTES = [("GET", "/api/bin", lambda rq: rq.send_bytes(200, "text/plain", b"hi"), None)]
        r.add(_Mod)
        self.assertTrue(r.dispatch(_BrokenPipeHttp(), "GET", "/api/bin"))


class TestInventoryCatchesLoss(unittest.TestCase):
    """The route inventory must notice a route that disappears (the other direction of the snapshot test)."""

    def test_a_removed_route_is_reported(self):
        snapshot = route_inventory.read_snapshot()
        current = route_inventory.all_routes()
        self.assertTrue(snapshot <= current)
        victim = next(iter(sorted(current)))
        self.assertEqual(snapshot - (current - {victim}), {victim} & snapshot)
        self.assertIn(victim, snapshot)


if __name__ == "__main__":
    unittest.main()
