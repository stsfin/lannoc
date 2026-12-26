"""Quarantine: what is asked of a MikroTik router and a UniFi console (both made up here), and when a confirmation is needed."""
from __future__ import annotations

import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_quarantine_list as ql
import lannoc_unifi
from lannoc_common import KeyedError
from live_server import LiveServerCase

ROUTER = {"routeros": {"enabled": True, "devices": [{"id": "ros-1", "host": "192.0.2.1", "port": 443, "https": True, "user": "admin", "password": "pw"}]}}
RULE = {"chain": "forward", "action": "drop", "src-address-list": "z9-quarantine", "disabled": "false"}


class FakeRouter:
    """The address list and the firewall rules of a MikroTik router, as its REST interface shows them."""

    def __init__(self, *rules):
        self.rules, self.entries, self.calls, self.broken = list(rules), [], [], False

    def __call__(self, d, method, path, body=None):
        self.calls.append((method, path))
        if self.broken:
            raise OSError("no route to host")
        if method == "GET" and path == "filter":
            return list(self.rules)
        if method == "GET" and path == "raw":
            return []
        if method == "GET" and path.startswith("address-list"):
            return [dict(e) for e in self.entries]
        if method == "PUT" and path == "address-list":
            assert not any(e["address"] == body["address"] for e in self.entries), "RouterOS refuses an entry that it has"
            self.entries.append({".id": "*99", **body, "disabled": "false"})
            return self.entries[-1]
        if method == "DELETE":
            self.entries = [e for e in self.entries if not path.endswith(e[".id"])]
            return {}
        raise AssertionError(f"Unexpected RouterOS call: {method} {path}")


class TestQuarantineList(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def router(self, *rules):
        r = FakeRouter(*rules)
        patch = mock.patch.object(ql, "_ros", side_effect=r)
        patch.start()
        self.addCleanup(patch.stop)
        return r

    def put(self, target="192.0.2.77", saved=ROUTER, **kw):
        return ql.quarantine_host(saved, self.d, target, **kw)

    def test_a_router_without_a_rule_for_the_list_does_not_count_as_blocked(self):
        for rules in ((), ({**RULE, "disabled": "true"},), ({**RULE, "action": "accept"},), ({**RULE, "src-address-list": "other"},), ({**RULE, "chain": "input"},)):
            r = self.router(*rules)
            res = self.put(enforce=True)
            self.assertFalse(res["blocked"], rules)
            self.assertEqual(res["errors"][0]["error_key"], "v50QuarNoRule")
            self.assertEqual(r.entries, [])

    def test_an_entry_that_the_router_has_already_is_not_added_twice(self):
        r = self.router(RULE)
        r.entries.append({".id": "*1", "list": "z9-quarantine", "address": "192.0.2.77", "disabled": "false"})
        self.assertTrue(self.put(enforce=True)["blocked"])
        self.assertEqual(len(r.entries), 1)

    def test_listing_a_blocked_device_again_keeps_it_blocked(self):
        self.router(RULE)
        self.put(enforce=True)
        self.assertTrue(self.put(reason="again")["blocked"])
        self.assertTrue(ql.list_quarantined(self.d)[0]["blocked"])
        self.assertTrue(ql.is_blocked(self.d, None, "192.0.2.77"))

    def test_a_device_that_could_not_be_let_in_stays_on_the_list(self):
        r = self.router(RULE)
        self.put(enforce=True)
        r.broken = True
        with self.assertRaises(KeyedError) as e:
            self.put(release=True)
        self.assertEqual((e.exception.key, e.exception.params["host"]), ("v50QuarFree", "192.0.2.1"))
        self.assertTrue(ql.list_quarantined(self.d)[0]["blocked"])
        r.broken = False
        self.assertEqual(self.put(release=True)["quarantined"], [])
        self.assertEqual(r.entries, [])

    def test_z9_and_the_router_are_never_blocked(self):
        r = self.router(RULE)
        for own in ("192.0.2.1", "127.0.0.1"):
            with self.assertRaises(KeyedError) as e:
                self.put(own, enforce=True)
            self.assertEqual(e.exception.key, "v50QuarOwnErr")
        self.assertEqual((r.calls, ql.list_quarantined(self.d)), ([], []))

    def test_an_ipv6_address_is_not_sent_to_the_ipv4_list(self):
        r = self.router(RULE)
        self.assertFalse(self.put("2001:db8::7", enforce=True)["blocked"])
        self.assertEqual(r.calls, [])

    def test_unifi_blocks_by_mac_and_is_asked_whether_it_did(self):
        blocked, asked = set(), []

        class Console(lannoc_unifi.UnifiConsole):
            def __init__(self, *a, **kw):
                self._site = "default"

            def _ask_root(self, path, body=None, method="PUT"):
                asked.append((method if body is not None else "GET", path, (body or {}).get("cmd")))
                if path == "s/default/cmd/stamgr":
                    (blocked.add if body["cmd"] == "block-sta" else blocked.discard)(body["mac"])
                    return []
                return [{"mac": "02:00:00:00:00:07", "blocked": "02:00:00:00:00:07" in blocked}]

        saved = {"asus": {"enabled": True, "routerType": "unifi", "host": "192.0.2.9", "port": 443, "https": True, "user": "admin", "password": "pw"}}
        with mock.patch.object(lannoc_unifi, "UnifiConsole", Console):
            res = self.put("02:00:00:00:00:07", saved, enforce=True)
            self.assertTrue(res["blocked"], res)
            self.assertEqual(asked, [("POST", "s/default/cmd/stamgr", "block-sta"), ("GET", "s/default/rest/user", None)])
            self.put("02:00:00:00:00:07", saved, release=True)
        self.assertEqual((blocked, ql.list_quarantined(self.d)), (set(), []))


class TestQuarantineRoutes(LiveServerCase):
    def test_blocking_and_letting_in_again_need_a_confirmation(self) -> None:
        router = FakeRouter(RULE)
        self.sm._update_settings_and_apply(lambda s: s.update(ROUTER))
        with mock.patch.object(ql, "_ros", side_effect=router):
            st, prev = self.call("POST", "/api/v50/quarantine/preview", {"target": "192.0.2.77"})
            self.assertEqual((st, prev["plan"]), (200, [{"kind": "routeros", "host": "192.0.2.1", "address": "192.0.2.77"}]))
            self.assertEqual(self.call("POST", "/api/v50/quarantine", {"target": "192.0.2.77", "enforce": True})[0], 403)
            self.assertEqual(router.calls, [])
            tok = self.call("POST", "/api/v56/rmm-agent/step-up", {"pin": "live-test-pin-1"})[1]["step_up_token"]
            st, res = self.call("POST", "/api/v50/quarantine", {"target": "192.0.2.77", "enforce": True, "step_up_token": tok})
            self.assertEqual((st, res["blocked"], len(router.entries)), (200, True, 1), res)
            # also without "enforce", since the device is blocked
            self.assertEqual(self.call("POST", "/api/v50/quarantine", {"target": "192.0.2.77", "release": True})[0], 403)
            self.assertEqual(len(router.entries), 1)
            st, res = self.call("POST", "/api/v50/quarantine", {"target": "192.0.2.77", "release": True, "step_up_token": tok})
            self.assertEqual((st, res["quarantined"], router.entries), (200, [], []))


if __name__ == "__main__":
    unittest.main()
