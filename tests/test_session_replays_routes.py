"""Recorded session steps (/api/v63/replays*)."""
from __future__ import annotations

import json
import threading
import unittest

from live_server import LiveServerCase

TECH_A = "ugrp_syn_replay_a"
VIEWER = "ugrp_syn_replay_view"


class SessionReplayTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_agent as rmm
        (self.d / "rmm_session_replays.json").unlink(missing_ok=True)
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"] = {a: {"agent_id": a, "hostname": a, "customer_id": c} for a, c in (("one-a", "syn-a"), ("one-b", "syn-b"))}
            rmm._save_state(self.d, st)
        rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True, "rmm_agent_admin": True}})
        rmm.save_user_group(self.d, {"id": VIEWER, "name": "Synthetic viewer", "customer_ids": [], "permissions": {"rmm_view": True}})

    def go(self, method: str, path: str, body: dict | None = None, group: str = "ugrp_admins") -> tuple[int, dict]:
        st, raw, _ = self.raw(method, "/api/v63/replays" + path, body, headers={"X-LanMap-Rmm-Group": group})
        return st, json.loads(raw)

    def record(self, sid: str, agent: str = "one-a", group: str = "ugrp_admins", **more: object) -> tuple[int, dict]:
        return self.go("POST", "/record", {"session_id": sid, "agent_id": agent, "payload": {"step": 1}, **more}, group)

    def test_record_and_read_back(self) -> None:
        self.assertEqual(self.record("s 1/x", kind="pty")[0], 200)
        self.assertEqual(self.record("s 1/x")[1]["event_count"], 2)
        rows = self.go("GET", "")[1]["sessions"]
        self.assertEqual([(r["session_id"], r["kind"], r["event_count"]) for r in rows], [("s 1/x", "pty", 2)])
        self.assertEqual(self.go("GET", "/s%201%2Fx")[1]["session"]["events"][0]["step"], 1)
        self.assertEqual(self.go("GET", "/none")[0], 404)

    def test_the_operator_is_who_is_signed_in(self) -> None:
        self.record("s1", operator="Somebody Else")
        self.assertEqual(self.go("GET", "")[1]["sessions"][0]["operator"], "Admin PIN")

    def test_only_a_role_that_manages_endpoints_reads_or_writes(self) -> None:
        self.record("s1")
        for method, path, body in (("GET", "", None), ("GET", "/s1", None), ("POST", "/record", {"session_id": "s2", "agent_id": "one-a"})):
            self.assertEqual(self.go(method, path, body, VIEWER)[0], 403, path)

    def test_a_role_reaches_only_its_customers(self) -> None:
        self.record("mine", "one-a")
        self.record("theirs", "one-b")
        self.assertEqual([r["session_id"] for r in self.go("GET", "", group=TECH_A)[1]["sessions"]], ["mine"])
        self.assertEqual(self.go("GET", "/theirs", group=TECH_A)[0], 404)
        self.assertEqual(self.record("x", "one-b", TECH_A)[0], 403)
        self.assertEqual(self.record("theirs", "one-a", TECH_A)[0], 400)  # adding to a session of another customer

    def test_too_much_and_unknown_endpoints_are_refused(self) -> None:
        self.assertEqual(self.record("s1", payload={"x": "y" * 300_000})[0], 400)
        self.assertEqual(self.record("s1", "nobody")[0], 400)

    def test_steps_that_arrive_together_are_all_kept(self) -> None:
        jobs = [threading.Thread(target=self.record, args=(f"s{i}",)) for i in range(16)]
        for j in jobs:
            j.start()
        for j in jobs:
            j.join()
        self.assertEqual(len(self.go("GET", "")[1]["sessions"]), 16)


if __name__ == "__main__":
    unittest.main()
