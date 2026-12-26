"""Live HTTP tests for file-mode topology optimistic concurrency (409 Conflict) and /api/topology/version."""
from __future__ import annotations

import copy
import unittest

from live_server import LiveServerCase


class TestTopologyFileModeConcurrency(LiveServerCase):
    def test_version_endpoint_and_stale_save_returns_409_conflict(self) -> None:
        st_v0, v0 = self.call("GET", "/api/topology/version")
        self.assertEqual(st_v0, 200, v0)
        self.assertTrue(v0.get("ok"))
        ver0 = int(v0["version"])

        st_t, topo = self.call("GET", "/api/topology")
        self.assertEqual(st_t, 200)

        # Save #1 with matching expectedVersion -> 200 and version increments
        t1 = copy.deepcopy(topo)
        t1["expectedVersion"] = ver0
        st_s1, res1 = self.call("POST", "/api/save-topology", t1)
        self.assertEqual(st_s1, 200, res1)
        ver1 = int(res1["version"])
        self.assertGreater(ver1, ver0)

        # /api/topology/version reflects new version
        st_v1, v1 = self.call("GET", "/api/topology/version")
        self.assertEqual(st_v1, 200)
        self.assertEqual(int(v1["version"]), ver1)

        # Save #2 with stale expectedVersion (ver0) -> 409 Conflict
        t2 = copy.deepcopy(topo)
        t2["expectedVersion"] = ver0
        st_s2, res2 = self.call("POST", "/api/save-topology", t2)
        self.assertEqual(st_s2, 409, res2)
        self.assertEqual((res2.get("conflict"), res2.get("error_key")), (True, "bmErrConflict"))
        self.assertEqual(int(res2.get("serverVersion") or 0), ver1)

        # Save #3 with current expectedVersion (ver1) -> 200 OK
        t3 = copy.deepcopy(topo)
        t3["expectedVersion"] = ver1
        st_s3, res3 = self.call("POST", "/api/save-topology", t3)
        self.assertEqual(st_s3, 200, res3)
        self.assertGreater(int(res3["version"]), ver1)


if __name__ == "__main__":
    unittest.main()
