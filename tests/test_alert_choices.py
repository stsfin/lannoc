"""Everybody chooses which alerts reach their own phone and browsers, and an account that is off or gone gets none (synthetic people)."""
import _paths  # noqa: F401
import unittest
from unittest import mock

import business_mode as bm
import z9_alert_choices as choices
import z9_alert_followup as follow
import z9_android_companion as phones
import z9_mobile_push as push
import z9_webpush as browsers
from z9_common import read_json, write_json
from live_server import LiveServerCase

PW = "Made-up-pass-1"
ALERTS = "/api/v90/account/alerts"


class AlertChoiceTests(LiveServerCase):
    def setUp(self) -> None:
        self.saved = self.sm._read_settings_file()
        groups = {g["name"]: g["id"] for g in bm.list_users_and_groups(self.saved)["groups"]}
        self.admins, self.viewers = groups["Administrators"], groups["Viewers"]
        self.ids = {}
        for name, gid in (("mia", self.admins), ("tom", self.admins), ("vera", self.viewers)):
            self.ids[name] = bm.upsert_user(self.saved, {"username": name, "password": PW, "groupIds": [gid], "isActive": True})["id"]
        write_json(browsers._subs_path(self.d), [{"id": f"wp-{n}", "actor": n, "endpoint": f"https://push.example/{n}"} for n in ("mia", "tom")])
        write_json(phones._devices_path(self.d), {"devices": [{"id": f"and_{n}", "actor": n, "tokenHash": n, "confirms": True} for n in ("mia", "tom")]})
        (self.d / "profiles.json").unlink(missing_ok=True)
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: [cur.pop(k, None) for k in ("v43Push", "alertRouting")])
        self.sm._auth_throttle._state.clear()

    def as_user(self, name: str, method: str, path: str, body=None):
        token = bm.login_user(self.saved, name, PW)["token"]
        return self.call(method, path, body, token=False, headers={"X-Z9-Token": token})

    def pushed_to(self, kind: str, saved: dict | None = None) -> tuple[set, set]:
        """Whose browsers and whose phones get this kind."""
        got: tuple[set, set] = (set(), set())
        listens = choices.listener(self.d, saved or self.saved, kind)

        def send(_d, _payload, only=None, **_kw):
            got[0].update(s["actor"] for s in browsers._load_subs(self.d) if only(s))
            return {"sent": len(got[0]), "errors": []}
        with mock.patch.object(browsers, "send_webpush", side_effect=send), mock.patch.object(phones, "_RECENT_EVENTS", []) as events:
            push.send_to_people(self.d, "Title", "Text", 4, listens)
            got[1].update(d["actor"] for d in phones._load_devices(self.d) for ev in events if phones._is_for(ev, d))
        return got

    def test_only_who_wants_it_gets_it(self) -> None:
        self.assertEqual(self.pushed_to("outage"), ({"mia", "tom"}, {"mia", "tom"}))
        st, res = self.as_user("mia", "POST", ALERTS, {"choices": {"outage": False}})
        self.assertEqual((st, res["choices"]["outage"], res["choices"]["drift"]), (200, False, True))
        self.assertEqual(self.pushed_to("outage"), ({"tom"}, {"tom"}))
        self.assertEqual(self.pushed_to("drift"), ({"mia", "tom"}, {"mia", "tom"}))
        self.as_user("mia", "POST", ALERTS, {"choices": {"drift": False}})  # one choice leaves the others
        self.assertFalse(self.as_user("mia", "GET", ALERTS)[1]["choices"]["outage"])
        self.assertTrue(self.as_user("tom", "GET", ALERTS)[1]["choices"]["outage"])

    def test_who_has_not_chosen_keeps_what_was_set_before(self) -> None:
        old = {**self.saved, "alertRouting": {"events": {"sslExpiry": False}}, "v43Push": {"notifyFlowTrigger": False, "notifyRogueArp": False}}
        want = choices.chooser(self.d, old)
        self.assertEqual([want("mia", "sslExpiry"), want("mia", "flow"), want("mia", "unknownMac"), want("mia", "unknownMac", on_page=True)], [False, False, True, False])
        self.as_user("mia", "POST", ALERTS, {"choices": {"sslExpiry": True}})
        self.assertEqual(self.pushed_to("sslExpiry", old)[0], {"mia"})  # the card in Settings is only for the shared channels
        self.assertFalse(follow.shared_push_wants(self.d, old, "sslExpiry"))
        self.assertTrue(follow.push_wants(self.d, old, "sslExpiry"))

    def test_open_pages_show_everybody_their_own(self) -> None:
        self.sm._page_alert("critical_offline", "Synthetic NAS")
        self.as_user("vera", "POST", ALERTS, {"choices": {"outage": False}})
        inbox = lambda who, path="/api/v43/push/config": self.as_user(who, "GET", path)[1]
        self.assertEqual([len(inbox(w)["inbox"]) for w in ("mia", "vera")], [1, 0])
        self.assertEqual([len(inbox(w, "/api/v43/quick-actions")["push"]["inbox"]) for w in ("mia", "vera")], [1, 0])
        tickets = ["pageAlertTktNew", "pageAlertMention", "pageAlertTktBack"]
        self.assertEqual([inbox(w)["alsoPushed"] for w in ("mia", "vera")], [["pageAlertOffline", *tickets], tickets])
        self.as_user("mia", "POST", "/api/v43/push/test", {"title": "Mine"})
        self.assertEqual([[e["title"] for e in inbox(w)["inbox"]][0] for w in ("mia", "tom")], ["Mine", "Synthetic NAS is offline"])

    def test_who_is_no_administrator_gets_only_tickets(self) -> None:
        write_json(browsers._subs_path(self.d), [{"id": f"wp-{n}", "actor": n, "endpoint": f"https://push.example/{n}"} for n in ("mia", "vera")])
        write_json(phones._devices_path(self.d), {"devices": [{"id": "and_v", "actor": "vera", "tokenHash": "v", "signInOnly": True}, {"id": "and_m", "actor": "mia", "tokenHash": "m"}]})
        for kind in choices.KINDS:
            want = {"mia", "vera"} if kind in ("ticketNew", "ticket") else {"mia"}
            self.assertEqual(self.pushed_to(kind), (want, want), kind)
        self.as_user("vera", "POST", ALERTS, {"choices": {"ticketNew": False}})
        self.assertEqual(self.pushed_to("ticketNew"), ({"mia"}, {"mia"}))
        bm.upsert_user(self.saved, {"username": "vera", "isActive": False})
        self.assertEqual(self.pushed_to("ticket"), ({"mia"}, {"mia"}))

    def test_everybody_signs_up_and_removes_their_own_browsers(self) -> None:
        d, x, y = browsers.generate_p256_key()
        keys = {"p256dh": browsers.b64u(browsers._encode_p256_uncompressed(x, y)), "auth": browsers.b64u(b"s" * 16)}
        api = lambda who, path, body=None: self.as_user(who, "GET" if body is None else "POST", "/api/v62/webpush/" + path, body)
        for bad in ("https://192.0.2.7/x", "http://fcm.googleapis.com/x", "https://fcm.googleapis.com:8443/x", "https://a@fcm.googleapis.com/x", "https://googleapis.com.example/x", "https://[x"):
            st, res = api("vera", "subscribe", {"subscription": {"endpoint": bad, "keys": keys}})
            self.assertEqual((st, res.get("error_key")), (400, "webPushErrService"), bad)
        st, res = api("vera", "subscribe", {"subscription": {"endpoint": "https://fcm.googleapis.com/syn", "keys": keys}, "confirms": True})
        self.assertEqual(st, 200, res)
        self.assertEqual([(s["actor"], s["confirms"]) for s in api("vera", "subscriptions")[1]["subscriptions"]], [("vera", False)])
        self.assertEqual(len(api("mia", "subscriptions")[1]["subscriptions"]), 3)
        with mock.patch.object(browsers, "send_webpush", side_effect=lambda _d, _p, only: {"ok": True, "to": [s["actor"] for s in browsers._load_subs(self.d) if only(s)]}):
            self.assertEqual(api("vera", "test", {})[1]["to"], ["vera"])
        self.assertEqual([api("vera", "unsubscribe", {"id": i})[0] for i in ("wp-mia", "nothing", res["id"])], [403, 403, 200])
        with mock.patch.object(browsers, "_MOST_OF_ONE", 0):
            self.assertEqual(api("vera", "subscribe", {"endpoint": "https://fcm.googleapis.com/syn", "keys": keys})[0], 400)

    def test_tests_reach_only_who_asks(self) -> None:
        self.sm._page_alert("critical_offline", "Synthetic NAS")
        for _ in range(30):
            self.assertEqual(self.as_user("vera", "POST", "/api/v43/push/test", {"title": "Mine"})[0], 200)
        inbox = lambda who: [e["title"] for e in self.as_user(who, "GET", "/api/v43/push/config")[1]["inbox"]]
        self.assertEqual((inbox("vera"), inbox("mia")), (["Mine", "Synthetic NAS is offline"], ["Synthetic NAS is offline"]))
        with mock.patch.object(phones, "_RECENT_EVENTS", []) as events:
            self.assertEqual(self.as_user("vera", "POST", "/api/v64/android-companion/test", {})[0], 200)
            self.assertEqual([e["forActor"] for e in events], ["vera"])
        for path in ("/api/v43/push/test", "/api/v64/android-companion/test", "/api/v62/webpush/test"):
            self.assertEqual(self.call("POST", path, {}, token=False)[0], 401, path)
        with mock.patch.dict(self.sm._security_settings, {"requireLogin": False}):  # the map is open to everybody
            self.assertEqual([self.call("POST", p, {}, token=False)[0] for p in ("/api/v43/push/test", "/api/v64/android-companion/test")], [401, 401])

    def test_a_question_of_a_flow_goes_to_who_wants_it(self) -> None:
        self.as_user("tom", "POST", ALERTS, {"choices": {"approval": False}})
        asked = []
        with mock.patch.object(browsers, "send_webpush", side_effect=lambda _d, _q, only: asked.extend(s["actor"] for s in browsers._load_subs(self.d) if only(s)) or {}), \
                mock.patch.object(phones, "_RECENT_EVENTS", []) as events:
            browsers.notify_approval_gate(self.d, {"id": "apr_1"}, self.saved)
            self.assertEqual((asked, events[-1]["_for"]), (["mia"], {"mia"}))

    def test_an_account_that_is_off_is_disconnected_for_good(self) -> None:
        self.assertEqual(self.call("POST", "/api/v34/business/users", {"username": "mia", "displayName": "Mia"})[0], 200)
        self.assertEqual(len(browsers._load_subs(self.d)), 2)  # another change leaves them
        for on in (False, True):
            self.assertEqual(self.call("POST", "/api/v34/business/users", {"username": "mia", "isActive": on})[0], 200)
            self.assertEqual(([s["actor"] for s in browsers._load_subs(self.d)], [d["actor"] for d in phones.list_devices(self.d)]), (["tom"], ["tom"]), on)

    def test_a_deleted_account_leaves_nothing(self) -> None:
        self.as_user("mia", "POST", ALERTS, {"choices": {"outage": False}})
        self.assertEqual(self.call("POST", "/api/v34/business/users/delete", {"id": self.ids["mia"]})[0], 200)
        self.assertEqual(([s["actor"] for s in browsers._load_subs(self.d)], [d["actor"] for d in phones.list_devices(self.d)]), (["tom"], ["tom"]))
        self.assertNotIn("mia", read_json(self.d / "profiles.json", {}))

    def test_a_smaller_role_ends_the_alerts_and_a_broken_database_does_not(self) -> None:
        bm.upsert_user(self.saved, {"username": "mia", "groupIds": [self.viewers]})
        self.assertEqual(self.pushed_to("outage")[0], {"tom"})
        with mock.patch.object(browsers, "_still_administrator", side_effect=OSError("no database")):
            self.assertEqual(self.pushed_to("outage")[0], {"mia", "tom"})

    def test_what_is_refused(self) -> None:
        for bad in ({}, {"outage": 1}, {"nothing": True}, []):
            self.assertEqual(self.as_user("mia", "POST", ALERTS, {"choices": bad})[0], 400, bad)
        self.assertEqual(self.call("POST", ALERTS, {"choices": {"outage": False}}, token=False)[0], 401)
        self.use_emergency_session()
        for path, body in ((ALERTS, {"choices": {"outage": False}}), ("/api/v62/webpush/subscribe", {"endpoint": "https://push.example/x"})):
            st, res = self.call("POST", path, body)
            self.assertEqual((st, res.get("error_key")), (400, "acctUsePin"), path)


if __name__ == "__main__":
    unittest.main()
