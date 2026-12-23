"""Fibre modems: values from made-up pages and APIs, and a clear answer when there are none."""
import _paths  # noqa: F401
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import fiber_ont_client as ont
from lannoc_common import KeyedError

HUAWEI = """<script>function stOpticInfo(domain,LinkStatus,transOpticPower,revOpticPower,voltage,temperature,bias)
{this.domain = domain;}
var opticInfos = new Array(new stOpticInfo("InternetGatewayDevice\\x2eX","ok","2\\x2e31","\\x2d19\\x2e47","3286","47","12"),null);</script>"""


class Modem(BaseHTTPRequestHandler):
    def do_GET(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n)) if n else None
        self.server.seen.append((self.path, body))
        page = self.server.pages.get(self.path)
        text = page(body) if callable(page) else page
        raw = (text or "not here").encode()
        self.send_response(200 if text else 404)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    do_POST = do_GET

    def log_message(self, *_a):
        pass


class FibreModemTests(unittest.TestCase):
    def modem(self, pages, **cfg):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Modem)
        srv.pages, srv.seen = pages, []
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.srv = srv
        with mock.patch.object(ont, "_probe_snmp_fallback", return_value={}):
            return ont.probe_fiber_ont({"host": "127.0.0.1", "port": srv.server_port, **cfg})

    def refused(self, *args, **kw):
        with self.assertRaises(KeyedError) as e:
            self.modem(*args, **kw)
        return e.exception.key

    def test_huawei_values_by_their_names(self):
        res = self.modem({"/html/amp/opticinfo/opticinfo.asp": HUAWEI}, model="huawei_hg8012hv6")
        self.assertEqual([res[k] for k in ("rxDbm", "txDbm", "voltageV", "tempC", "biasMa")], [-19.47, 2.31, 3.29, 47.0, 12.0])

    def test_state_of_the_line(self):
        for page, state, up in (("<td>State</td><td>O5</td> Rx power: -20.1 dBm", "O5", True), ("<b>O2</b> Rx power: -31 dBm", "O2", False),
                                ("Rx optical power -18.2 dBm", "", None)):
            res = self.modem({"/status.cgi": page})
            self.assertEqual((res["ponState"], res["linkUp"]), (state, up))

    def test_inteno_signs_in(self):
        def ubus(body):
            sid, obj, method, args = body["params"]
            if (obj, method) == ("session", "login"):
                ok = args["password"] == "SYN"
                return json.dumps({"result": [0, {"ubus_rpc_session": "s1"}] if ok else [6]})
            answers = {"system": {"model": "EG400AC", "uptime": 3600}, "network.interface.wan": {"up": True, "ipv4-address": [{"address": "192.0.2.7"}]},
                       "sfp.ddm": {"rx_power": "-17.5", "tx_power": "1.9"}}
            return json.dumps({"result": [0, answers[obj]] if sid == "s1" and obj in answers else [4]})
        res = self.modem({"/ubus": ubus}, model="inteno_eg400ac", password="SYN")
        self.assertEqual((res["model"], res["linkUp"], res["wanIp"], res["rxDbm"]), ("EG400AC", True, "192.0.2.7", -17.5))
        self.assertEqual(self.refused({"/ubus": ubus}, model="inteno_eg400ac", password="wrong"), "vndErrLogin")

    def test_any_web_page_is_no_modem(self):
        self.assertEqual(self.refused({"/": "<h1>Welcome</h1>"}, model="alcatel_nokia"), "fiberErrNoValues")
        self.assertEqual(self.refused({"/": "<h1>Welcome</h1>"}), "fiberErrNone")

    def test_address_is_only_a_host(self):
        for bad in ("", "http://192.0.2.1", "192.0.2.1:80", "a/b"):
            with self.assertRaises(KeyedError) as e:
                ont.validate_fiber_host(bad)
            self.assertEqual(e.exception.key, "fiberErrHost")

    def test_card_keeps_its_settings_on_failure(self):
        with mock.patch.object(ont, "probe_fiber_ont", side_effect=KeyedError("fiberErrNone", "x")):
            res = ont.fetch_fiber_overview({"fiberOnt": {"enabled": True, "host": "192.0.2.1"}})
        self.assertEqual([res[k] for k in ("ok", "enabled", "configured", "error_key")], [False, True, True, "fiberErrNone"])


if __name__ == "__main__":
    unittest.main()
