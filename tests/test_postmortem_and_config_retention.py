import _paths  # noqa: F401

import unittest

from live_server import LiveServerCase


class PostMortemAndConfigRetentionTests(LiveServerCase):
    def test_postmortem_delete_and_cap_notice_over_http(self):
        # Generate two post-mortems, verify list, delete one, verify 404 on repeat and unauthorized refused.
        st, r1 = self.call("POST", "/api/v49/postmortem/generate", {"title": "WAN Outage A", "durationMin": 10})
        self.assertEqual(st, 200)
        pm1 = r1["postmortem"]["id"]
        st, r2 = self.call("POST", "/api/v49/postmortem/generate", {"title": "WAN Outage B", "durationMin": 20})
        self.assertEqual(st, 200)
        pm2 = r2["postmortem"]["id"]

        st, lst = self.call("GET", "/api/v49/postmortem/list")
        self.assertEqual(st, 200)
        self.assertEqual(lst["limit"], 30)
        self.assertFalse(lst["capReached"])
        self.assertEqual(len(lst["postmortems"]), 2)

        # Unauthenticated delete must be refused (admin-protected POST).
        st, _ = self.call("POST", "/api/v49/postmortem/delete", {"id": pm1}, token=False)
        self.assertEqual(st, 401)

        # Authenticated delete succeeds.
        st, d_res = self.call("POST", "/api/v49/postmortem/delete", {"id": pm1})
        self.assertEqual(st, 200)
        self.assertTrue(d_res["ok"])
        self.assertEqual(d_res["deleted"], pm1)
        self.assertEqual(d_res["count"], 1)

        # Deleting again returns 404.
        st, _ = self.call("POST", "/api/v49/postmortem/delete", {"id": pm1})
        self.assertEqual(st, 404)

        # Fill up to 30 and verify capReached flips to True.
        for i in range(29):
            st, _ = self.call("POST", "/api/v49/postmortem/generate", {"title": f"Outage #{i}", "durationMin": 5})
            self.assertEqual(st, 200)
        st, lst30 = self.call("GET", "/api/v49/postmortem/list")
        self.assertEqual(st, 200)
        self.assertEqual(len(lst30["postmortems"]), 30)
        self.assertTrue(lst30["capReached"])

        # Deleting one drops below cap -> capReached becomes False.
        st, d_res2 = self.call("POST", "/api/v49/postmortem/delete", {"id": pm2})
        self.assertEqual(st, 200)
        self.assertFalse(d_res2["capReached"])

    def test_config_snapshot_picker_delete_and_retention_over_http(self):
        # Save 3 distinct snapshots for core-sw1.
        for idx, ver in enumerate(("v1", "v2", "v3"), 1):
            st, res = self.call(
                "POST",
                "/api/v39/config-snapshot",
                {"deviceId": "core-sw1", "config": f"hostname core-sw1\nversion {ver}\n"},
            )
            self.assertEqual(st, 200)
            self.assertEqual(res["count"], idx)

        # Diff snapshot 2 (oldest) vs 0 (newest) via a=2&b=0.
        st, diff_res = self.call("GET", "/api/v39/config-diff?device=core-sw1&a=2&b=0")
        self.assertEqual(st, 200)
        self.assertEqual(diff_res["idxA"], 2)
        self.assertEqual(diff_res["idxB"], 0)
        self.assertEqual(diff_res["maxSnapshots"], 0)
        self.assertEqual(len(diff_res["snapshots"]), 3)
        joined = "\n".join(diff_res["diff"])
        self.assertIn("-version v1", joined)
        self.assertIn("+version v3", joined)

        # Unauthenticated delete & retention must be refused.
        snap_to_del = diff_res["snapshots"][1]["id"]
        st, _ = self.call("POST", "/api/v39/config-snapshot/delete", {"deviceId": "core-sw1", "snapshotId": snap_to_del}, token=False)
        self.assertEqual(st, 401)
        st, _ = self.call("POST", "/api/v39/config-retention", {"maxSnapshots": 2}, token=False)
        self.assertEqual(st, 401)

        # Authenticated delete removes middle snapshot.
        st, del_res = self.call(
            "POST",
            "/api/v39/config-snapshot/delete",
            {"deviceId": "core-sw1", "snapshotId": snap_to_del},
        )
        self.assertEqual(st, 200)
        self.assertEqual(del_res["remaining"], 2)
        log = self.call("GET", "/api/v82/compliance-audit?q=config_snapshot.delete")[1]["records"]
        self.assertEqual([(r["target"], r["details"]["snapshot"]) for r in log], [("core-sw1", snap_to_del)])

        # Deleting missing snapshot returns 404.
        st, _ = self.call(
            "POST",
            "/api/v39/config-snapshot/delete",
            {"deviceId": "core-sw1", "snapshotId": snap_to_del},
        )
        self.assertEqual(st, 404)

        # Invalid retention values return 400.
        st, _ = self.call("POST", "/api/v39/config-retention", {"maxSnapshots": -1})
        self.assertEqual(st, 400)
        st, _ = self.call("POST", "/api/v39/config-retention", {"maxSnapshots": 999})
        self.assertEqual(st, 400)

        # Add a second device (edge-sw2) with 3 snapshots, and accept core-sw1's oldest snapshot as baseline.
        for ver in ("e1", "e2", "e3"):
            st, _ = self.call("POST", "/api/v39/config-snapshot", {"deviceId": "edge-sw2", "config": f"hostname edge-sw2\nver {ver}\n"})
            self.assertEqual(st, 200)
        st, sw1_before = self.call("GET", "/api/v39/config-diff?device=core-sw1")
        self.assertEqual(st, 200)
        baseline_id = sw1_before["snapshots"][-1]["id"]  # oldest snapshot on core-sw1
        st, _ = self.call("POST", "/api/v57/config-backup/accept-baseline", {"device_id": "core-sw1", "snapshot_id": baseline_id})
        self.assertEqual(st, 200)
        # Add a 3rd snapshot to core-sw1 so it has [newest, middle, baseline].
        st, _ = self.call("POST", "/api/v39/config-snapshot", {"deviceId": "core-sw1", "config": "hostname core-sw1\nversion v3b\n"})
        self.assertEqual(st, 200)

        # High limit (10) or unlimited (0) succeeds with zero confirmation needed.
        st, hi_res = self.call("POST", "/api/v39/config-retention", {"maxSnapshots": 10})
        self.assertEqual(st, 200)
        self.assertEqual(hi_res["pruned"], 0)
        st, unlim_res = self.call("POST", "/api/v39/config-retention", {"maxSnapshots": 0})
        self.assertEqual(st, 200)
        self.assertEqual(unlim_res["pruned"], 0)

        # Setting limit = 1 without confirmPrune -> 409 with exact counts, and NOTHING deleted!
        # core-sw1 has 3 snaps (baseline + newest kept -> 1 deleted); edge-sw2 has 3 snaps (no baseline -> 2 deleted). Total: 3 snaps across 2 devices.
        st, conf_res = self.call("POST", "/api/v39/config-retention", {"maxSnapshots": 1})
        self.assertEqual(st, 409)
        self.assertTrue(conf_res.get("needsConfirm"))
        self.assertEqual(conf_res.get("wouldDelete"), 3)
        self.assertEqual(conf_res.get("affectedDevices"), 2)
        st, sw1_check = self.call("GET", "/api/v39/config-diff?device=core-sw1")
        self.assertEqual(len(sw1_check["snapshots"]), 3)
        st, sw2_check = self.call("GET", "/api/v39/config-diff?device=edge-sw2")
        self.assertEqual(len(sw2_check["snapshots"]), 3)

        # Setting limit = 1 WITH confirmPrune=True prunes 3 snapshots and ALWAYS keeps core-sw1's accepted baseline.
        st, ret_prune = self.call("POST", "/api/v39/config-retention", {"maxSnapshots": 1, "confirmPrune": True})
        self.assertEqual(st, 200)
        self.assertEqual(ret_prune["pruned"], 3)
        st, sw1_after = self.call("GET", "/api/v39/config-diff?device=core-sw1")
        sw1_ids = [s["id"] for s in sw1_after["snapshots"]]
        self.assertIn(baseline_id, sw1_ids)
        self.assertEqual(len(sw1_ids), 2)
        st, sw2_after = self.call("GET", "/api/v39/config-diff?device=edge-sw2")
        self.assertEqual(len(sw2_after["snapshots"]), 1)

        # Raise to 2 (no pruning needed -> 200 without confirmPrune) and verify new saves stay capped at 2.
        st, _ = self.call("POST", "/api/v39/config-retention", {"maxSnapshots": 2})
        self.assertEqual(st, 200)

        st, s4 = self.call(
            "POST",
            "/api/v39/config-snapshot",
            {"deviceId": "core-sw1", "config": "hostname core-sw1\nversion v4\n"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(s4["count"], 2)

        st, after = self.call("GET", "/api/v39/config-diff?device=core-sw1")
        self.assertEqual(st, 200)
        self.assertEqual(after["maxSnapshots"], 2)
        self.assertEqual(len(after["snapshots"]), 2)
        self.assertIn(baseline_id, [s["id"] for s in after["snapshots"]])


if __name__ == "__main__":
    unittest.main()
