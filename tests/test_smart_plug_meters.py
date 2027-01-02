"""Synthetic tests for smart plug metering: KLAP v2 encryption/handshake, scheduled polling, DIRIGERA/Homey watts, and live HTTP routes."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import hashlib
import http.server
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import dirigera_client as dc
import homey_client as hc
import z9_smart_plug_meters as spm
import z9_tplink as tp
import dirigera_client
import z9_warroom as wr
from live_server import LiveServerCase


class _FakeKlapServer:
    """Real loopback HTTP server implementing TP-Link KLAP v2 handshake1/handshake2/request."""

    def __init__(self, username: str, password: str, watts_mw: int = 84500, month_wh: int = 12340):
        # From the protocol's description, not from the functions under test, which would agree with their own mistakes.
        self.auth_hash = hashlib.sha256(hashlib.sha1(username.encode()).digest() + hashlib.sha1(password.encode()).digest()).digest()
        self.remote_seed = b"0123456789abcdef"
        self.watts_mw = watts_mw
        self.month_wh = month_wh
        self.session: dict[str, object] = {}
        parent = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length)
                if self.path == "/app/handshake1":
                    parent.session["local_seed"] = body
                    server_hash = hashlib.sha256(body + parent.remote_seed + parent.auth_hash).digest()
                    self.send_response(200)
                    self.send_header("Set-Cookie", "TP_SESSIONID=SYN123")
                    self.end_headers()
                    self.wfile.write(parent.remote_seed + server_hash)
                    return
                if self.path == "/app/handshake2":
                    local_seed = parent.session["local_seed"]
                    expected = hashlib.sha256(parent.remote_seed + local_seed + parent.auth_hash).digest()
                    if body != expected:
                        self.send_response(403)
                        self.end_headers()
                        return
                    base = local_seed + parent.remote_seed + parent.auth_hash
                    key, iv = hashlib.sha256(b"lsk" + base).digest()[:16], hashlib.sha256(b"iv" + base).digest()
                    iv_prefix, seq, sig = iv[:12], int.from_bytes(iv[-4:], "big", signed=True), hashlib.sha256(b"ldk" + base).digest()[:28]
                    parent.session.update({"key": key, "iv_prefix": iv_prefix, "seq": seq, "sig": sig})
                    self.send_response(200)
                    self.end_headers()
                    return
                if self.path.startswith("/app/request?seq="):
                    seq = int(self.path.split("seq=", 1)[1])
                    if seq != parent.session["seq"] + 1:  # a real plug counts along
                        self.send_response(403)
                        self.end_headers()
                        return
                    parent.session["seq"] = seq
                    key, iv_prefix, sig = parent.session["key"], parent.session["iv_prefix"], parent.session["sig"]
                    req_obj = json.loads(tp.klap_decrypt(key, iv_prefix, sig, seq, body).decode("utf-8"))
                    if req_obj.get("method") == "get_device_info":
                        reply = {"error_code": 0, "result": {"nickname": base64.b64encode(b"Rack Tapo P115").decode(), "model": "P115", "device_on": True}}
                    else:
                        reply = {"error_code": 0, "result": {"current_power": parent.watts_mw, "month_energy": parent.month_wh}}
                    enc = tp.klap_encrypt(key, iv_prefix, sig, seq, json.dumps(reply).encode("utf-8"))
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(enc)
                    return
                self.send_response(404)
                self.end_headers()

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class TestSmartPlugMetersUnit(unittest.TestCase):
    def test_klap_v2_handshake_and_energy_read_end_to_end(self) -> None:
        srv = _FakeKlapServer("lab@example.com", "tapo-pass-123", watts_mw=67200, month_wh=15400)
        try:
            with tempfile.TemporaryDirectory() as td:
                d = Path(td)
                # Wrong password fails handshake cleanly
                bad = tp.probe_tplink_klap("127.0.0.1", "lab@example.com", "wrong-pw", port=srv.port)
                self.assertFalse(bad["ok"])
                # Correct password reads real encrypted KLAP v2 watts/kWh
                res = spm.poll_klap_plug(d, "127.0.0.1", "lab@example.com", "tapo-pass-123", port=srv.port, node_id="srv-1")
                self.assertTrue(res["ok"], res)
                self.assertEqual(res["label"], "Rack Tapo P115")
                self.assertEqual(res["watts"], 67.2)
                self.assertEqual(res["kwhTotal"], 15.4)
                listed = spm.list_plug_meters(d)
                self.assertEqual(listed["byNode"]["srv-1"]["watts"], 67.2)
                self.assertEqual(listed["byNode"]["srv-1"]["source"], "klap")
        finally:
            srv.close()

    def test_dirigera_and_homey_meters_saved_and_scheduled_poll_runs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            wr.set_smart_plug_link(d, "dirigera:plug-1", "nas-1")
            wr.set_smart_plug_link(d, "192.0.2.50", "switch-1")
            n1 = spm.record_hub_plug_meters(d, "dirigera", [
                {"id": "plug-1", "name": "INSPELNING NAS", "watts": 42.5, "kwhTotal": 8.12},
                {"id": "lamp-1", "name": "Desk Lamp", "watts": None, "kwhTotal": None},
            ])
            n2 = spm.record_hub_plug_meters(d, "homey", [
                {"id": "h-plug-2", "name": "Homey Office Plug", "watts": 19.0, "kwhTotal": 2.5},
            ])
            self.assertEqual((n1, n2), (1, 1))
            listed = spm.list_plug_meters(d)
            self.assertEqual(listed["byNode"]["nas-1"]["watts"], 42.5)
            self.assertEqual(listed["byNode"]["nas-1"]["source"], "dirigera")

            # Scheduled polling reads IP-linked plugs and records history
            fake_kasa = {"ok": True, "alias": "Switch Plug", "model": "HS110", "emeter": {"power_mw": 31500, "total_wh": 4200}}
            with mock.patch("z9_tplink.probe_tplink_smarthome", return_value=fake_kasa):
                out = spm.poll_all_scheduled_plugs(d)
            self.assertTrue(out["ok"])
            self.assertEqual(out["polled"], 1)
            listed2 = spm.list_plug_meters(d)
            self.assertEqual(listed2["byNode"]["switch-1"]["watts"], 31.5)


    def test_plugs_keep_the_name_and_room_of_the_hub(self) -> None:
        def raw(i: str, rel: str, kind: str, name: str, room: str = "", **attrs: object) -> dict:
            return {"id": i, "relationId": rel, "type": kind, "deviceType": kind, "isReachable": True, **({"room": {"name": room}} if room else {}),
                    "attributes": {"customName": name, "model": "SYNTHETIC plug", **attrs}}
        hub = [
            raw("a_1", "a", "outlet", "Freezer", "Kitchen", isOn=True), raw("a_2", "a", "meter", "SYNTHETIC plug", currentActivePower=60, totalEnergyConsumed=5),
            raw("b_1", "b", "outlet", "", "Office", currentActivePower=7), raw("c_1", "", "outlet", "Lamp", currentActivePower=3), raw("d_1", "", "outlet", "", currentActivePower=1)]
        client = dirigera_client.DirigeraClient(dirigera_client.DirigeraConfig(host="192.0.2.9", token="synthetic"))
        with tempfile.TemporaryDirectory() as td, mock.patch.object(client, "_request_json", side_effect=lambda *a, **k: (200, hub)):
            d = Path(td)
            shown = lambda: {m["plugId"]: (m["label"], m["room"]) for m in spm.list_plug_meters(d)["meters"]}  # noqa: E731
            spm.record_hub_plug_meters(d, "dirigera", client.fetch_snapshot()["devices"])
            self.assertEqual(shown(), {"dirigera:a_2": ("Freezer", "Kitchen"), "dirigera:b_1": ("SYNTHETIC plug", "Office"),
                                       "dirigera:c_1": ("Lamp", ""), "dirigera:d_1": ("SYNTHETIC plug", "")})
            hub[0]["attributes"]["customName"], hub[0]["room"] = "Cold box", {"name": "Cellar"}
            del hub[2]["room"]
            spm.record_hub_plug_meters(d, "dirigera", client.fetch_snapshot()["devices"])
            self.assertEqual((shown()["dirigera:a_2"], shown()["dirigera:b_1"][1]), (("Cold box", "Cellar"), ""), "renamed, moved and out of its room")
            spm.record_hub_plug_meters(d, "homey", [{"id": "h", "name": "Heater", "zone": "Hall", "watts": 9}])
            spm.record_plug_reading(d, "homey:h", 10)
            self.assertEqual(shown()["homey:h"], ("Heater", "Hall"))


class TestSmartPlugMetersHTTP(LiveServerCase):
    def test_meter_config_redacts_and_preserves_klap_password(self) -> None:
        st, saved = self.call("POST", "/api/v62/smart-plugs/meter-config", {
            "enabled": True,
            "intervalMinutes": 10,
            "klapUser": "admin@example.com",
            "klapPassword": "secret-klap-password",
        })
        self.assertEqual(st, 200, saved)
        self.assertTrue(saved["config"]["hasKlapPassword"])
        self.assertNotIn("klapPassword", saved["config"])

        # Partial update without password preserves the encrypted secret
        st2, saved2 = self.call("POST", "/api/v62/smart-plugs/meter-config", {"intervalMinutes": 15, "klapPassword": "__KEEP__"})
        self.assertEqual(st2, 200, saved2)
        self.assertEqual(saved2["config"]["intervalMinutes"], 15)
        self.assertTrue(saved2["config"]["hasKlapPassword"])
        raw_cfg = spm.get_meter_config(self.sm.DATA_DIR, include_secret=True)
        self.assertEqual(raw_cfg["klapPassword"], "secret-klap-password")


if __name__ == "__main__":
    unittest.main()
