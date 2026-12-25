"""Two made-up customers with endpoints, tickets, runbooks, warranties and MDM devices, stored through the same functions the pages use."""
from __future__ import annotations

import json
import time

from live_server import LiveServerCase

TECH_A = "ugrp_syn_fleet_a"


class FleetCase(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_tickets as ops
        import lannoc_rmm_agent as rmm
        from lannoc_hardware_warranty import save_hardware_warranty
        from lannoc_mdm_connectors import sync_mdm_devices
        from lannoc_runbook_wiki import save_runbook_wiki
        self.rmm = rmm
        now = time.time()

        def ep(aid: str, cust: str, os_name: str, role: str, seen: float, **tel: object) -> dict:
            return {"agent_id": aid, "hostname": aid.upper(), "customer_id": cust, "os": os_name, "device_role": role, "ip": "192.0.2.9",
                    "serial_number": f"SN-{aid}", "last_seen_ts": now - seen, "telemetry": tel}
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["customers"] = [{"id": "syn-a", "name": "Synthetic Alpha", "sites": ["North"]}, {"id": "syn-b", "name": "Synthetic Beta", "sites": []}]
            st["agents"] = {a["agent_id"]: a for a in (
                ep("a-srv", "syn-a", "Windows Server 2025", "server", 5, pending_updates=3, antivirus_active=True, bitlocker_active=True),
                ep("a-lap", "syn-a", "Ubuntu 24.04", "workstation", 10 * 86400, pending_updates=0),
                ep("b-pc", "syn-b", "Windows 11", "workstation", 5, pending_updates=0, antivirus_active=False, bitlocker_active=False),
                {**ep("b-old", "syn-b", "Windows 10", "workstation", 5, pending_updates=9), "revoked": True},
            )}
            rmm._save_state(self.d, st)
        rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True}})
        for f in ("v57_enterprise.json", "runbook_wiki.json", "hardware_warranties.json", "mdm_devices.json", "incidents.json", "v46_changes.json"):
            for left in range(20, -1, -1):
                try:
                    (self.d / f).unlink(missing_ok=True)
                    break
                except PermissionError:  # Windows: a background job of the server is reading it
                    if not left:
                        raise
                    time.sleep(0.05)
        for c in ("syn-a", "syn-b"):
            ops.create_ticket(self.d, {"title": f"Printer jam at {c}", "customer_id": c, "priority": "high"}, actor="test")
            save_runbook_wiki(self.d, {"title": f"Restore {c}", "body_md": "Turn the zebra valve", "customer_id": c}, actor="test")
        ops.create_ticket(self.d, {"title": "Closed jam", "customer_id": "syn-a"}, actor="test")
        ops.update_ticket(self.d, {"id": ops.list_tickets(self.d, customer_id="syn-a", status="open")["tickets"][0]["id"], "title": "Closed jam", "status": "closed"})
        save_hardware_warranty(self.d, {"device_id": "a-srv", "serial": "SN-A-SRV", "hostname": "A-SRV", "vendor": "Dell", "warranty_end": time.strftime("%Y-%m-%d", time.gmtime(now + 30 * 86400))})
        save_hardware_warranty(self.d, {"device_id": "b-pc", "serial": "SN-B-PC", "hostname": "B-PC", "vendor": "HP", "warranty_end": "2099-01-01"})
        sync_mdm_devices(self.d, "intune", raw_override=[{"id": "m1", "deviceName": "SYN-TABLET", "serialNumber": "SYNMDM1", "operatingSystem": "iOS", "complianceState": "compliant"}])
        self.save_map({"nodes": [
            {"id": "sw", "category": "switch", "label": "Synthetic switch", "ip": "192.0.2.2", "online": True},
            {"id": "cam", "category": "iot", "label": "Synthetic camera", "ip": "192.0.2.3", "online": False}], "links": []})

    def as_tech(self, path: str) -> dict:
        st, raw, _ = self.raw("GET", path, headers={"X-LanMap-Rmm-Group": TECH_A})
        self.assertEqual(st, 200, raw[:200])
        return json.loads(raw)

    def set_settings(self, **values: object) -> None:
        with self.sm._settings_lock:
            p = self.d / "settings.json"
            cur = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
            p.write_text(json.dumps({**cur, **values}), encoding="utf-8")
