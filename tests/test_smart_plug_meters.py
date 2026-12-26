"""Tests for smart plug measured watts, kWh, Kasa TCP :9999 XOR-JSON meter reading, and history."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import socket
import struct
import threading
import unittest
from typing import Any

import lannoc_smart_plug_meters as spm
import lannoc_tplink as tp
import live_server


def _start_mock_kasa(reply_obj: dict[str, Any]) -> tuple[socket.socket, int]:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(4)
    port = srv.getsockname()[1]

    def loop() -> None:
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                break
            with conn:
                hdr = conn.recv(4)
                if len(hdr) == 4:
                    ln = struct.unpack(">I", hdr)[0]
                    _ = conn.recv(ln)
                conn.sendall(tp._tplink_xor_encrypt(json.dumps(reply_obj)))

    threading.Thread(target=loop, daemon=True).start()
    return srv, port


class TestSmartPlugMeters(live_server.LiveServerCase):
    def setUp(self) -> None:
        (self.d / "smart_plug_meters.json").unlink(missing_ok=True)

    def test_parse_kasa_v1_and_v2_emeter(self) -> None:
        self.assertEqual(spm.parse_kasa_emeter({"power": 42.3, "total": 12.567}), (42.3, 12.567))
        self.assertEqual(spm.parse_kasa_emeter({"power_mw": 68400, "total_wh": 23450}), (68.4, 23.45))
        self.assertEqual(spm.parse_kasa_emeter({"err_code": -2}), (None, None))

    def test_kasa_tcp_poll_history_and_linked_device_watts_over_http(self) -> None:
        mock_reply = {
            "system": {"get_sysinfo": {"alias": "NAS Plug", "model": "HS110(EU)", "mac": "AA:BB:CC:DD:EE:FF", "relay_state": 1, "rssi": -48}},
            "emeter": {"get_realtime": {"power_mw": 54200, "total_wh": 18750, "err_code": 0}},
        }
        srv, port = _start_mock_kasa(mock_reply)
        self.addCleanup(srv.close)

        # Poll mock Kasa plug over real local TCP :port via HTTP route
        st, res = self.call("POST", "/api/v62/smart-plugs/meter-read", {"kind": "kasa", "host": "127.0.0.1", "port": port, "nodeId": "nas-1"})
        self.assertEqual(st, 200)
        self.assertTrue(res["ok"])
        self.assertEqual(res["watts"], 54.2)
        self.assertEqual(res["kwhTotal"], 18.75)
        self.assertEqual(res["historyCount"], 1)

        # Second reading appends to history
        st2, res2 = self.call("POST", "/api/v62/smart-plugs/meter-read", {"kind": "kasa", "host": "127.0.0.1", "port": port, "nodeId": "nas-1"})
        self.assertEqual(st2, 200)
        self.assertEqual(res2["historyCount"], 2)

        # GET returns meter + byNode index for powered device
        st_g, lst = self.call("GET", "/api/v62/smart-plugs/meters")
        self.assertEqual(st_g, 200)
        self.assertEqual(len(lst["meters"]), 1)
        self.assertEqual(lst["byNode"]["nas-1"]["watts"], 54.2)
        self.assertEqual(lst["byNode"]["nas-1"]["kwhTotal"], 18.75)

        # A plug without a meter says so
        none, none_port = _start_mock_kasa({"system": {"get_sysinfo": {"alias": "Lamp"}}, "emeter": {"get_realtime": {"err_code": -1}}})
        self.addCleanup(none.close)
        st_n, no = self.call("POST", "/api/v62/smart-plugs/meter-read", {"kind": "kasa", "host": "127.0.0.1", "port": none_port})
        self.assertEqual((st_n, no["error_key"]), (400, "errPlugNoMeter"))

        # Non-kasa meter sample (e.g. DIRIGERA / Homey / Shelly) also persists cleanly
        st_s, sres = self.call("POST", "/api/v62/smart-plugs/meter-read", {"kind": "dirigera", "plugId": "plug-rack-2", "watts": 19.5, "kwhTotal": 4.2, "nodeId": "sw-1"})
        self.assertEqual(st_s, 200)
        self.assertEqual(sres["meter"]["watts"], 19.5)


if __name__ == "__main__":
    unittest.main()
