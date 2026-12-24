"""WAN traceroute and the speed test's grade under load (/api/v62/wan-trace, /api/v62/bufferbloat). The traceroute program is replaced."""
from __future__ import annotations

import subprocess
import unittest
from types import SimpleNamespace
from unittest import mock

from live_server import LiveServerCase

RUN = "/api/v62/wan-trace/run"
OUT = """traceroute to 198.51.100.9 (198.51.100.9), 12 hops max
 1  192.168.77.1  1.0 ms  1.2 ms  1.1 ms
 2  100.64.0.1  8.0 ms  8.0 ms  8.0 ms
 3  10.9.0.1  9.0 ms  *  9.0 ms
 4  * * *
 5  203.0.113.5  60.0 ms  60.0 ms  60.0 ms
 6  198.51.100.9  61.0 ms  61.0 ms  61.0 ms
"""


class WanTraceTests(LiveServerCase):
    def setUp(self) -> None:
        for f in ("v62_wan_trace.json", "v62_bufferbloat.json", "wan_speedtest.json"):
            (self.d / f).unlink(missing_ok=True)

    def trace(self, target: str = "198.51.100.9", out: object = OUT, code: int = 0) -> tuple[int, dict, list]:
        real, seen = subprocess.run, []

        def fake(cmd, *a, **k):
            if cmd[0] not in ("traceroute", "tracert"):
                return real(cmd, *a, **k)
            seen.append(cmd)
            if isinstance(out, BaseException):
                raise out
            return SimpleNamespace(stdout=out, stderr="", returncode=code)
        with mock.patch("subprocess.run", fake):
            st, res = self.call("POST", RUN, {"target": target})
        return st, res, seen

    def test_hops_are_read_and_named(self) -> None:
        st, res, _ = self.trace()
        self.assertEqual(st, 200, res)
        self.assertEqual([(h["ip"], h["segment"]) for h in res["hops"]], [
            ("192.168.77.1", "LAN"), ("100.64.0.1", "ISP-CGNAT"), ("10.9.0.1", "ISP-CGNAT"), ("*", "timeout"), ("203.0.113.5", "IXP / Transit"), ("198.51.100.9", "Destination")])
        self.assertEqual(res["bottleneck"]["hop"], 5)
        self.assertTrue(res["reached"])
        self.assertAlmostEqual(res["hops"][2]["loss_pct"], 33.3, 1)
        self.assertEqual(self.call("GET", "/api/v62/wan-trace/last")[1]["hop_count"], 6)

    def test_one_slow_answer_is_not_where_the_delay_starts(self) -> None:
        """A router may take its time to answer traceroute itself: what passes through it is not slower."""
        _, res, _ = self.trace(out=" 1  192.168.77.1  1.0 ms\n 2  203.0.113.1  90.0 ms\n 3  203.0.113.5  9.0 ms\n 4  198.51.100.9  10.0 ms\n")
        self.assertEqual((res["bottleneck"], [h["spike"] for h in res["hops"]]), (None, [False] * 4))

    def test_a_route_inside_your_own_network(self) -> None:
        out = " 1  192.168.77.1  1.0 ms\n 2  10.1.0.1  1.0 ms\n 3  10.2.0.1  1.0 ms\n 4  10.3.0.9  1.0 ms\n"
        self.assertEqual([h["segment"] for h in self.trace("10.3.0.9", out)[1]["hops"]], ["LAN"] * 3 + ["Destination"])

    def test_a_name_without_an_address_is_named(self) -> None:
        import socket
        real = socket.getaddrinfo

        def lookup(host, *a, **k):
            if host == "no-such.example":
                raise socket.gaierror()
            return real(host, *a, **k)
        with mock.patch("socket.getaddrinfo", lookup):
            st, res, seen = self.trace("no-such.example")
        self.assertEqual((st, res.get("error_key"), res.get("error_params"), seen), (400, "traceErrName", {"name": "no-such.example"}, []))

    def test_a_target_that_was_not_reached_is_not_called_the_destination(self) -> None:
        _, res, _ = self.trace(out="\n".join(OUT.splitlines()[:6]))
        self.assertNotIn("Destination", [h["segment"] for h in res["hops"]])
        self.assertFalse(res["reached"])

    def test_ipv6_hops_are_read(self) -> None:
        _, res, _ = self.trace("2001:db8::9", " 1  fe80::1  1.0 ms  1.0 ms  1.0 ms\n 2  2001:db8::9  5.0 ms  5.0 ms  5.0 ms\n")
        self.assertEqual([h["ip"] for h in res["hops"]], ["fe80::1", "2001:db8::9"])

    def test_a_slow_trace_keeps_the_hops_it_found(self) -> None:
        st, res, _ = self.trace(out=subprocess.TimeoutExpired("traceroute", 1, output="\n".join(OUT.splitlines()[:4]).encode()))
        self.assertEqual((st, len(res["hops"])), (200, 3), res)

    def test_a_missing_or_failing_program_is_an_error(self) -> None:
        self.trace()
        for out, code in ((FileNotFoundError(), 0), ("", 1)):
            st, res, _ = self.trace(out=out, code=code)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), res)
        self.assertEqual(self.call("GET", "/api/v62/wan-trace/last")[1]["hop_count"], 6)

    def test_a_target_cannot_be_an_option(self) -> None:
        for bad in ("-w9999", "--help", "a b", "host;id", ""):
            st, res, seen = self.trace(bad)
            self.assertEqual((st, seen), (400, []), bad)

    def test_a_sample_lands_in_the_one_speed_test_history(self) -> None:
        st, res = self.call("POST", "/api/v62/bufferbloat/record", {"download_mbps": 100, "upload_mbps": 20, "unloaded_ms": 10, "loaded_ms": 90, "isp": "Synthetic ISP"})
        self.assertEqual((st, res["sample"]["grade"], res["sample"]["bloat_delta_ms"]), (200, "D", 80.0), res)
        hist = self.call("GET", "/api/v62/bufferbloat/history")[1]
        self.assertEqual((hist["latest"]["download_mbps"], hist["latest"]["isp"]), (100.0, "Synthetic ISP"))
        self.assertEqual(self.call("GET", "/api/v56/wan-speedtest")[1]["history"][0]["down_mbps"], 100.0)

    def test_a_measured_speed_test_is_in_the_bufferbloat_history(self) -> None:
        from lannoc_wan_speedtest import record_samples
        record_samples(self.d, [{"down_mbps": 50, "up_mbps": 10, "idle_ms": 10, "loaded_ms": 12}])
        self.assertEqual(self.call("GET", "/api/v62/bufferbloat/history")[1]["latest"]["grade"], "A+")

    def test_samples_of_the_old_second_store_move_over(self) -> None:
        import json
        (self.d / "v62_bufferbloat.json").write_text(json.dumps({"samples": [{"ts": "2026-01-01T00:00:00Z", "download_mbps": 77, "upload_mbps": 7, "unloaded_ms": 5, "loaded_ms": 6, "isp": "Old ISP"}]}), encoding="utf-8")
        for _ in range(2):
            self.assertEqual([(x["download_mbps"], x["isp"]) for x in self.call("GET", "/api/v62/bufferbloat/history")[1]["samples"]], [(77.0, "Old ISP")])

    def test_numbers_that_are_none_are_refused(self) -> None:
        for bad in ("abc", "nan", "inf", -5, None):
            self.assertEqual(self.call("POST", "/api/v62/bufferbloat/record", {"download_mbps": bad, "upload_mbps": 1, "unloaded_ms": 1, "loaded_ms": 1})[0], 400, bad)


if __name__ == "__main__":
    unittest.main()
