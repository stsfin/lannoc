"""Topology time travel: one diff over saved snapshots, Git backup commits and the live map (synthetic data)."""
import _paths  # noqa: F401
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import lannoc_time_travel as tt
import lannoc_warranty_wiki as warranty_wiki
import lannoc_watchtower_arp as watchtower

TOPO_A = {
    "nodes": [
        {"id": "gw", "label": "Gateway", "ip": "192.168.50.1", "online": True, "room": "Rack"},
        {"id": "sw", "label": "Switch", "ip": "192.168.50.2", "online": True, "room": "Rack"},
        {"id": "nas", "label": "NAS", "ips": ["192.168.50.10"], "status": "online", "room": "Rack"},
    ],
    "links": [{"source": "gw", "target": "sw"}, {"source": "sw", "target": "nas"}],
}
TOPO_B = {
    "nodes": [
        {"id": "gw", "label": "Gateway", "ip": "192.168.50.1", "online": True, "room": "Rack"},
        {"id": "sw", "label": "Switch", "ip": "192.168.50.2", "online": False, "room": "Rack"},
        {"id": "nas", "label": "NAS", "ip": "192.168.50.11", "status": "online", "room": "Office"},
        {"id": "ap", "label": "Access Point", "ip": "192.168.50.20", "online": True},
    ],
    "links": [{"source": "gw", "target": "sw"}, {"from": "sw", "to": "ap"}],
}


def _ids(rows):
    return sorted(r["id"] for r in rows)


class TimeTravelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_tt_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def _snap(self, topo, label=""):
        return tt.save_topology_snapshot(self.d, topo, label)["snapshot"]["id"]

    def test_snapshot_to_snapshot_both_directions(self):
        a, b = self._snap(TOPO_A, "before"), self._snap(TOPO_B, "after")
        fwd = tt.compare(self.d, a, b)
        self.assertTrue(fwd["ok"])
        self.assertEqual(_ids(fwd["added"]), ["ap"])
        self.assertEqual(fwd["removed"], [])
        self.assertEqual(_ids(fwd["went_offline"]), ["sw"])
        self.assertEqual(fwd["came_online"], [])
        self.assertTrue(fwd["status_compared"])
        nas = next(c for c in fwd["changed"] if c["id"] == "nas")
        self.assertEqual((nas["oldIp"], nas["newIp"], nas["oldRoom"], nas["newRoom"]), ("192.168.50.10", "192.168.50.11", "Rack", "Office"))
        self.assertEqual(fwd["links_added"], ["sw->ap"])
        self.assertEqual(fwd["links_removed"], ["sw->nas"])
        back = tt.compare(self.d, b, a)
        self.assertEqual(_ids(back["removed"]), ["ap"])
        self.assertEqual(_ids(back["came_online"]), ["sw"])
        self.assertEqual(back["links_added"], ["sw->nas"])
        # the MSP hub's old name gives the same answer
        self.assertEqual(warranty_wiki.diff_topology_snapshots(self.d, a, b)["added"], fwd["added"])

    def test_snapshot_against_live_map(self):
        a = self._snap(TOPO_A)
        res = tt.compare(self.d, a, "live", TOPO_B)
        self.assertEqual(_ids(res["added"]), ["ap"])
        self.assertEqual(res["to"]["kind"], "live")
        self.assertEqual(tt.compare(self.d, "live", "live", TOPO_A)["added"], [])

    def test_list_save_and_old_snapshot_rows(self):
        # a snapshot saved by the old code: no room, online as a plain bool, links as strings
        old = [{"id": "snap_old1", "ts": "2026-12-01T10:00:00Z", "label": "old", "nodes": [{"id": "gw", "label": "Gateway", "ip": "192.168.50.1", "online": True}], "links": ["gw->sw"]}]
        (self.d / "timemachine_snapshots.json").write_text(json.dumps(old), encoding="utf-8")
        new_id = self._snap(TOPO_A, "now")
        listed = tt.list_topology_snapshots(self.d)["snapshots"]
        self.assertEqual([s["id"] for s in listed], [new_id, "snap_old1"], "newest first")
        self.assertEqual(listed[0]["node_count"], 3)
        res = tt.compare(self.d, "snap_old1", new_id)
        self.assertEqual(_ids(res["added"]), ["nas", "sw"])
        self.assertEqual(res["changed"], [], "room is only compared where both sides record it")
        self.assertEqual(res["links_added"], ["sw->nas"])
        src = tt.list_sources(self.d)
        self.assertEqual(len(src["snapshots"]), 2)
        self.assertFalse(src["git"]["available"])

    def test_keeps_only_the_newest_snapshots(self):
        for i in range(tt.MAX_SNAPSHOTS + 3):
            self._snap({"nodes": [{"id": f"n{i}"}]}, str(i))
        rows = json.loads((self.d / "timemachine_snapshots.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), tt.MAX_SNAPSHOTS)
        self.assertEqual(rows[-1]["label"], str(tt.MAX_SNAPSHOTS + 2))

    def test_bad_references(self):
        self.assertFalse(tt.compare(self.d, "snap_nope", "live", TOPO_A)["ok"])
        self.assertFalse(tt.compare(self.d, "git:zz", "live", TOPO_A)["ok"])
        self.assertFalse(tt.compare(self.d, "git:abcdef1", "live", TOPO_A)["ok"], "no Git backup repo")
        with self.assertRaises(ValueError):
            watchtower.diff_timetravel_snapshot(self.d, TOPO_A, "not-hex!")

    @unittest.skipUnless(shutil.which("git"), "git not installed")
    def test_git_commits_as_a_source(self):
        repo = self.d / "git-backup"
        repo.mkdir()
        git = ["git", "-C", str(repo), "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
        subprocess.run(git[:3] + ["init", "-q"], check=True)
        topo_git = {"nodes": [{"id": n["id"], "label": n["label"], "ip": n.get("ip") or n["ips"][0], "room": n["room"]} for n in TOPO_A["nodes"]], "links": TOPO_A["links"]}
        (repo / "topology.json").write_text(json.dumps(topo_git), encoding="utf-8")
        subprocess.run(git + ["add", "topology.json"], check=True)
        subprocess.run(git + ["commit", "-q", "-m", "backup 1"], check=True)
        listed = tt.list_git_snapshots(self.d)
        self.assertTrue(listed["available"])
        ref = listed["snapshots"][0]["ref"]
        self.assertTrue(ref.startswith("git:"))
        res = tt.compare(self.d, ref, "live", TOPO_B)
        self.assertTrue(res["ok"])
        self.assertEqual(_ids(res["added"]), ["ap"])
        self.assertFalse(res["status_compared"], "topology.json in Git has no online status")
        self.assertEqual(res["went_offline"], [])
        self.assertEqual(next(c for c in res["changed"] if c["id"] == "nas")["newRoom"], "Office")
        # the Tools card's old route answers with the old fields plus the new ones
        old = watchtower.diff_timetravel_snapshot(self.d, TOPO_B, listed["snapshots"][0]["fullSha"])
        self.assertEqual(old["sha"], listed["snapshots"][0]["sha"])
        self.assertEqual(_ids(old["added"]), ["ap"])
        # a Git commit and a saved snapshot can be compared with each other
        snap = self._snap(TOPO_B)
        self.assertEqual(_ids(tt.compare(self.d, ref, snap)["added"]), ["ap"])


if __name__ == "__main__":
    unittest.main()
