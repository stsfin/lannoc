"""Several technicians in one live session, the texts in the user's own language, and other users of the same Windows."""
from __future__ import annotations

import time
import unittest

import test_rmm_session_routes as routes_tests  # one synthetic Windows and one Linux endpoint, and calls through the router
import z9_live_guests as guests
import z9_live_session_sweep as sweep
import z9_rmm_agent
import z9_rmm_remote_desktop as rd

FRESH = {"X-Z9-StepUp-Token": "syn-fresh"}


class LiveGuestTests(unittest.TestCase):
    setUp, call, agent = (getattr(routes_tests.RmmSessionRouteTests, n) for n in ("setUp", "call", "agent"))

    def session(self, kind="rd", agent="win1", token="Bearer syn-win", **body):
        st, res = self.call("POST", f"{kind}/start", {"agent_id": agent, **body}, headers=FRESH)
        self.assertEqual(st, 200, res)
        s = res.get("session") or res
        self.addCleanup(z9_rmm_agent.stop_rd_session if kind == "rd" else z9_rmm_agent.stop_pty_session, self.d, s["session_id"])
        self.agent("POST", f"{kind}/agent-sync", {"session_id": s["session_id"], "status": "active", "output": "syn$ ", "no_inputs": True}, token=token)
        return {"session_id": s["session_id"], "viewer": s["viewer"]}

    def joined(self, kind, owner):
        st, res = self.call("POST", f"{kind}/join", {"session_id": owner["session_id"]}, headers=FRESH)
        self.assertEqual(st, 200, res)
        return {"session_id": owner["session_id"], "viewer": res["session"]["viewer"]}

    def test_the_id_of_a_session_alone_opens_nothing(self):
        for kind, agent, token in (("rd", "win1", "Bearer syn-win"), ("pty", "lnx1", "Bearer syn-lnx")):
            sid = self.session(kind, agent, token)["session_id"]
            for key in ({}, {"viewer": "guess"}, {"viewer": ""}):
                who = {"session_id": sid, **key}
                for method, path in (("GET", "poll"), ("POST", "input"), ("POST", "stop"), ("POST", "guest"), ("GET", "ws")):
                    st, res = self.call(method, f"{kind}/{path}", *(({**who, "type": "text", "text": "x", "data": "x"},) if method == "POST" else (None, who)))
                    self.assertEqual((st, res.get("error_key")), (403, "liveErrNotIn"), (kind, path, key))

    def test_joining_asks_for_confirmation_and_the_role(self):
        owner = self.session()
        self.step_up = True
        body = {"session_id": owner["session_id"]}
        self.assertTrue(self.call("POST", "rd/join", body)[1].get("step_up_required"))
        self.assertEqual(self.call("POST", "rd/join", body, group="ugrp_viewer", headers=FRESH)[0], 403)
        self.assertEqual(self.call("POST", "rd/join", {"session_id": "rd_nope"}, headers=FRESH)[1]["error_key"], "liveErrNotActive")

    def test_a_guest_watches_until_the_owner_lets_them_use_it(self):
        for kind, agent, token in (("rd", "win1", "Bearer syn-win"), ("pty", "lnx1", "Bearer syn-lnx")):
            with self.subTest(kind):
                owner = self.session(kind, agent, token)
                guest = self.joined(kind, owner)
                press = {"type": "text", "text": "syn", "data": "syn"}
                self.assertEqual(self.call("POST", f"{kind}/input", {**guest, **press})[1]["error_key"], "liveErrWatching")
                p = self.call("GET", f"{kind}/poll", qs=guest)[1]
                self.assertEqual((p["guest"], p["watching"]), (True, True))
                p = self.call("GET", f"{kind}/poll", qs=owner)[1]
                self.assertEqual((p["guest"], p["watching"], len(p["people"])), (False, False, 1))
                self.assertNotIn(guest["viewer"], str(p))  # nobody gets the key of somebody else
                who = {"guest": p["people"][0]["id"], "control": True}
                self.assertEqual(self.call("POST", f"{kind}/guest", {**guest, **who})[1]["error_key"], "liveErrWatching")
                self.assertEqual(self.call("POST", f"{kind}/guest", {**owner, **who})[0], 200)
                self.assertEqual(self.call("POST", f"{kind}/input", {**guest, **press})[0], 200)
                self.assertEqual(self.call("POST", f"{kind}/guest", {**guest, **who})[1]["error_key"], "liveErrWatching")
                self.call("POST", f"{kind}/guest", {**owner, **who, "control": False})
                self.assertEqual(self.call("POST", f"{kind}/input", {**guest, **press})[0], 403)
                self.call("POST", f"{kind}/guest", {**owner, **who, "remove": True})
                self.assertEqual(self.call("GET", f"{kind}/poll", qs=guest)[1]["error_key"], "liveErrNotIn")

    def test_a_guest_who_leaves_does_not_end_the_session_and_does_not_keep_it(self):
        owner = self.session()
        guest = self.joined("rd", owner)
        s = rd._RD_SESSIONS[owner["session_id"]]
        s["operator_seen_ts"] = 1.0
        self.call("GET", "rd/poll", qs=guest)
        self.assertEqual(s["operator_seen_ts"], 1.0)
        self.assertEqual(self.call("POST", "rd/stop", guest)[1], {"ok": True, "stopped": False})
        self.assertFalse(s["stop"])
        late = self.joined("rd", owner)
        s["guests"][late["viewer"]]["seen"] -= guests.GONE_SEC + 1
        self.assertEqual(self.call("GET", "rd/poll", qs=owner)[1]["people"], [])
        self.assertTrue(self.call("POST", "rd/stop", owner)[1]["stopped"])

    def test_the_user_is_told_and_the_picture_comes_through_the_server(self):
        self.call("POST", "rd/webrtc-config", {"enabled": True})
        owner = self.session(lang="fi")
        self.assertEqual(self.call("POST", "rd/rtc/signal", {**owner, "kind": "offer", "sdp": "syn"})[0], 200)
        guest = self.joined("rd", owner)
        self.assertIn("liittyi tähän istuntoon", self.agent("GET", "rd/agent-chat", qs={"session_id": owner["session_id"]})[1]["messages"][-1]["text"])
        self.assertTrue(self.call("GET", "rd/poll", qs=owner)[1]["shared"])
        self.assertTrue(self.call("POST", "rd/rtc/signal", {**owner, "kind": "offer", "sdp": "syn"})[1]["disabled"])
        self.assertEqual(self.call("POST", "rd/rtc/signal", {**guest, "kind": "offer", "sdp": "syn"})[0], 403)

    def test_the_size_of_a_terminal_is_that_of_its_owner(self):
        owner = self.session("pty", "lnx1", "Bearer syn-lnx")
        guest = self.joined("pty", owner)
        self.call("POST", "pty/input", {**owner, "resize": {"cols": 100, "rows": 30}})
        gid = self.call("GET", "pty/poll", qs=owner)[1]["people"][0]["id"]
        self.call("POST", "pty/guest", {**owner, "guest": gid, "control": True})
        self.call("POST", "pty/input", {**guest, "data": "x", "resize": {"cols": 40, "rows": 10}})
        self.assertEqual(self.call("GET", "pty/poll", qs=guest)[1]["size"], [30, 100])

    def test_the_texts_follow_the_language_of_the_computer(self):
        sid = self.session(lang="en")["session_id"]
        def ask(lang, **more):
            return self.agent("GET", "rd/agent-ui", qs={"session_id": sid, "lang": lang, **more})
        self.assertEqual(ask("sv-SE")[1]["ui"]["allow_btn"], "Tillåt")
        self.assertEqual(rd._RD_SESSIONS[sid]["lang"], "sv")
        self.assertEqual(ask("nn-NO", other="1")[1]["ui"]["lang"], "nb")
        self.assertEqual(rd._RD_SESSIONS[sid]["lang"], "sv")  # the other user may say no
        self.assertEqual(ask("xx")[1]["ui"]["allow_btn"], "Allow")
        self.assertEqual(self.agent("GET", "rd/agent-ui", qs={"session_id": sid}, token="Bearer nope")[0], 401)

    def test_another_user_of_the_computer_is_asked_and_gets_none_of_the_chat(self):
        owner = self.session()
        sid = owner["session_id"]
        s = rd._RD_SESSIONS[sid]
        s["require_consent"] = True
        go = {**owner, "type": "session", "wts_session_id": 3}
        self.assertEqual(self.call("POST", "rd/input", go)[1]["error_key"], "liveErrOtherUser")  # an agent that does not ask
        self.agent("POST", "rd/agent-sync", {"session_id": sid, "no_inputs": True, "wts_sessions": [{"id": 3, "user": "syn"}], "active_wts_session": 1})
        self.assertEqual(self.call("POST", "rd/input", go)[0], 200)
        self.call("POST", "rd/chat", {**owner, "text": "only for the first user"})
        self.call("POST", "rd/input", {**owner, "type": "text", "text": "secret"})
        # The screen went to another user: nothing typed or written before reaches them.
        self.assertEqual(self.agent("POST", "rd/agent-sync", {"session_id": sid, "status": "pending_consent"})[1]["inputs"], [])
        self.assertEqual(self.agent("GET", "rd/agent-chat", qs={"session_id": sid})[1]["messages"], [])
        self.assertEqual(self.call("POST", "rd/input", {**owner, "type": "text", "text": "x"})[1]["error_key"], "liveErrWaiting")
        self.assertEqual(sweep._why_over(s, time.time() + 170), "")
        self.assertEqual(sweep._why_over({**s, "operator_seen_ts": time.time() + 1000}, time.time() + 1000), "no_answer")
        self.agent("POST", "rd/agent-sync", {"session_id": sid, "status": "active", "no_inputs": True, "session_answer": "no"})
        p = self.call("GET", "rd/poll", qs=owner)[1]
        self.assertEqual((p["status"], p["session_answer"]), ("active", {"n": 1, "answer": "no"}))


if __name__ == "__main__":
    unittest.main()
