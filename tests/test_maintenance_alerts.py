"""The alerts of the map during a maintenance window that names an address or a network."""
from __future__ import annotations

import datetime
from unittest import mock

from live_server import LiveServerCase
import z9_maintenance


class MaintenanceAlertTests(LiveServerCase):
    def test_a_window_for_a_network_mutes_its_devices(self) -> None:
        topo = {"nodes": [{"id": "in", "label": "Synthetic A", "ip": "192.0.2.7"}, {"id": "out", "label": "Synthetic B", "ip": "198.51.100.7"}], "links": []}
        now = datetime.datetime.now(datetime.timezone.utc)
        sent = []
        with mock.patch.object(self.sm, "load_topology", lambda *a, **k: topo), \
                mock.patch.object(self.sm, "_orig_alerts_notify", lambda kind, nid, *a: sent.append(nid) or True), \
                mock.patch.object(self.sm._alert_followup, "start", lambda *a, **k: None):
            for scope in ("192.0.2.0/24", "192.0.2.7"):
                res = z9_maintenance.save_window(self.d, {
                    "name": "Synthetic", "scope_type": "device", "scope_id": scope, "recurrence": "once",
                    "start_iso": (now - datetime.timedelta(minutes=5)).isoformat(), "end_iso": (now + datetime.timedelta(minutes=30)).isoformat()})
                self.assertTrue(res["ok"], res)
                sent.clear()
                for nid in ("in", "out"):
                    self.sm._maintenance_aware_notify("device_offline", nid, "Synthetic")
                self.assertEqual(sent, ["out"], scope)
                self.assertTrue(z9_maintenance.delete_window(self.d, res["window"]["id"])["ok"])
