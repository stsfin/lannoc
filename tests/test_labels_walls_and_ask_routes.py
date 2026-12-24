"""QR labels, floor plan walls and Ask My Network (/api/v60) on a made-up map."""
from __future__ import annotations

import json
import unittest
from urllib.parse import quote

from live_server import LiveServerCase

V = "/api/v60/"
TECH_A = "ugrp_syn_ask_a"


class LabelsWallsAskTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_agent as rmm
        (self.d / "floorplan_walls.json").unlink(missing_ok=True)
        self.save_map({"nodes": [
            {"id": "sw 1", "label": "Core <Switch>", "category": "switch", "ips": ["192.0.2.2"], "online": True},
            {"id": "nas", "label": "NAS", "category": "server", "ip": "192.0.2.3", "online": False},
            {"id": "cam", "label": "Camera", "category": "iot"}], "links": []})
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"] = {
                "syn-a1": {"agent_id": "syn-a1", "hostname": "SYN-A1", "os": "Windows Server 2025", "customer_id": "syn-a", "device_role": "server",
                           "telemetry": {"pending_updates": 7, "bitlocker_active": False, "antivirus_active": False}},
                "syn-b1": {"agent_id": "syn-b1", "hostname": "SYN-B1", "os": "Windows 11", "customer_id": "syn-b", "device_role": "workstation",
                           "telemetry": {"pending_updates": 1, "bitlocker_active": True, "antivirus_active": True}},
            }
            rmm._save_state(self.d, st)
        rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True}})

    # --- labels ---

    def labels(self, qs: str = "", **headers: str) -> str:
        st, raw, h = self.raw("GET", V + "cable-qr-labels" + qs, headers=headers)
        self.assertEqual((st, h.get("Content-Type")), (200, "text/html; charset=utf-8"))
        return raw.decode("utf-8")

    def test_the_label_page(self) -> None:
        html = self.labels()
        self.assertIn("Core &lt;Switch&gt;", html)
        self.assertIn("/mobile?device=sw%201", html)
        self.assertEqual(html.count('class="lbl"'), 3)
        self.assertNotIn("LAN NOC", html)
        self.assertNotIn("LAN</div>", html, "a device without a room gets no made-up place")

    def test_the_codes_point_to_https_behind_a_proxy(self) -> None:
        self.assertIn("https://z9.example/mobile", self.labels(Host="z9.example", **{"X-Forwarded-Proto": "https"}))

    def test_the_heading_is_the_viewers_language(self) -> None:
        html = self.labels("?title=" + quote("Etiketit <b>"))
        self.assertIn("Etiketit &lt;b&gt;", html)

    # --- walls ---

    def test_walls(self) -> None:
        good = {"x1": 0, "y1": 0, "x2": 5, "y2": 5, "material": "brick"}
        st, res = self.call("POST", V + "walls/save", {"floor_key": "syn", "walls": [good, {**good, "loss_db": 0}, {**good, "x1": float("nan")}, "x"]})
        self.assertEqual((st, res["wall_count"]), (200, 2), res)
        res = self.call("GET", V + "walls?floor=syn")[1]
        self.assertEqual([w["loss_db"] for w in res["walls"]], [8.0, 0.0])
        self.assertIn("syn", self.call("GET", V + "walls")[1]["floors"])

    def test_a_wall_does_not_strengthen_the_signal(self) -> None:
        good = {"x1": 0, "y1": 0, "x2": 5, "y2": 5}
        self.call("POST", V + "walls/save", {"floor_key": "syn", "walls": [{**good, "loss_db": -40}, {**good, "material": "cheese"}]})
        walls = self.call("GET", V + "walls?floor=syn")[1]["walls"]
        self.assertEqual([(w["material"], w["loss_db"]) for w in walls], [("drywall", 0.0), ("drywall", 3.5)])
        self.assertEqual(self.call("POST", V + "walls/save", {"floor_key": "x" * 300, "walls": []})[0], 400)

    # --- ask ---

    def ask(self, q: str, group: str = "ugrp_admins") -> tuple[list[str], list[str]]:
        st, raw, _ = self.raw("GET", V + "ask?q=" + quote(q), headers={"X-LanMap-Rmm-Group": group})
        res = json.loads(raw)
        return [a["hostname"] for a in res["matched_agents"]], [n["id"] for n in res["matched_nodes"]]

    def test_ask(self) -> None:
        self.assertEqual(self.ask("switch")[1], ["sw 1"])
        self.assertEqual(self.ask("camera")[1], ["cam"])
        self.assertEqual(self.ask("offline")[1], ["nas"], "a device nobody checked is not offline")
        self.assertEqual(self.ask("windows server")[0], ["SYN-A1"])
        self.assertEqual(self.ask("bitlocker off")[0], ["SYN-A1"])
        self.assertEqual(self.ask("antivirus off")[0], ["SYN-A1"])
        self.assertEqual(self.ask(">5 patches")[0], ["SYN-A1"])

    def test_ask_reads_every_word(self) -> None:
        import lannoc_rmm_agent as rmm
        self.save_map({"nodes": [{"id": "sw1", "label": "Core", "category": "switch", "ip": "192.0.2.2", "online": True, "vendor": "Synthetic Networks"},
                                 {"id": "sw2", "label": "Attic", "category": "switch", "ip": "192.0.2.9", "mac": "02:00:00:00:00:09", "online": False},
                                 {"id": "nas", "label": "NAS", "category": "server", "online": False}, {"id": "cam", "label": "Camera", "category": "iot"}], "links": []})
        self.assertEqual(self.ask("offline switch")[1], ["sw2"])
        self.assertEqual(self.ask("switches")[1], ["sw1", "sw2"])
        for q, want in (("192.0.2.9", ["sw2"]), ("02:00:00:00:00:09", ["sw2"]), ("synthetic networks", ["sw1"]), ("online", ["sw1"])):
            self.assertEqual(self.ask(q)[1], want, q)
        self.assertEqual(self.ask("syn-b1")[0], ["SYN-B1"])
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"]["syn-m1"] = {"agent_id": "syn-m1", "hostname": "SYN-M1", "os": "Darwin 24", "customer_id": "syn-a"}
            st["agents"]["syn-l1"] = {"agent_id": "syn-l1", "hostname": "SYN-L1", "os": "Rocky 9", "customer_id": "syn-a"}
            rmm._save_state(self.d, st)
        self.assertEqual(self.ask("windows")[0], ["SYN-A1", "SYN-B1"], "Darwin has win in it")
        self.assertEqual((self.ask("macos")[0], self.ask("linux agent")[0], self.ask("av off")[0]), (["SYN-M1"], ["SYN-L1"], ["SYN-A1"]))

    def test_a_device_nobody_checked_is_not_online(self) -> None:
        res = self.call("GET", V + "ask?q=camera")[1]
        self.assertIsNone(res["matched_nodes"][0]["online"])

    def test_a_role_does_not_find_another_customers_endpoints(self) -> None:
        self.assertEqual(self.ask("windows")[0], ["SYN-A1", "SYN-B1"])
        self.assertEqual(self.ask("windows", TECH_A)[0], ["SYN-A1"])


if __name__ == "__main__":
    unittest.main()
