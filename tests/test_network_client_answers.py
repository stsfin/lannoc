"""What the clients of switches, routers, modems and servers make of the answers of a device: made-up devices on 127.0.0.1 that
speak the real protocols, with the wrong password, an error, a redirect or something else in the place of the usual answer."""
from __future__ import annotations

import _paths  # noqa: F401
import hashlib
import json
import socket
import threading
import unittest
from typing import Any, Callable
from unittest import mock

import aruba_central_client as central
import aruba_client as aruba
import ilo_client as ilo
import nebula_client as nebula
import routeros_client as ros
import sagemcom_client as sag
import snmp_client as snmp
import swos_client as swos
from http_recorder import Recorder
from lannoc_common import KeyedError

NOW = "2026-12-23T12:00:00+02:00"
MAC = "02:00:00:00:00:"


def topo(*nodes: dict[str, Any]) -> dict[str, Any]:
    return {"nodes": list(nodes), "links": []}


class DeviceCase(unittest.TestCase):
    def device(self, answer: Callable[..., tuple[Any, ...]], tls: bool = False) -> Recorder:
        rec = Recorder(answer, tls=tls)
        self.addCleanup(rec.close)
        return rec

    def refused(self, key: str, fetch: Callable[..., Any], *a: Any, **kw: Any) -> KeyedError:
        with self.assertRaises(KeyedError) as ctx:
            fetch(*a, **kw)
        self.assertEqual(ctx.exception.key, key, str(ctx.exception))
        return ctx.exception

    def redirecting(self, tls: bool = False) -> tuple[Recorder, Recorder]:
        """(the device, where it points to): a password must not follow."""
        other = self.device(lambda m, p, b: (200, {}))
        return self.device(lambda m, p, b: (302, "", {"Location": other.url + p}), tls), other


class IloTests(DeviceCase):
    SYSTEM = {"Model": "ProLiant Synthetic", "SerialNumber": "SYN1", "HostName": "syn-esx", "PowerState": "On", "Status": {"Health": "OK"}}

    def server(self, system: Any = None, status: int = 200) -> Recorder:
        def answer(m: str, p: str, b: Any) -> tuple[int, Any]:
            if p == "/redfish/v1/":
                return 200, {"RedfishVersion": "1.6.0"}  # answers to everybody
            return (status, system if system is not None else self.SYSTEM) if "Systems" in p else (status, {})
        return self.device(answer, tls=True)

    def fetch(self, rec: Recorder) -> dict[str, Any]:
        return ilo.IloClient(ilo.IloConfig()).fetch_snapshot("127.0.0.1", rec.port, "Administrator", "syn-pass", False)

    def test_wrong_password_is_no_success(self) -> None:
        self.refused("vndErrLogin", self.fetch, self.server(status=401))
        self.refused("errServiceAnswer", self.fetch, self.server(status=500))
        self.refused("errNotThisService", self.fetch, self.device(lambda m, p, b: (200, "<html>a printer</html>"), tls=True))

    def test_health_is_what_the_server_says(self) -> None:
        self.assertEqual(self.fetch(self.server())["health"], "OK")
        snap = self.fetch(self.server({"Model": "X", "PowerState": "Off"}))
        self.assertEqual(snap["health"], "")
        t = topo({"id": "s", "ips": ["127.0.0.1"], "online": True})
        ilo.apply_ilo_snapshot(t, snap, NOW, host="127.0.0.1")
        self.assertEqual((t["nodes"][0]["ilo"]["health"], t["nodes"][0]["online"]), ("", False))

    def test_password_stays_with_the_device(self) -> None:
        rec, other = self.redirecting(tls=True)
        self.refused("errRedirected", self.fetch, rec)
        self.assertEqual(other.calls, [])

    def test_attaches_to_the_right_device(self) -> None:
        snap = {**self.fetch(self.server()), "host": "192.0.2.10"}
        for label in ("Grain silo sensor", "Pilot light", "syn-esx-backup"):
            t = topo({"id": "a", "label": label, "ips": ["192.0.2.77"]})
            self.assertEqual(ilo.apply_ilo_snapshot(t, snap, NOW, host="192.0.2.10")["matched"], 0, label)
        for label in ("SYN-ESX", "HP MicroServer"):
            t = topo({"id": "a", "label": "Pilot"}, {"id": "b", "label": label})
            self.assertEqual(ilo.apply_ilo_snapshot(t, snap, NOW, host="192.0.2.10")["nodeId"], "b", label)
        t = topo({"id": "a", "label": "ProLiant 1"}, {"id": "b", "label": "ProLiant 2"})  # which one? ask
        self.assertEqual(ilo.apply_ilo_snapshot(t, snap, NOW, host="192.0.2.10")["matched"], 0)


class SwosTests(DeviceCase):
    SYS = "{upt:0x2710,mac:'020000000020',sid:'53594e31',id:'53796e',ver:'322e3137',brd:'435353333236',temp:0x1e}"
    LINK = "{en:0x3f,lnk:0x3f,dpx:0x3f,prt:0x06,sfp:0x02,sfpo:0x00,nm:['5031','5032','5033','5034','5035','5036'],spd:[0x02,0x03,0x04,0x05,0x06,0x01]}"

    def fetch(self, rec: Recorder, password: str = "syn") -> dict[str, Any]:
        return swos.SwosClient(swos.SwosConfig()).fetch_snapshot("127.0.0.1", rec.port, "admin", password)

    def switch(self, sys: str, link: str) -> Recorder:
        return self.device(lambda m, p, b: (200, {"/sys.b": sys, "/link.b": link}.get(p, "")))

    def test_a_wrong_address_is_explained(self) -> None:
        for host, key in (("", "hwErrHost"), ("192.0.2.1 x", "shErrHost")):
            with self.assertRaises(KeyedError) as cm:
                swos.validate_swos_host(host)
            self.assertEqual(cm.exception.key, key)

    def test_swos(self) -> None:
        snap = self.fetch(self.switch(self.SYS, self.LINK))
        self.assertEqual((snap["identity"], snap["board"], snap["mac"], snap["portCount"], snap["uptimeSec"]), ("Syn", "CSS326", MAC + "20", 6, 100))
        self.assertEqual([p["speed"] for p in snap["ports"]], ["1G", "10G", "5G", "2.5G", "40G", "100M"])
        self.assertEqual([p["sfp"] for p in snap["ports"]], [True, True, False, False, False, False])

    def test_swos_lite(self) -> None:
        sys = "{i01:0x100,i02:0x0a00000a,i03:'020000000021',i04:'53594e32',i05:'4c697465',i06:'322e31',i07:'435353363130',i0b:0x1}"
        link = "{i01:0x07,i0a:['5031','5032','5033'],i06:0x05,i07:0x05,i08:[0x02,0x07,0x05],i05:[0,0,0]}"
        snap = self.fetch(self.switch(sys, link))
        self.assertEqual((snap["identity"], snap["board"], snap["version"], snap["serial"], snap["mac"]), ("Lite", "CSS610", "2.1", "SYN2", MAC + "21"))
        self.assertEqual([(p["name"], p["up"], p["speed"]) for p in snap["ports"]], [("P1", True, "1G"), ("P2", False, "Down"), ("P3", True, "2.5G")])

    def test_something_else_answers(self) -> None:
        rec = self.device(lambda m, p, b: (200, "<html>a camera</html>"))
        self.refused("errNotThisService", self.fetch, rec)
        t = topo({"id": "s", "ips": ["192.0.2.20"], "ports": [80, 443]})
        swos.apply_swos_snapshot(t, {"ports": [], "portCount": 0}, NOW, host="192.0.2.20")
        self.assertEqual(t["nodes"][0]["ports"], [80, 443])

    def test_sign_in(self) -> None:
        ask = {"WWW-Authenticate": 'Digest realm="syn", nonce="abc", qop="auth"'}
        rec = self.device(lambda m, p, b: (401, "", ask))
        self.refused("vndErrLogin", self.fetch, rec)
        self.assertEqual(len(rec.calls), 2)  # the question and one try, not six
        self.assertEqual(self.fetch(self.switch(self.SYS, self.LINK), "")["board"], "CSS326")  # a new switch has no password
        rec, other = self.redirecting()
        self.refused("errRedirected", self.fetch, rec)
        self.assertEqual(other.calls, [])


class RouterOsRestTests(DeviceCase):
    IFACES = [{"name": f"vlan{i}", "type": "vlan", "running": "true"} for i in range(70)] + [
        {"name": "ether1", "type": "ether", "running": "true", "disabled": "false", "mac-address": MAC + "30"}]

    def fetch(self, rec: Recorder, password: str = "syn") -> dict[str, Any]:
        return ros.RouterOsClient(ros.RouterOsConfig()).fetch_snapshot(host="127.0.0.1", port=rec.port, https=False, password=password)

    def router(self, status: int = 200) -> Recorder:
        ans = {"/rest/system/resource": {"board-name": "RB5009", "version": "7.16"}, "/rest/system/identity": {"name": "MikroTik"}, "/rest/interface": self.IFACES}
        return self.device(lambda m, p, b: (status, ans.get(p, {})))

    def test_reads(self) -> None:
        snap = self.fetch(self.router(), "")
        self.assertEqual([p["name"] for p in snap["ports"]], ["ether1"])
        t = topo({"id": "other", "label": "MikroTik hAP in the attic", "ips": ["192.0.2.77"]}, {"id": "r", "label": "Router", "macs": [MAC + "30"]})
        self.assertEqual(ros.apply_routeros_snapshot(t, snap, NOW, host="192.0.2.30")["nodeId"], "r")
        t["nodes"].pop()
        self.assertEqual(ros.apply_routeros_snapshot(t, snap, NOW, host="192.0.2.31")["matched"], 0)

    def test_refusals(self) -> None:
        self.refused("vndErrLogin", self.fetch, self.router(401))
        self.refused("rosErrNoRest", self.fetch, self.router(404))
        self.refused("errNotThisService", self.fetch, self.device(lambda m, p, b: (200, "<html></html>")))
        rec, other = self.redirecting()
        self.refused("errRedirected", self.fetch, rec)
        self.assertEqual(other.calls, [])


class RouterOsApiTests(DeviceCase):
    """The binary API: words with a length in front, sentences that end with an empty word."""

    def router(self, old: bool = False, password: str = "syn", fatal: bool = False) -> int:
        srv = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(srv.close)
        long_name = "x" * 200  # its length takes two bytes
        challenge = "00112233445566778899aabbccddeeff"

        def send(conn: socket.socket, *words: str) -> None:
            for part in (b"".join(ros._encode_word(w) for w in words) + b"\x00",):
                for i in range(len(part)):  # byte by byte, as a slow line may deliver it
                    conn.sendall(part[i:i + 1])

        def read(conn: socket.socket) -> list[str]:
            words = []
            while True:
                n = ros._read_len(conn)
                if not n:
                    return words
                words.append(ros._read_exact(conn, n).decode())

        def serve() -> None:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            with conn:
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                good = False
                try:
                    while True:
                        w = read(conn)
                        if fatal:
                            send(conn, "!fatal", "too many sessions")
                            return
                        if w[0] == "/login":
                            if old and not any(x.startswith("=response=") for x in w):
                                send(conn, "!done", f"=ret={challenge}")
                                continue
                            want = "00" + hashlib.md5(b"\x00" + password.encode() + bytes.fromhex(challenge)).hexdigest()
                            good = f"=response={want}" in w if old else f"=password={password}" in w
                            if not good:
                                send(conn, "!trap", "=message=invalid user name or password (6)")
                            send(conn, "!done")
                        elif not good:
                            send(conn, "!trap", "=message=not logged in")
                            send(conn, "!done")
                        elif w[0] == "/system/resource/print":
                            send(conn, "!re", "=board-name=CRS326", "=version=6.42")
                            send(conn, "!done")
                        elif w[0] == "/system/identity/print":
                            send(conn, "!re", "=name=Syn")
                            send(conn, "!done")
                        else:
                            send(conn, "!re", f"=name={long_name}", "=type=ether", "=running=true")
                            send(conn, "!done")
                except (OSError, EOFError):
                    pass
        threading.Thread(target=serve, daemon=True).start()
        return srv.getsockname()[1]

    def fetch(self, port: int, password: str = "syn") -> dict[str, Any]:
        return ros.RouterOsClient(ros.RouterOsConfig()).fetch_snapshot(host="127.0.0.1", port=port, mode="api", https=False, password=password)

    def test_reads(self) -> None:
        for old in (False, True):
            snap = self.fetch(self.router(old))
            self.assertEqual((snap["identity"], snap["board"], snap["upCount"], len(snap["ports"][0]["name"])), ("Syn", "CRS326", 1, 200), old)

    def test_refusals(self) -> None:
        self.refused("vndErrLogin", self.fetch, self.router(), "wrong")
        self.refused("vndErrLogin", self.fetch, self.router(old=True), "wrong")
        self.assertIn("too many sessions", str(self.refused("errDeviceSaid", self.fetch, self.router(fatal=True))))
        with socket.create_server(("127.0.0.1", 0)) as s:
            port = s.getsockname()[1]
        self.refused("v60WrFailed", self.fetch, port)

    def test_the_length_of_a_word(self) -> None:
        for n in (5, 200, 20000, 0x200000 + 5):
            a, b = socket.socketpair()
            with a, b:
                hdr = ros._encode_word("x" * n)[:-n]
                threading.Thread(target=lambda: [a.sendall(hdr[i:i + 1]) for i in range(len(hdr))]).start()
                self.assertEqual(ros._read_len(b), n)


class ArubaSwitchTests(DeviceCase):
    def fetch(self, rec: Recorder) -> dict[str, Any]:
        return aruba.ArubaClient(aruba.ArubaConfig()).fetch_snapshot(host="127.0.0.1", port=rec.port, https=False, password="syn")

    def switch(self, ver: str = "v7") -> Recorder:
        def answer(m: str, p: str, b: Any) -> tuple[int, Any]:
            if not p.startswith(f"/rest/{ver}/"):
                return 404, {}
            what = p[len(f"/rest/{ver}/"):]
            return {"login-sessions": (201, {"cookie": "sessionId=syn"}),
                    "system/status": (200, {"name": "Aruba", "product_model": "2930F", "serial_number": "SYN5", "firmware_version": "16.11",
                                            "base_ethernet_address": {"version": "MAV_EUI_48", "octets": "020000-000050"}}),
                    "ports": (200, {"port_element": [{"id": "1", "name": "", "is_port_enabled": True, "is_port_up": True, "config_mode": "PCM_AUTO"},
                                                     {"id": "2", "is_port_enabled": True, "is_port_up": False}]}),
                    "ports/1/poe/stats": (200, {"port_id": "1", "actual_power_in_watts": 7})}.get(what, (404, {}))
        return self.device(answer)

    def test_reads(self) -> None:
        for ver in ("v7", "v3"):
            rec = self.switch(ver)
            snap = self.fetch(rec)
            self.assertEqual((snap["mac"], snap["upCount"], [p["poeWatts"] for p in snap["ports"]]), (MAC + "50", 1, [7, None]), ver)
            self.assertEqual(rec.calls[-1][:2], ("DELETE", f"/rest/{ver}/login-sessions"))
        t = topo({"id": "x", "label": "Aruba AP upstairs", "ips": ["192.0.2.77"]})
        self.assertEqual(aruba.apply_aruba_snapshot(t, snap, NOW, host="192.0.2.50")["matched"], 0)

    def test_one_try_with_a_wrong_password(self) -> None:
        rec = self.device(lambda m, p, b: (401, {}))
        self.refused("vndErrLogin", self.fetch, rec)
        self.assertEqual(len(rec.calls), 1)
        rec, other = self.redirecting()
        self.refused("errRedirected", self.fetch, rec)
        self.assertEqual((len(rec.calls), other.calls), (1, []))


class ArubaCentralTests(DeviceCase):
    def setUp(self) -> None:
        p = mock.patch.object(central, "validate_central_url", lambda u: u)
        p.start()
        self.addCleanup(p.stop)
        self.good, self.refresh, self.n = "access-0", "refresh-0", 0

    def cloud(self, aps: int = 3, status: int = 200) -> Recorder:
        def answer(m: str, p: str, b: Any) -> tuple[int, Any]:
            path, _, qs = p.partition("?")
            q = dict(x.split("=", 1) for x in qs.split("&") if "=" in x)
            if path == "/oauth2/token":
                if q.get("refresh_token") != self.refresh:
                    return 400, {"error": "invalid_grant", "error_description": "Invalid refresh_token"}
                self.n += 1
                self.good, self.refresh = f"access-{self.n}", f"refresh-{self.n}"
                return 200, {"access_token": self.good, "refresh_token": self.refresh, "expires_in": 7200}
            if rec.calls[-1][3].get("Authorization") != f"Bearer {self.good}":
                return 401, {"error": "invalid_token"}
            if status != 200:
                return status, {"description": "Synthetic trouble"}
            lim, off = int(q.get("limit", 100)), int(q.get("offset", 0))
            rows = [{"name": f"AP {i}", "macaddr": f"0200000001{i % 256:02x}", "serial": f"S{i}", "status": "Up",
                     **({"client_count": 5} if q.get("calculate_client_count") == "true" else {})} for i in range(aps)]
            return 200, {"aps": rows[off:off + min(lim, 1000)], "count": len(rows[off:off + min(lim, 1000)])}
        rec = self.device(answer)
        return rec

    def client(self, rec: Recorder, **kw: str) -> central.ArubaCentralClient:
        cfg = {"access_token": "access-0", "client_id": "id", "client_secret": "syn-secret", "refresh_token": "refresh-0", **kw}
        return central.ArubaCentralClient(central.ArubaCentralConfig(enabled=True, base_url=rec.url, **cfg))

    def test_the_new_refresh_token_is_kept(self) -> None:
        rec = self.cloud()
        c, saved = self.client(rec), []
        c.save_tokens = lambda old, access, new: saved.append((old, access, new))
        for i in range(1, 4):  # each access token ends after two hours
            self.good = "ended"
            self.assertEqual(c.fetch_snapshot()["apCount"], 3)
            self.assertEqual(saved[-1], ("refresh-0", f"access-{i}", f"refresh-{i}"))
        self.assertNotIn("syn-secret", json.dumps(c.fetch_snapshot()))

    def test_all_access_points_and_their_clients(self) -> None:
        snap = self.client(self.cloud(aps=1203)).fetch_snapshot()
        self.assertEqual((snap["apCount"], len({a["serial"] for a in snap["aps"]}), snap["aps"][0]["clientCount"]), (1203, 1203, 5))

    def test_refusals(self) -> None:
        rec = self.cloud(status=500)
        self.refused("errServiceAnswer", self.client(rec).fetch_snapshot)
        self.assertEqual((self.n, len(rec.calls)), (0, 1))  # no new token for a fault that is not about the token
        self.good = "ended"
        self.refused("acErrToken", self.client(self.cloud(), refresh_token="").fetch_snapshot)
        self.refused("acErrToken", self.client(self.cloud(), refresh_token="used").fetch_snapshot)
        rec, other = self.redirecting()
        self.refused("errRedirected", self.client(rec).fetch_snapshot)
        self.assertEqual(other.calls, [])


class NebulaTests(DeviceCase):
    DEVS = [{"devId": "gw1", "name": "GW", "mac": MAC + "40", "sn": "N1", "model": "USG FLEX 100", "type": "GW"},
            {"devId": "sw1", "name": "SW", "mac": MAC + "44", "sn": "N2", "model": "XGS1930-28HP", "type": "SW"},
            {"devId": "ap1", "name": "AP", "mac": MAC + "46", "sn": "N3", "model": "NWA210AX", "type": "AP"}]

    def cloud(self, devices: Any = None, states: Any = None, status: int = 200, lldp: Any = None) -> Recorder:
        def answer(m: str, p: str, b: Any) -> tuple[int, Any]:
            p = p.partition("?")[0]
            if p == "/organizations/org/sites":
                return 200, [{"siteId": "s1", "name": "Home"}]
            if p == "/organizations/org/sites/devices":
                return status, [{"siteId": "s1", "devices": devices if devices is not None else self.DEVS}]
            if p == "/s1/online-status":
                return (200, states) if states is not None else (500, {})
            if p == "/s1/sw/sw1/lldp-neighbor" and lldp:
                return 200, lldp
            return 404, {}
        return self.device(answer)

    def fetch(self, rec: Recorder) -> dict[str, Any]:
        return nebula.NebulaClient(nebula.NebulaConfig(enabled=True, api_key="syn-key", org_id="org", base_url=rec.url)).fetch_snapshot()

    def test_no_devices_because_of_a_fault(self) -> None:
        self.refused("errServiceAnswer", self.fetch, self.cloud(status=500))
        self.refused("nebErrKey", self.fetch, self.device(lambda m, p, b: (401, {})))
        rec, other = self.redirecting()
        self.refused("errRedirected", self.fetch, rec)
        self.assertEqual(other.calls, [])

    def test_an_unknown_state_changes_nothing(self) -> None:
        snap = self.fetch(self.cloud())
        t = topo({"id": "sw", "macs": [MAC + "44"], "online": True}, {"id": "ap", "macs": [MAC + "46"], "online": False})
        nebula.apply_nebula_snapshot(t, snap, NOW)
        self.assertEqual([n["online"] for n in t["nodes"]], [True, False])
        self.assertNotIn("debug", json.dumps(snap).lower())
        snap = self.fetch(self.cloud(states=[{"devId": "sw1", "currentStatus": "OFFLINE"}, {"devId": "ap1", "currentStatus": "ONLINE"}]))
        nebula.apply_nebula_snapshot(t, snap, NOW)
        self.assertEqual([n["online"] for n in t["nodes"]], [False, True])

    def test_devices_with_close_addresses_keep_their_own(self) -> None:
        devs = [{"devId": "new", "name": "New", "mac": MAC + "45", "model": "NWA210AX", "type": "AP"}, *self.DEVS[1:]]
        t = topo({"id": "sw", "macs": [MAC + "44"]}, {"id": "ap", "macs": [MAC + "46"]})
        nebula.apply_nebula_snapshot(t, self.fetch(self.cloud(devs)), NOW)
        self.assertEqual([n["nebula"]["devId"] for n in t["nodes"]], ["sw1", "ap1"])

    def test_links_the_switch_reports(self) -> None:
        lldp = [{"lldpRemLocalPortNum": 1, "lldpRemPortId": "P2", "lldpRemPortDesc": "", "lldpRemSysName": "GW", "lldpRemChassisId": MAC + "40", "lldpRemChassisIdSubtype": 4},
                {"lldpRemLocalPortNum": 7, "lldpRemPortId": MAC + "46", "lldpRemPortDesc": "eth0", "lldpRemSysName": "AP", "lldpRemChassisId": MAC + "46", "lldpRemChassisIdSubtype": 4}]
        t = topo()
        res = nebula.apply_nebula_snapshot(t, self.fetch(self.cloud(lldp=lldp)), NOW, import_unmatched=True)
        by = {n["nebula"]["devId"]: n["id"] for n in t["nodes"]}
        got = {(x["from"], x["to"]): (x["confirmed"], x.get("srcPort"), x.get("dstPort")) for x in t["links"]}
        self.assertEqual(got, {(by["gw1"], by["sw1"]): (True, 2, 1), (by["sw1"], by["ap1"]): (True, 7, None)})
        self.assertEqual(res["topology"]["source"], "api")


class SagemcomTests(DeviceCase):
    VALUES = {"Device/DeviceInfo": {"DeviceInfo": {"ModelName": "F-3896", "SerialNumber": "SYN9", "MACAddress": MAC + "01"}},
              "Device/Docsis/CableModem/Downstreams": [{"ChannelID": 1, "Frequency": 602000000, "PowerLevel": 3.2, "SNR": 40.1}]}

    def setUp(self) -> None:
        sag._METHODS.clear()

    def modem(self, method: str = "sha512", values: Any = None, login_error: str = "", then: int = 200) -> Recorder:
        def answer(m: str, p: str, body: Any) -> tuple[int, Any]:
            import urllib.parse
            rq = json.loads(urllib.parse.unquote(body[4:]))["request"]
            act = rq["actions"][0]
            self.acts.append(act["method"])
            ok = {"description": "XMO_REQUEST_NO_ERR"}
            if act["method"] == "logIn":
                want = sag._compute_auth_key(sag._compute_ha1("admin", "syn", "", method), rq["id"], rq["cnonce"], method)
                if login_error or rq["auth-key"] != want:
                    return 200, {"reply": {"error": {"description": "XMO_REQUEST_ACTION_ERR"}, "actions": [{"error": {"description": login_error or "XMO_AUTHENTICATION_ERR"}}]}}
                return 200, {"reply": {"error": ok, "actions": [{"error": {"description": "XMO_NO_ERR"}, "callbacks": [{"parameters": {"id": 77, "nonce": "55"}}]}]}}
            if act["method"] == "logOut":
                return 200, {"reply": {"error": ok, "actions": [{}]}}
            val = (self.VALUES if values is None else values).get(act["xpath"])
            return then, {"reply": {"error": ok, "actions": [{"callbacks": [{"parameters": {"value": val}}]} if val is not None else {"error": {"description": "XMO_UNKNOWN_PATH_ERR"}}]}}
        self.acts: list[str] = []
        return self.device(answer)

    def fetch(self, rec: Recorder, password: str = "syn") -> dict[str, Any]:
        return sag.SagemcomClient(sag.SagemcomConfig(host="127.0.0.1", port=rec.port, password=password)).fetch_snapshot()

    def test_reads_and_signs_out(self) -> None:
        rec = self.modem("md5")
        snap = self.fetch(rec)
        self.assertEqual((snap["model"], snap["dsCount"], snap["encryption"], self.acts[-1]), ("F-3896", 1, "md5", "logOut"))
        self.assertEqual(self.acts.count("logIn"), 2)
        self.fetch(rec)
        self.assertEqual(self.acts.count("logIn"), 3)  # now it knows which hash this modem takes

    def test_refusals(self) -> None:
        self.refused("vndErrLogin", self.fetch, self.modem(), "wrong")
        self.refused("sagErrRetry", self.fetch, self.modem(login_error="XMO_LOGIN_RETRY_ERR"))
        self.assertIn("XMO_MAX_SESSION_COUNT_ERR", str(self.refused("errDeviceSaid", self.fetch, self.modem(login_error="XMO_MAX_SESSION_COUNT_ERR"))))
        self.assertEqual(self.acts, ["logIn"])
        self.refused("errServiceAnswer", self.fetch, self.modem(then=500))
        self.refused("errNotThisService", self.fetch, self.modem(values={}))

    def test_dsl_and_fibre_values(self) -> None:
        snap = self.fetch(self.modem(values={"Device/DeviceInfo": self.VALUES["Device/DeviceInfo"], "Device/DSL/Lines": [{"DownstreamNoiseMargin": 65, "UpstreamNoiseMargin": 120, "DownstreamAttenuation": 250}],
                                             "Device/Optical/Interfaces": [{"OpticalSignalLevel": -18500, "TransmitOpticalLevel": 2300}]}))
        self.assertEqual((snap["dsl"]["downSnrDb"], snap["dsl"]["upSnrDb"], snap["dsl"]["downAttenDb"]), (6.5, 12.0, 25.0))
        self.assertEqual((snap["optical"]["rxDbm"], snap["optical"]["txDbm"]), (-18.5, 2.3))

    def test_the_right_modem(self) -> None:
        snap = {"model": "F-3896", "mac": "", "host": "192.0.2.1"}
        t = topo({"id": "lte", "label": "LTE backup", "category": "modem"}, {"id": "cable", "label": "Sagemcom", "category": "router"})
        self.assertEqual(sag.apply_sagemcom_snapshot(t, snap, NOW, host="192.0.2.1")["modemNodeId"], "cable")
        t = topo({"id": "a", "category": "modem"}, {"id": "b", "category": "modem"})
        self.assertEqual(sag.apply_sagemcom_snapshot(t, snap, NOW, host="192.0.2.1")["matched"], 0)


class SnmpTests(DeviceCase):
    """A made-up SNMP agent on UDP."""

    def agent(self, mib: dict[str, Any], community: str = "syn", late: bool = False) -> int:
        srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        srv.bind(("127.0.0.1", 0))
        self.addCleanup(srv.close)
        key = lambda o: tuple(int(x) for x in o.split("."))
        order = sorted(mib, key=key)
        E = snmp

        def tlv(tag: int, body: bytes) -> bytes:
            n = len(body)
            return bytes([tag]) + (bytes([n]) if n < 128 else bytes([0x82, n >> 8, n & 255])) + body

        def integer(v: int) -> bytes:
            return tlv(2, v.to_bytes(max(1, (v.bit_length() + 8) // 8), "big", signed=True))

        def value(v: Any) -> bytes:
            return tlv(5, b"") if v is None else integer(v) if isinstance(v, int) else tlv(4, v.encode())

        def oid(o: str) -> bytes:
            p = [int(x) for x in o.split(".")]
            out = [p[0] * 40 + p[1]]
            for x in p[2:]:
                part = [x & 127]
                while x > 127:
                    x >>= 7
                    part.insert(0, (x & 127) | 128)
                out += part
            return tlv(6, bytes(out))

        def serve() -> None:
            while True:
                try:
                    data, peer = srv.recvfrom(65535)
                except OSError:
                    return
                _, body, _ = E._decode_tlv(data, 0)
                _, ver, p = E._decode_tlv(body, 0)
                _, comm, p = E._decode_tlv(body, p)
                tag, pdu, _ = E._decode_tlv(body, p)
                if comm.decode() != community:
                    continue
                _, rid, p = E._decode_tlv(pdu, 0)
                _, f2, p = E._decode_tlv(pdu, p)
                _, f3, p = E._decode_tlv(pdu, p)
                _, vbs, _ = E._decode_tlv(pdu, p)
                asked, p = [], 0
                while p < len(vbs):
                    _, vb, p = E._decode_tlv(vbs, p)
                    asked.append(E._decode_oid(E._decode_tlv(vb, 0)[1]))
                v1, err, idx, out = ver == b"\x00", 0, 0, []
                for i, o in enumerate(asked, 1):
                    if tag == 0xA0:
                        rows = [(o, mib.get(o))]
                    else:
                        nxt = [x for x in order if key(x) > key(o)]
                        rows = [(x, mib[x]) for x in nxt[:int.from_bytes(f3, "big") if tag == 0xA5 else 1]] or [(o, None)]
                    for name, val in rows:
                        if val is None and v1 and not err:
                            err, idx = 2, i
                        out.append(tlv(0x30, oid(name) + (value(val) if val is not None or v1 else tlv(0x80 if tag == 0xA0 else 0x82, b""))))
                if v1 and err:
                    out = [tlv(0x30, oid(o) + value(None)) for o in asked]

                def reply(request_id: bytes, rows: list[bytes]) -> bytes:
                    return tlv(0x30, tlv(2, ver) + tlv(4, comm) + tlv(0xA2, tlv(2, request_id) + integer(err) + integer(idx) + tlv(0x30, b"".join(rows))))
                if late:  # the answer to an earlier question arrives first
                    srv.sendto(reply(b"\x07", [tlv(0x30, oid(asked[0]) + value("late"))]), peer)
                srv.sendto(reply(rid, out), peer)
        threading.Thread(target=serve, daemon=True).start()
        return srv.getsockname()[1]

    MIB = {"1.3.6.1.2.1.1.1.0": "Synthetic switch", "1.3.6.1.2.1.1.5.0": "syn", "1.3.6.1.2.1.2.1.0": 100,
           **{f"1.3.6.1.2.1.2.2.1.8.{i}": 1 for i in range(1, 101)}}

    def test_an_old_device_that_lacks_one_value(self) -> None:
        port = self.agent(self.MIB)  # no uptime: SNMPv1 then refuses the whole question
        for ver in ("v1", "v2c"):
            snap = snmp.poll_device_snmp("127.0.0.1", community="syn", version=ver, port=port)
            self.assertEqual((snap["sysName"], snap["sysDescr"], snap["ifUp"], snap["ifTotal"]), ("syn", "Synthetic switch", 100, 100), ver)

    def test_late_answers_are_skipped(self) -> None:
        port = self.agent(self.MIB, late=True)
        self.assertEqual(snmp.snmp_get("127.0.0.1", ["1.3.6.1.2.1.1.5.0"], community="syn", port=port), {"1.3.6.1.2.1.1.5.0": "syn"})
        self.assertEqual(len(snmp.snmp_walk("127.0.0.1", "1.3.6.1.2.1.2.2.1.8", community="syn", port=port, max_rows=5)), 5)

    def test_the_wrong_community(self) -> None:
        port = self.agent(self.MIB)
        self.refused("snmpErrNoAnswer", snmp.poll_device_snmp, "127.0.0.1", community="public", port=port, timeout=0.5)


if __name__ == "__main__":
    unittest.main()
