"""Idle machines (/api/v63/finops/radar) and rack power (/api/v63/rack/thermal-power)."""
from __future__ import annotations

import json
import time
import unittest

from live_server import LiveServerCase

TECH_A = "ugrp_syn_idle_a"


class IdleResourceTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_agent as rmm
        import lannoc_rmm_db as db
        guests = [{"vmid": 101, "name": "syn-stopped", "type": "qemu", "status": "stopped", "cpuPct": 0.0},
                  {"vmid": 102, "name": "syn-idle", "type": "lxc", "status": "running", "cpuPct": 0.4},
                  {"vmid": 103, "name": "syn-busy", "type": "qemu", "status": "running", "cpuPct": 55.0}]
        (self.d / "vendor_live.json").write_text(json.dumps({"updatedAt": "2026-12-22T00:00:00Z", "items": [
            {"id": "px", "vendor": "proxmox", "name": "Synthetic host", "ok": True, "polledAt": "2026-12-22T00:00:00Z", "guests": guests},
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

    def test_no_price_is_made_up(self) -> None:
        self.assertNotIn("eur", json.dumps(self.scan()[1]).lower())

    def test_a_role_sees_only_its_customers(self) -> None:
        self.assertEqual(self.names(TECH_A), ["quiet-a"])

    def test_bad_numbers_are_refused(self) -> None:
        for q in ("?cpu_pct=abc", "?cpu_pct=nan", "?days=x", "?days=-1", "?cpu_pct=-2"):
            st, res = self.scan(q)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), q)


class RackPowerTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_core_features as core
        core.save_rack_cabinets(self.d, [{"id": r, "name": r, "totalU": 6, "slots": [{"id": "s1", "label": "Box", "startU": 1, "watts": 230}]} for r in ("r1", "r2")])

    def racks(self, query: str = "") -> tuple[int, dict]:
        return self.call("GET", "/api/v63/rack/thermal-power" + query)

    def test_power_per_rack(self) -> None:
        st, res = self.racks("?rack_id=r2")
        self.assertEqual((st, [r["rack_id"] for r in res["racks"]]), (200, ["r2"]))
        self.assertEqual((res["racks"][0]["total_watts"], res["racks"][0]["total_amps"]), (230.0, 1.0))
        self.assertEqual(self.racks("?voltage=115&circuit_amps=10")[1]["racks"][0]["budget_watts"], 1150.0)

    def test_bad_numbers_are_refused(self) -> None:
        for q in ("?voltage=abc", "?voltage=nan", "?circuit_amps=-4", "?voltage=inf"):
            st, res = self.racks(q)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), q)


if __name__ == "__main__":
    unittest.main()
