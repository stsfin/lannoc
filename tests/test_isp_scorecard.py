"""ISP scorecard and the internet part of the health score: measured values or none (made-up history)."""
import _paths  # noqa: F401
import json
import tempfile
import time
import unittest
from pathlib import Path

import lannoc_isp_uptime
import lannoc_status_history
import lannoc_wan_speedtest
from lannoc_health_score import compute_health_score


def iso(ago):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - ago))


class IspScorecardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_isp_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.topo = {"nodes": [{"id": "isp", "label": "Fibre", "category": "wan", "online": True}, {"id": "pc", "label": "PC", "category": "pc", "online": True}]}

    def score(self, events=(), **cfg):
        return lannoc_isp_uptime.compute_isp_sla({"ispSla": cfg}, {"events": list(events)}, self.topo, self.d)

    def test_nothing_measured_is_no_data(self):
        res = self.score()
        self.assertEqual([res[k] for k in ("uptimePct", "slaMet", "avgDownMbps", "downCompliancePct")], [None] * 4)
        self.assertEqual((res["config"]["planDownMbps"], res["hasLine"]), (None, True))
        health = compute_health_score(self.topo, res)
        self.assertEqual((health["score"], health["breakdown"]["wanSla"]["uptimePct"], health["breakdown"]["wanSla"]["score"]), (100, None, None))

    def test_uptime_outages_and_speed(self):
        day = time.strftime("%Y-%m-%d", time.gmtime())
        lannoc_status_history._path(self.d).parent.mkdir(parents=True, exist_ok=True)
        lannoc_status_history._path(self.d).write_text(json.dumps({"days": {day: {"isp": [95, 5], "pc": [0, 50]}}}), encoding="utf-8")
        for down in (400, 600):
            lannoc_wan_speedtest.run_speedtest(self.d, probe_fn=lambda d=down: {"ok": True, "down_mbps": d, "up_mbps": 50, "idle_ms": 10, "loaded_ms": 20, "jitter_ms": 1, "loss_pct": 0})
        ev = [{"ts": iso(100), "kind": "offline", "nodeId": "isp"}, {"ts": iso(3000), "kind": "online", "nodeId": "isp"},
              {"ts": iso(3600), "kind": "offline", "nodeId": "isp"}, {"ts": iso(3600), "kind": "offline", "nodeId": "pc"},
              {"ts": iso(40 * 86400), "kind": "offline", "nodeId": "isp"}]
        res = self.score(ev, planDownMbps=1000, slaTargetPct=99.5)
        self.assertEqual((res["uptimePct"], res["slaMet"], res["outageCount"]), (95.0, False, 2))
        self.assertEqual([(o["label"], bool(o["until"])) for o in res["outages"]], [("Fibre", False), ("Fibre", True)])
        self.assertEqual((res["speedTests"], res["avgDownMbps"], res["downCompliancePct"], res["upCompliancePct"]), (2, 500.0, 50.0, None))
        self.assertLess(compute_health_score(self.topo, res)["breakdown"]["wanSla"]["score"], 25)


if __name__ == "__main__":
    unittest.main()
