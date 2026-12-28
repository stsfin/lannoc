"""Idle machines (/api/v63/finops/radar) and rack power (/api/v63/rack/thermal-power)."""
from __future__ import annotations

import json
import time
import unittest
from unittest import mock

from live_server import LiveServerCase

from z9_common import now_iso

TECH_A = "ugrp_syn_idle_a"


class IdleResourceTests(LiveServerCase):
    def setUp(self) -> None:
        import z9_device_poll as poll
        import z9_rmm_agent as rmm
        import z9_rmm_db as db
        poll._last_poll = time.time()  # the server's own timer finds no connection here, and would empty the file
        guests = [{"vmid": 101, "name": "syn-stopped", "type": "qemu", "status": "stopped", "cpuPct": 0.0},
                  {"vmid": 102, "name": "syn-idle", "type": "lxc", "status": "running", "cpuPct": 0.4},
                  {"vmid": 103, "name": "syn-busy", "type": "qemu", "status": "running", "cpuPct": 55.0},
                  {"vmid": 900, "name": "syn-template", "type": "qemu", "status": "stopped", "cpuPct": 0.0, "template": True}]
        (self.d / "vendor_live.json").write_text(json.dumps({"updatedAt": "2026-12-22T00:00:00Z", "items": [
            {"id": "px", "vendor": "proxmox", "name": "Synthetic host", "ok": True, "polledAt": now_iso(), "guests": guests},
            {"id": "off", "vendor": "proxmox", "name": "Gone", "ok": False, "error": "no answer"}]}), encoding="utf-8")
        now = time.time()
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"] = {a: {"agent_id": a, "hostname": a, "customer_id": c, "device_role": role, "last_seen_ts": now, "telemetry": {"cpu_pct": 0.5}, **more}
                            for a, c, role, more in (("quiet-a", "syn-a", "server", {}), ("spiky-a", "syn-a", "server", {}), ("quiet-b", "syn-b", "server", {}),
                                                     ("new-a", "syn-a", "server", {}), ("pc-a", "syn-a", "workstation", {}), ("gone-a", "syn-a", "server", {"revoked": True}))}
            rmm._save_state(self.d, st)
        if not db.get_agent_heartbeat_history(self.d, "quiet-a"):
            for i in range(30):
                for aid in ("quiet-a", "quiet-b", "pc-a", "gone-a"):
                    db.record_heartbeat(self.d, aid, cpu_pct=1.0, ts=now - i * 3600)
                db.record_heartbeat(self.d, "spiky-a", cpu_pct=0.5 if i == 0 else 60, ts=now - i * 3600)
        rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True}})

    def scan(self, query: str = "", group: str = "ugrp_admins") -> tuple[int, dict]:
        st, raw, _ = self.raw("GET", "/api/v63/finops/radar" + query, headers={"X-LanMap-Rmm-Group": group})
        return st, json.loads(raw)

    def names(self, group: str = "ugrp_admins") -> list[str]:
        return sorted(f["name"] for f in self.scan(group=group)[1]["findings"])

    def test_machines_come_from_proxmox_and_from_measured_endpoints(self) -> None:
        # spiky-a is quiet this minute only; new-a has no history yet; pc-a is no server; gone-a left.
        self.assertEqual(self.names(), ["quiet-a", "quiet-b", "syn-idle", "syn-stopped"])
        found = {f["name"]: f for f in self.scan()[1]["findings"]}
        self.assertEqual((found["quiet-a"]["state"], found["quiet-a"]["cpu_pct"]), ("idle", 1.0))
        self.assertEqual((found["syn-stopped"]["state"], found["syn-stopped"]["provider"]), ("stopped", "Proxmox"))

    def test_what_could_not_be_checked_is_said(self) -> None:
        res = self.scan()[1]
        # Proxmox: three machines (a template never runs). Servers: three with enough data, one without.
        self.assertEqual((res["checked"], res["too_new"], res["unread"]), (6, 1, ["Gone"]))
        live = json.loads((self.d / "vendor_live.json").read_text(encoding="utf-8"))
        live["items"][0]["polledAt"] = "2026-12-01T00:00:00Z"
        (self.d / "vendor_live.json").write_text(json.dumps(live), encoding="utf-8")
        res = self.scan()[1]
        self.assertEqual((sorted(res["unread"]), [f["provider"] for f in res["findings"]]), (["Gone", "Synthetic host"], ["RMM", "RMM"]))
        self.assertEqual(self.scan(group=TECH_A)[1]["unread"], [])

    def test_machines_of_a_removed_connection_go_away(self) -> None:
        import z9_device_poll as poll
        with mock.patch.object(poll, "_last_poll", 0.0):
            self.assertIsNone(poll.poll_if_due(self.d, {}))
        self.assertEqual(poll.get_vendor_live_state(self.d)["items"], [])

    def test_a_template_is_told_apart_in_the_answer_of_proxmox(self) -> None:
        import io
        import z9_proxmox as pve
        rows = [{"type": "qemu", "vmid": 1, "status": "stopped", "template": 1}, {"type": "qemu", "vmid": 2, "status": "stopped", "template": 0}]
        with mock.patch.object(pve, "open_url", return_value=io.BytesIO(json.dumps({"data": rows}).encode())):
            got = pve.fetch_proxmox_resources("192.0.2.5", "syn@pve!t", "syn", 8006, False)
        self.assertEqual([g["template"] for g in got["guests"]], [True, False])

    def test_no_price_is_made_up(self) -> None:
        res = self.scan()[1]
        self.assertEqual({f["monthly_cost"] for f in res["findings"]}, {None})
        self.assertIsNone(res["total_monthly_cost"])

    def test_a_role_sees_only_its_customers(self) -> None:
        self.assertEqual(self.names(TECH_A), ["quiet-a"])

    def test_bad_numbers_are_refused(self) -> None:
        for q in ("?cpu_pct=abc", "?cpu_pct=nan", "?days=x", "?days=-1", "?cpu_pct=-2"):
            st, res = self.scan(q)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), q)


class RackPowerTests(LiveServerCase):
    def setUp(self) -> None:
        import z9_racks as core
        core.save_rack_cabinets(self.d, [{"id": r, "name": r, "totalU": 6, "slots": [{"id": "s1", "label": "Box", "startU": 1, "watts": 230}]} for r in ("r1", "r2")])

    def racks(self, query: str = "") -> tuple[int, dict]:
        return self.call("GET", "/api/v63/rack/thermal-power" + query)

    def test_power_per_rack(self) -> None:
        st, res = self.racks("?rack_id=r2")
        self.assertEqual((st, [r["rack_id"] for r in res["racks"]]), (200, ["r2"]))
        self.assertEqual((res["racks"][0]["total_watts"], res["racks"][0]["total_amps"]), (230.0, 1.0))
        self.assertEqual(self.racks("?voltage=115&circuit_amps=10")[1]["racks"][0]["budget_watts"], 1150.0)

    def load(self, *slots: dict) -> dict:
        import z9_racks as core
        core.save_rack_cabinets(self.d, [{"id": "r1", "name": "r1", "totalU": 9, "slots": [{"id": f"s{i}", "label": "Box", "startU": i + 1, **s} for i, s in enumerate(slots)]}])
        return self.racks("?rack_id=r1")[1]["racks"][0]

    def test_two_feeds_are_two_circuits(self) -> None:
        r = self.load({"watts": 2000, "psuA": "pdu-a"}, {"watts": 2000, "psuA": "pdu-b"})  # 54 % of each circuit
        self.assertEqual((r["overload_status"], r["load_pct"], r["budget_watts"], r["circuit_amps"], r["failover_pct"]), ("ok", 54.3, 7360.0, 32.0, None))

    def test_a_feed_has_to_carry_both_when_the_other_fails(self) -> None:
        r = self.load(*[{"watts": 1250, "dualPsu": True, "psuA": "pdu-a", "psuB": "pdu-b"}] * 4)
        self.assertEqual((r["feeds"]["pdu-a"]["load_pct"], r["failover_pct"], r["overload_status"]), (67.9, 135.9, "warn"))

    def test_temperatures_come_from_the_live_map(self) -> None:
        live = {"nodes": [{"id": "n1", "label": "Box", "meta": {"inlet_temp_c": 41}}], "links": []}
        with mock.patch.dict(self.sm.ROUTER._services, {"load_topology": lambda: live}):
            self.assertEqual(self.load({"watts": 10, "nodeId": "n1"})["max_temp_c"], 41)

    def test_bad_numbers_are_refused(self) -> None:
        for q in ("?voltage=abc", "?voltage=nan", "?circuit_amps=-4", "?voltage=inf"):
            st, res = self.racks(q)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), q)


if __name__ == "__main__":
    unittest.main()
