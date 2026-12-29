"""Speed tests from start to end: a made-up line with a known speed, and a made-up Speedtest Tracker."""
import http.client
import http.server
import json
import threading
import time
import unittest

import live_server  # noqa: F401  (paths first)
import z9_wan_measure as measure
import z9_wan_speedtest as ws
from live_server import LiveServerCase


def serve(case, handler):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    srv.handle_error = lambda *a: None  # a test ends by hanging up
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    case.addCleanup(srv.server_close)
    case.addCleanup(srv.shutdown)
    return srv.server_address[1]


class Quiet(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def answer(self, status, body=b"{}"):
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class LineMeasurementTests(unittest.TestCase):
    """The line of the test server: slow at first, then 10 MB/s over all connections (80 Mbit/s)."""

    def line(self, status=200):
        class Line(Quiet):
            def do_GET(self):
                if status != 200:
                    return self.answer(status)
                size = int(self.path.rsplit("=", 1)[1])
                self.send_response(200)
                self.send_header("Content-Length", str(size))
                self.end_headers()
                t0, sent = time.perf_counter(), 0
                try:
                    while sent < size:
                        time.sleep(0.01)
                        at = time.perf_counter() - t0
                        due = min(size, int(10_000_000 / measure.STREAMS * max(0.0, at - 0.3)))
                        self.wfile.write(b"0" * (due - sent))
                        sent = due
                except OSError:
                    pass

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"])) if status == 200 else None
                self.answer(status)
        port = serve(self, Line)
        for name, value in (("HOST", "127.0.0.1"), ("PORT", port), ("MAX_SEC", 1.5)):
            self.addCleanup(setattr, measure, name, getattr(measure, name))
            setattr(measure, name, value)
        self.addCleanup(setattr, measure, "_connect", measure._connect)
        measure._connect = lambda address, timeout: http.client.HTTPConnection(address, port, timeout=timeout)

    def test_the_start_up_of_the_connections_does_not_count(self):
        self.line()
        for _ in range(3):  # a busy computer starts the connections late; with the start-up counted, no try comes near 80
            got = measure.measure_line()
            self.assertTrue(got["ok"], got)
            if abs(got["down_mbps"] - 80.0) <= 12:
                break
        self.assertAlmostEqual(got["down_mbps"], 80.0, delta=12)
        self.assertGreater(got["up_mbps"], 100)
        self.assertIsNotNone(got["bloat_ms"])

    def test_a_used_up_allowance_is_said_so(self):
        self.line(status=429)
        got = measure.measure_line()
        self.assertEqual((got["ok"], got["error_key"]), (False, "speedErrLimit"))

    def test_only_the_steady_part_is_counted(self):
        self.assertEqual(measure.steady_mbps([(0.0, 0), (1.0, 0), (3.0, 25_000_000)]), 100.0)
        self.assertEqual(measure.steady_mbps([(0.0, 0)]), 0.0)
        self.assertEqual(measure.steady_mbps([(0.0, 0), (0.1, 25_000_000), (0.2, 25_000_000)]), 1000.0)  # all sent at once


def row(number, day, mbps, status="completed", **more):
    return {"id": number, "ping": 15.71, "download": mbps * 125_000, "download_bits": mbps * 1_000_000, "upload_bits": 96_590_000, "status": status,
            "created_at": f"2026-12-{day:02d} 10:00:00", "data": {"timestamp": f"2026-12-{day:02d}T08:00:00Z", "server": {"name": "Made-up ISP"}}, **more}


class TrackerTests(LiveServerCase):
    def setUp(self):
        super().setUp()
        self.rows = [row(n, n, 1900 + n) for n in range(1, 22)]
        self.may_run, self.asked = 201, []
        case = self

        class Tracker(Quiet):
            def do_GET(self):
                case.asked.append((self.path, self.headers.get("Authorization")))
                if self.path.startswith("/api/v1/results/"):
                    found = [r for r in case.rows if str(r["id"]) == self.path.rsplit("/", 1)[1]]
                    if found and found[0]["status"] == "running":
                        found[0].update(row(found[0]["id"], 23, 1973))
                        return self.answer(200, json.dumps({"data": {**found[0], "status": "running"}}).encode())
                    return self.answer(200, json.dumps({"data": found[0]}).encode()) if found else self.answer(404)
                rows = sorted(case.rows, key=lambda r: r["created_at"], reverse="sort=-created_at" in self.path)
                self.answer(200, json.dumps({"data": rows[:15]}).encode())  # a page

            def do_POST(self):
                if case.may_run == 201:
                    case.rows.append({"id": 99, "status": "running", "created_at": "2026-12-23 10:00:00"})
                self.answer(case.may_run, json.dumps({"data": {"id": 99, "status": "waiting"}}).encode())
        self.port = serve(self, Tracker)
        import z9_speedtest_tracker as tracker
        self.addCleanup(setattr, tracker.run_test, "__defaults__", tracker.run_test.__defaults__)
        tracker.run_test.__defaults__ = (3.0, 0.02)
        self.call("POST", "/api/settings", {"speedtestTracker": {"enabled": True, "host": "127.0.0.1", "port": self.port, "useForIspTest": True, "token": "made-up-token"}})
        ws.clear_history(self.d)
        ws.record_samples(self.d, [{"ts": "2026-12-22T18:57:00Z", "down_mbps": 146.1, "idle_ms": 27.5, "bytes": 8_000_000}], source="v42")

    def test_the_newest_results_come_and_the_old_small_test_is_left_out(self):
        got = self.call("POST", "/api/speedtest-tracker/sync", {})[1]
        self.assertEqual((got["latest"]["mbps"], got["count"]), (1921, 15))
        shown = self.call("GET", "/api/v42/speedtest")[1]["history"]
        self.assertEqual((shown[-1]["downMbps"], shown[-1]["upMbps"], shown[-1]["ts"]), (1921, 96.59, "2026-12-21T08:00:00Z"))
        self.assertNotIn(146.1, [h["downMbps"] for h in shown])
        rmm = self.call("GET", "/api/v56/wan-speedtest")[1]
        self.assertEqual((rmm["source"], rmm["summary"]["latest"]["grade"], rmm["summary"]["avg_bloat_ms"]), ("speedtest-tracker", "", None))

    def test_every_button_starts_a_test_on_the_tracker(self):
        for path in ("/api/isp-speedtest", "/api/v42/speedtest/run", "/api/v56/wan-speedtest/run"):
            self.rows = [r for r in self.rows if r["id"] != 99]
            got = self.call("POST", path, {})[1]
            self.assertTrue(got["ok"], got)
            self.assertEqual(self.call("GET", "/api/v42/speedtest")[1]["history"][-1]["downMbps"], 1973)

    def test_a_token_that_may_only_read_is_explained_and_the_results_still_come(self):
        self.may_run = 403
        got = self.call("POST", "/api/isp-speedtest", {})[1]
        self.assertEqual((got["ok"], got["error_key"], got["history"][-1]["mbps"]), (False, "stErrRight", 1921))

    def test_a_failed_test_gives_no_sample(self):
        self.rows = [row(1, 1, 0, status="failed"), row(2, 2, 900, status="running")]
        got = self.call("POST", "/api/speedtest-tracker/test", {})[1]
        self.assertEqual((got["ok"], got["error_key"]), (False, "stErrNone"))

    def test_the_saved_token_does_not_follow_a_new_address(self):
        got = self.call("POST", "/api/speedtest-tracker/test", {"host": "127.0.0.2", "port": self.port})[1]
        self.assertEqual((got["error_key"], self.asked), ("errSecretNewAddress", []))

    def test_a_result_kept_under_the_time_without_a_zone_is_not_doubled(self):
        ws.record_samples(self.d, [{"ts": "2026-12-21 10:00:00", "mbps": 1921, "uploadMbps": 96.59, "latencyMs": 15.7}], source="speedtest-tracker")
        self.call("POST", "/api/speedtest-tracker/sync", {})
        self.assertEqual([r["down_mbps"] for r in ws.get_status(self.d, {})["history"]].count(1921), 1)

    def test_a_scan_reads_the_tracker(self):
        ws.sync_on_scan(self.d, self.sm._read_settings_file(), print)
        until = time.time() + 5
        while time.time() < until and not self.call("GET", "/api/v42/speedtest")[1]["history"]:
            time.sleep(0.05)
        self.assertEqual(self.call("GET", "/api/v42/speedtest")[1]["history"][-1]["downMbps"], 1921)

    def test_two_tests_do_not_share_the_line(self):
        with ws._ONE_TEST:
            self.assertEqual(self.call("POST", "/api/v42/speedtest/run", {})[1]["error_key"], "speedErrBusy")


if __name__ == "__main__":
    unittest.main()
