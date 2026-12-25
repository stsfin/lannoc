"""The Prometheus page: each series once, names escaped, odd values left out (made-up map)."""
import _paths  # noqa: F401
import re
import unittest

from lannoc_prometheus_metrics import format_prometheus_metrics


class PrometheusMetricsTests(unittest.TestCase):
    def page(self, **more):
        nas = lambda i, *pools: {"id": i, "label": i.upper(), "online": True, "metrics": {"pools": list(pools)}}
        topo = {"meta": {"router": {"wanDownMbps": 12.5, "wanUpMbps": "n/a"}}, "nodes": [
            nas("nas1", {"name": "tank", "status": "ONLINE", "freeBytes": 8_000_000_000_001}, {"name": 'a\\b "c"', "status": "DEGRADED", "freeBytes": "?"}),
            nas("nas2", {"name": "tank", "status": "FAULTED", "freeBytes": 5}), {"id": "x", "online": False, "metrics": {"pools": "none"}}], **more}
        return format_prometheus_metrics(topo, {"internetMs": 9})

    def test_values(self):
        lines = self.page().splitlines()
        for want in ("lanmap_nodes_total 3", "lanmap_nodes_online 2", "lanmap_nodes_offline 1", "lanmap_wan_rx_mbps 12.5", "lanmap_wan_latency_ms 9",
                     'lanmap_truenas_pool_free_bytes{nas="NAS1",node="nas1",pool="tank"} 8000000000001',
                     'lanmap_truenas_pool_healthy{nas="NAS1",node="nas1",pool="tank"} 1', 'lanmap_truenas_pool_healthy{nas="NAS2",node="nas2",pool="tank"} 0',
                     r'lanmap_truenas_pool_healthy{nas="NAS1",node="nas1",pool="a\\b \"c\""} 0'):
            self.assertIn(want, lines)
        self.assertNotIn("wan_tx", self.page(), "no value, no line")

    def test_format(self):
        page = self.page()
        series = [ln.rsplit(" ", 1)[0] for ln in page.splitlines() if not ln.startswith("#")]
        self.assertEqual(len(series), len(set(series)), "Prometheus keeps only the first of two equal series")
        names = [s.split("{")[0] for s in series]
        self.assertEqual(re.findall(r"# TYPE (\S+) gauge", page), list(dict.fromkeys(names)), "one block per metric")
        self.assertTrue(page.endswith("\n"))


if __name__ == "__main__":
    unittest.main()
