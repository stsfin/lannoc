"""Golden endpoint templates (/api/v63/golden-templates*). Commands are queued in the test's own data folder and never run."""
from __future__ import annotations

import json
import time
import unittest

from live_server import LiveServerCase

P = "/api/v63/golden-templates"
TECH_A = "ugrp_syn_golden_a"
VIEWER = "ugrp_syn_golden_view"


class GoldenTemplateTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_agent as rmm
        self.rmm = rmm
        (self.d / "golden_templates.json").unlink(missing_ok=True)
        now = time.time()

        def agent(aid: str, customer: str, ago: int = 5, **more: object) -> dict:
            return {"agent_id": aid, "hostname": aid.upper(), "os": "windows", "customer_id": customer, "last_seen_ts": now - ago,
                    "capabilities": {"remote_exec": True}, **more}
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["commands"] = {}
            st["agents"] = {a["agent_id"]: a for a in (
                agent("good-a", "syn-a", telemetry={"bitlocker_active": True, "pending_updates": 0}, usb_policy={"mode": "removable_blocked"},
                      service_inventory={"services": [{"name": "Spooler", "status": "running"}]}),
                agent("bad-a", "syn-a", telemetry={"bitlocker_active": False, "pending_updates": 9}, usb_policy={"mode": "allow"},
                      service_inventory={"services": [{"name": "Spooler", "status": "stopped"}]}),
                agent("bad-b", "syn-b", telemetry={"bitlocker_active": True, "pending_updates": 0}, usb_policy={"mode": "allow"}),
                agent("off-a", "syn-a", ago=86400, telemetry={"bitlocker_active": True, "pending_updates": 0}),
                agent("new-a", "syn-a", telemetry={}, usb_policy={"mode": "removable_blocked"}),
                agent("gone-a", "syn-a", revoked=True, telemetry={"bitlocker_active": False, "pending_updates": 50}),
            )}
            rmm._save_state(self.d, st)
        view = {"rmm_view": True}
        rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {**view, "rmm_agent_admin": True, "rmm_updates": True}})
        rmm.save_user_group(self.d, {"id": VIEWER, "name": "Synthetic viewer", "customer_ids": [], "permissions": view})
        self.step = rmm.issue_step_up_token(self.d)["step_up_token"]

    def go(self, method: str, path: str, body: dict | None = None, group: str = "ugrp_admins", step: bool = True) -> tuple[int, dict]:
        st, raw, _ = self.raw(method, P + path, body, headers={"X-LanMap-Rmm-Group": group, **({"X-LanMap-StepUp-Token": self.step} if step else {})})
        return st, json.loads(raw)

    def template(self, group: str = "ugrp_admins", **fields: object) -> str:
        st, res = self.go("POST", "/save", {"name": "Synthetic baseline", **fields}, group=group)
        self.assertEqual(st, 200, res)
        return res["template"]["id"]

    def drift(self, tid: str, group: str = "ugrp_admins") -> dict[str, dict]:
        st, res = self.go("GET", f"/drift?id={tid}", group=group)
        self.assertEqual(st, 200, res)
        self.res = res
        return {r["agent_id"]: r for r in res["results"]}

    def sent(self) -> list[tuple[str, str]]:
        return sorted((c["agent_id"], c.get("script_name", "")) for c in (self.rmm._load_state(self.d).get("commands") or {}).values())

    def test_encryption_comes_from_what_the_endpoint_reported(self) -> None:
        rows = self.drift(self.template(bitlocker_required=True))
        self.assertIs(rows["good-a"]["compliant"], True)
        self.assertEqual([x["field"] for x in rows["bad-a"]["drifts"]], ["encryption", "pending_updates"])
        self.assertIsNone(rows["new-a"]["compliant"])  # it has not said: neither good nor bad

    def test_the_usb_block_that_is_set_counts(self) -> None:
        rows = self.drift(self.template(usb_storage_blocked=True))
        self.assertIs(rows["good-a"]["compliant"], True)
        self.assertEqual([x["field"] for x in rows["bad-b"]["drifts"]], ["usb_storage_blocked"])

    def test_services_come_from_the_service_list(self) -> None:
        rows = self.drift(self.template(required_services=["spooler"], max_pending_updates=99))
        self.assertIs(rows["good-a"]["compliant"], True)
        self.assertEqual([x["field"] for x in rows["bad-a"]["drifts"]], ["service:spooler"])
        self.assertIsNone(rows["bad-b"]["compliant"])  # no service list yet

    def test_revoked_endpoints_are_left_out(self) -> None:
        self.assertNotIn("gone-a", self.drift(self.template(bitlocker_required=True)))

    def test_the_percentage_covers_what_is_known(self) -> None:
        self.drift(self.template(bitlocker_required=True))
        r = self.res
        self.assertEqual((r["total_checked"], r["compliant_count"], r["unknown_count"], r["compliance_pct"]), (5, 3, 1, 75.0))

    def test_no_waiting_updates_allowed_can_be_set(self) -> None:
        tid = self.template(max_pending_updates=0)
        tpl = next(t for t in self.go("GET", "")[1]["templates"] if t["id"] == tid)
        self.assertEqual(tpl["desired"]["max_pending_updates"], 0)

    def test_fixing_sends_real_commands(self) -> None:
        tid = self.template(usb_storage_blocked=True, bitlocker_required=True)
        st, res = self.go("POST", "/remediate", {"id": tid})
        self.assertEqual(st, 200, res)
        sent = self.sent()
        self.assertIn(("bad-b", "USB Policy: disable_removable"), sent)
        self.assertEqual(sorted({a for a, _ in sent}), ["bad-a", "bad-b"])  # not the offline one, not the good one
        self.assertEqual(len([1 for a, _ in sent if a == "bad-a"]), 2)  # USB and updates
        self.assertEqual(res["queued_count"], 2)
        self.assertEqual(res["skipped_offline"], 1)
        # Encryption requires an escrowed recovery key first, so bad-a (no key) reports it in failed
        failed_fields = {(f["agent_id"], f["field"]) for f in res["failed"]}
        self.assertIn(("bad-a", "encryption"), failed_fields)

    def test_fixing_needs_a_confirmation_and_the_right_role(self) -> None:
        tid = self.template(usb_storage_blocked=True)
        st, res = self.go("POST", "/remediate", {"id": tid}, step=False)
        self.assertEqual((st, res.get("step_up_required")), (403, True))
        self.assertEqual(self.go("POST", "/remediate", {"id": tid}, group=VIEWER)[0], 403)
        self.assertEqual(self.go("POST", "/save", {"name": "x"}, group=VIEWER)[0], 403)
        self.assertEqual(self.go("POST", "/delete", {"id": tid}, group=VIEWER)[0], 403)
        self.assertEqual(self.sent(), [])

    def test_a_role_sees_and_reaches_only_its_customers(self) -> None:
        everyone, other = self.template(usb_storage_blocked=True), self.template(customer_id="syn-b", usb_storage_blocked=True)
        self.assertNotIn("bad-b", self.drift(everyone, TECH_A))
        self.assertEqual([t["id"] for t in self.go("GET", "", group=TECH_A)[1]["templates"]], [everyone])
        self.assertEqual(self.go("GET", f"/drift?id={other}", group=TECH_A)[0], 400)
        self.go("POST", "/remediate", {"id": everyone}, group=TECH_A)
        self.assertNotIn("bad-b", [a for a, _ in self.sent()])
        # A template for all customers, or for another one, is not its to change.
        for body in ({"name": "x"}, {"name": "x", "customer_id": "syn-b"}, {"name": "x", "customer_id": "syn-a", "id": everyone}):
            self.assertEqual(self.go("POST", "/save", body, group=TECH_A)[0], 403, body)
        self.assertEqual(self.go("POST", "/delete", {"id": everyone}, group=TECH_A)[0], 403)
        self.template(group=TECH_A, customer_id="syn-a")

    def test_deleting_one_that_is_not_there_says_so(self) -> None:
        self.assertEqual(self.go("POST", "/delete", {"id": "gtpl_none"})[0], 400)
        tid = self.template()
        self.assertEqual(self.go("POST", "/delete", {"id": tid})[0], 200)
        self.assertEqual(self.go("GET", "")[1]["templates"], [])

    def test_a_service_is_found_by_every_name_it_has(self) -> None:
        def put(services: list[dict], **more: object) -> None:
            with self.rmm._STATE_LOCK:
                st = self.rmm._load_state(self.d)
                st["agents"]["good-a"]["service_inventory"] = {"services": services, **more}
                self.rmm._save_state(self.d, st)
        tid = self.template(required_services=["nginx", "Print Spooler"], max_pending_updates=99)
        rows = [{"name": "nginx.service", "display": "Web server", "status": "running"}, {"name": "Spooler", "display": "Print Spooler", "status": "running"}]
        put(rows)
        self.assertIs(self.drift(tid)["good-a"]["compliant"], True, self.res)
        # A list from last month says nothing about today, one service that is watched all the time does.
        put(rows, scanned_at="2026-01-01T00:00:00Z")
        got = self.drift(tid)["good-a"]
        self.assertEqual((got["compliant"], got["unknown"]), (None, ["service:nginx", "service:Print Spooler"]))
        import lannoc_rmm_services as services
        services.ingest_service_inventory(self.d, "good-a", {"watched": [{"name": "nginx.service", "status": "running"}]})
        self.assertEqual(self.drift(tid)["good-a"]["unknown"], ["service:Print Spooler"])

if __name__ == "__main__":
    unittest.main()
