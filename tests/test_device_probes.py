"""The probes behind the tools of one device: ping, speed, service checks, load of Windows, UPS and the SSH helper. Everything they
ask is made up: servers on 127.0.0.1, or output as the programs write it."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import os
import socket
import subprocess
import threading
import unittest
from unittest import mock

from http_recorder import Recorder
from live_server import LiveServerCase

import z9_diagnostics as diag
import z9_lldp as lldp
import z9_metrics_probes as metrics
import z9_docker as docker
import z9_node_exporter as node_exporter
import z9_truenas_apps as truenas_apps
import z9_windows_metrics as windows_metrics
import z9_services as services
import z9_ups as ups
import ssh_password as sshpw
from z9_common import KeyedError


class TcpServer:
    """A server on 127.0.0.1 that answers every line, or every byte with by_byte=True, with what answer(text) gives."""

    def __init__(self, answer, by_byte: bool = False) -> None:
        self.asked: list = []
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]

        def serve() -> None:
            while True:
                try:
                    conn, _ = self.sock.accept()
                except OSError:
                    return
                with conn:
                    try:
                        self._talk(conn, answer, by_byte)
                    except OSError:  # the other end hung up
                        pass
        threading.Thread(target=serve, daemon=True).start()

    def _talk(self, conn, answer, by_byte: bool) -> None:
        buf = b""
        while chunk := conn.recv(1 if by_byte else 1024):
            buf += chunk
            if by_byte or buf.endswith(b"\n") or buf.startswith(b"\x00"):
                self.asked.append(buf)
                conn.sendall(answer(buf))
                buf = b""

    def close(self) -> None:
        self.sock.close()


class ProbeCase(unittest.TestCase):
    def tcp(self, *a, **k) -> TcpServer:
        srv = TcpServer(*a, **k)
        self.addCleanup(srv.close)
        return srv

    def web(self, *a, **k) -> Recorder:
        rec = Recorder(*a, **k)
        self.addCleanup(rec.close)
        return rec

    def key_of(self, fn, *a, **k) -> tuple[str, dict]:
        with self.assertRaises(KeyedError) as got:
            fn(*a, **k)
        return got.exception.key, got.exception.params


class PingTests(ProbeCase):
    def ping(self, platform: str, out: str) -> tuple[dict, list[str]]:
        with mock.patch.object(diag.sys, "platform", platform), \
                mock.patch.object(diag.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, out, "")) as run:
            res = diag.run_ping_burst("192.0.2.1", count=3)
            return res, next(c.args[0] for c in run.call_args_list if "192.0.2.1" in c.args[0])  # not the ping of another test's thread

    def test_windows_in_any_language(self) -> None:
        for line in ("Reply from 192.0.2.1: bytes=32 time=12ms TTL=64", "Vastaus 192.0.2.1: tavut=32 aika=12ms TTL=64",
                     "Antwort von 192.0.2.1: Bytes=32 Zeit=12ms TTL=64", "R\ufffdponse de 192.0.2.1\u00a0: octets=32 temps=12 ms TTL=64"):
            res, cmd = self.ping("win32", f"{line}\n{line.replace('=12', '<1')}\nRequest timed out.\n")
            self.assertEqual((res["rtts"], res["received"], res["lossPct"]), ([12.0, 1.0], 2, 33.3), line)
        self.assertEqual(cmd, ["ping", "-n", "3", "-w", "1000", "192.0.2.1"])

    def test_linux(self) -> None:
        res, cmd = self.ping("linux", "64 bytes from 192.0.2.1: icmp_seq=1 ttl=64 time=0.51 ms\n64 bytes from 192.0.2.1: icmp_seq=2 ttl=64 time=1.51 ms\n")
        self.assertEqual((res["avgMs"], res["jitterMs"], res["lossPct"], cmd[1:3]), (1.01, 1.0, 33.3, ["-c", "3"]))

    def test_nobody_there_is_no_answer(self) -> None:
        res, _ = self.ping("win32", "Reply from 192.0.2.9: Destination host unreachable.\n")
        self.assertEqual((res["received"], res["lossPct"], res["avgMs"]), (0, 100.0, None))

    def test_without_the_program(self) -> None:
        with mock.patch.object(diag.subprocess, "run", side_effect=FileNotFoundError("ping")):
            self.assertEqual(self.key_of(diag.run_ping_burst, "192.0.2.1"), ("errNoProgram", {"program": "ping"}))
        self.assertEqual(self.key_of(diag.run_ping_burst, "192.0.2.1; reboot")[0], "hwErrHost")


class SpeedTests(ProbeCase):
    def speed(self, page: str) -> dict:
        web = self.web(lambda m, p, b: (200, page))
        real = diag._http_sample
        with mock.patch.object(diag, "_scan_tcp_port", lambda ip, port, t=0: port if port == 8080 else None), \
                mock.patch.object(diag, "_http_sample", lambda ip, port: real(ip, web.port)):
            return diag.run_diagnostics("127.0.0.1", "speedtest")

    def test_a_big_page_gives_a_speed(self) -> None:
        res = self.speed("x" * 400_000)
        self.assertEqual((res["tool"], res["testedPort"], res["iperf3Open"]), ("http", 8080, False))
        self.assertGreater(res["mbps"], 1)
        self.assertGreaterEqual(res["bytesRead"], 400_000)

    def test_a_small_page_gives_none(self) -> None:
        res = self.speed("hello")
        self.assertEqual((res["mbps"], res["testedPort"], res["bytesRead"], "tool" in res), (None, 8080, 5, False))

    def test_iperf3_comes_first(self) -> None:
        import z9_iperf3 as tools
        with mock.patch.object(diag, "_scan_tcp_port", lambda ip, port, t=0: port), \
                mock.patch.object(tools, "run_iperf3_test", lambda ip, port, secs: {"ok": True, "uploadMbps": 900.0, "downloadMbps": 800.0}):
            res = diag.run_diagnostics("192.0.2.1", "speedtest")
        self.assertEqual((res["tool"], res["uploadMbps"], res["downloadMbps"]), ("iperf3", 900.0, 800.0))


class ServiceTests(ProbeCase):
    def test_a_stopped_service_is_down_and_stays_in_the_list(self) -> None:
        node = {"id": "n", "label": "Box", "online": True, "ips": ["192.0.2.5"], "ports": [], "services": [{"name": "Web UI", "port": 8081, "ok": True}]}
        with mock.patch.object(services, "_probe_single_service", lambda nid, ip, port, name, proto, t, at: (nid, {"name": name, "port": port, "ok": False})):
            first = services.probe_topology_services({"nodes": [node]})
        self.assertEqual((first["down"], [t["port"] for t in first["downTransitions"]], node["services"][0]["name"]), (1, [8081], "Web UI"))

    def test_the_second_address_counts_too(self) -> None:
        node = {"id": "n", "online": True, "ips": ["fe80::1", "192.0.2.5", "192.0.2.6"], "ports": [80]}
        asked = []

        def probe(nid, ip, port, name, proto, t, at):
            asked.append(ip)
            return nid, {"name": name, "port": port, "ok": ip.endswith(".6")}
        with mock.patch.object(services, "_probe_single_service", probe):
            self.assertEqual(services.probe_topology_services({"nodes": [node]})["up"], 1)
        self.assertEqual(asked, ["192.0.2.5", "192.0.2.6"])

    def test_expiry_text(self) -> None:
        self.assertEqual([services.expiry_text("X", d) for d in (3, -2)], ["X expires in 3d", "X expired 2d ago"])


NEW = """windows_cpu_time_total{core="0,0",mode="idle"} %d
windows_cpu_time_total{core="0,0",mode="user"} %d
windows_memory_physical_total_bytes 1.6e+10
windows_memory_available_bytes 4e+09
windows_logical_disk_size_bytes{volume="C:"} 1.073741824e+11
windows_logical_disk_free_bytes{volume="C:"} 2.68435456e+10
windows_logical_disk_size_bytes{volume="D:"} 2.147483648e+11
windows_logical_disk_free_bytes{volume="D:"} 2.147483648e+11
windows_logical_disk_size_bytes{volume="HarddiskVolume1"} 1e+08
"""
OLD = "windows_cs_physical_memory_bytes 8e+09\nwindows_os_physical_memory_free_bytes 6e+09\n"


class WindowsLoadTests(ProbeCase):
    def test_windows_exporter_new_and_old_names(self) -> None:
        web = self.web(lambda m, p, b: (200, NEW % ((100, 20) if len(web.calls) == 1 else (103, 21))))
        with mock.patch.object(windows_metrics.time, "sleep"):
            res = windows_metrics._probe_windows_exporter(web.url)
        self.assertEqual((res["osKind"], res["cpuPct"], res["memPct"], res["diskPct"]), ("windows", 25.0, 75.0, 75.0))
        self.assertEqual([(d["drive"], d["usedPct"]) for d in res["disks"]], [("C:", 75.0), ("D:", 0.0)])
        self.assertEqual(windows_metrics._parse_windows_exporter(OLD), {"memPct": 25.0})

    def test_over_ssh(self) -> None:
        said = {"osKind": "windows", "cpuPct": 7, "memPct": 58.3, "diskPct": 40, "tempC": None, "disks": {"drive": "C:", "usedPct": 40}, "services": []}
        with mock.patch.object(windows_metrics, "run_with_password", return_value="noise\n" + json.dumps(said)) as run:
            res = windows_metrics._probe_windows_exporter("192.0.2.7", 22, user="u", password="p")
        self.assertEqual((res["cpuPct"], res["disks"], "tempC" in res), (7.0, [{"drive": "C:", "usedPct": 40}], False))
        self.assertEqual(run.call_args[0][:4], ("192.0.2.7", 22, "u", "p"))

    def test_the_password_goes_only_to_the_computers_of_settings(self) -> None:
        topo = {"nodes": [{"id": "mine", "ips": ["192.0.2.7"], "online": True}, {"id": "other", "ips": ["192.0.2.8"], "ports": [9182], "online": True}]}
        jobs = {j["nodeId"]: j for j in metrics.plan_metrics_targets(topo, {"windowsHost": "192.0.2.7", "windowsUser": "u", "windowsPass": "syn"})}
        self.assertEqual((jobs["mine"]["windowsPass"], jobs["mine"]["windowsPort"]), ("syn", 22))
        self.assertEqual((jobs["other"]["windowsPass"], jobs["other"]["windowsUser"], jobs["other"]["windowsPort"]), ("", "", 9182))

    def test_a_silent_device_is_named_with_the_reason(self) -> None:
        silent: list = []
        jobs = metrics.plan_metrics_targets({"nodes": [{"id": "a", "label": "Box A", "category": "server", "ips": ["192.0.2.7"], "ports": [9100], "online": True}]}, {})
        with mock.patch.object(node_exporter, "_http_get_text", side_effect=OSError("syn timeout")):
            self.assertEqual(metrics.probe_metrics_targets(jobs, {}, silent), {})
        self.assertEqual((silent[0]["name"], "syn timeout" in silent[0]["error"]), ("Box A", True))
        silent.clear()
        with mock.patch.object(node_exporter, "_http_get_text", return_value="something 1\n"):
            metrics.probe_metrics_targets(jobs, {}, silent)
        self.assertEqual(silent[0]["error_key"], "metricsErrNothing")


class SshPasswordTests(ProbeCase):
    def run_it(self, code: int, out: str = "", err: str = "", tool: bool = False):
        seen = {}

        def run(args, **k):
            seen.update(args=args, env=k["env"], ask=k["env"].get("SSH_ASKPASS"))
            if seen["ask"]:
                with open(seen["ask"], encoding="ascii") as f:
                    seen["script"] = f.read()
            return subprocess.CompletedProcess(args, code, out, err)
        with mock.patch.object(sshpw.shutil, "which", lambda name: name if name == "ssh" or tool else None), mock.patch.object(sshpw.subprocess, "run", run), \
                mock.patch.dict(os.environ):
            os.environ.pop("SSH_ASKPASS", None)
            try:
                return sshpw.run_with_password("192.0.2.7", 2222, "DOM\\user -x", "s3cret %PATH% \"", "hostname", 5), seen
            except KeyedError as exc:
                return (exc.key, exc.params), seen

    def test_the_password_is_only_in_the_environment(self) -> None:
        out, seen = self.run_it(0, "box\n")
        self.assertEqual((out, seen["env"]["Z9_SSH_ANSWER"], seen["args"][-1]), ("box\n", 's3cret %PATH% "', "hostname"))
        self.assertNotIn("s3cret", " ".join(seen["args"]) + seen["script"])
        self.assertFalse(os.path.exists(seen["ask"]))
        self.assertEqual(seen["args"][seen["args"].index("-l") + 1], "DOM\\user-x")
        _, seen = self.run_it(0, tool=True)
        self.assertEqual((seen["args"][:3], seen["env"]["SSHPASS"], seen["ask"]), (["sshpass", "-e", "ssh"], 's3cret %PATH% "', None))

    def test_what_went_wrong(self) -> None:
        self.assertEqual(self.run_it(255, err="u@192.0.2.7: Permission denied (password).")[0][0], "vndErrLogin")
        self.assertEqual(self.run_it(5, tool=True)[0][0], "vndErrLogin")
        key, params = self.run_it(255, err='connect refused s3cret %PATH% "')[0]
        self.assertEqual((key, "s3cret" in params["detail"], "connect refused" in params["detail"]), ("commonWrFailed", False, True))
        self.assertEqual(self.key_of(sshpw.run_with_password, "192.0.2.7", 22, "u", "", "x", 1)[0], "errSetUpFirst")
        with mock.patch.object(sshpw.shutil, "which", return_value=None):
            self.assertEqual(self.key_of(sshpw.run_with_password, "192.0.2.7", 22, "u", "p", "x", 1), ("errNoProgram", {"program": "ssh"}))

    @unittest.skipUnless(os.name == "nt", "the script for Windows")
    def test_the_windows_script_gives_the_password_unchanged(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "ask.cmd")
            with open(path, "wb") as f:
                f.write(sshpw._ASK_CMD.encode("ascii"))
            word = 'p%PATH% "&|<>^!$ä€'
            got = subprocess.run([path, "password:"], env={**os.environ, "Z9_SSH_ANSWER": word}, capture_output=True, timeout=30).stdout
        self.assertEqual(got.decode("utf-8"), word)


class UpsTests(ProbeCase):
    def nut(self, names=("rack", "desk"), values=None) -> TcpServer:
        vals = {"ups.status": "OL CHRG", "battery.charge": "97", "battery.runtime": "1800", "ups.load": "12", "ups.realpower": "88", "ups.model": "Syn 1500"} if values is None else values

        def answer(line: bytes) -> bytes:
            said = line.decode().split()
            if said[:2] == ["LIST", "UPS"]:
                return ("BEGIN LIST UPS\n" + "".join(f'UPS {n} "made up"\n' for n in names) + "END LIST UPS\n").encode()
            if said[:2] == ["LIST", "VAR"]:
                return (f"BEGIN LIST VAR {said[2]}\n" + "".join(f'VAR {said[2]} {k} "{v}"\n' for k, v in vals.items()) + f"END LIST VAR {said[2]}\n").encode()
            return b"OK Goodbye\n"
        return self.tcp(answer)

    def test_nut(self) -> None:
        srv = self.nut()
        res = ups.fetch_nut_ups("127.0.0.1", srv.port, "ups")  # nobody calls theirs so: the first one
        self.assertEqual((res["ups"], res["upsNames"], res["status"], res["chargePct"], res["runtimeSec"], res["realPowerW"], res["model"]),
                         ("rack", ["rack", "desk"], "OL CHRG", 97.0, 1800, 88.0, "Syn 1500"))
        self.assertEqual(ups.fetch_nut_ups("127.0.0.1", srv.port, "desk")["ups"], "desk")
        self.assertEqual(self.key_of(ups.fetch_nut_ups, "127.0.0.1", srv.port, "attic"), ("nutErrName", {"name": "attic", "list": "rack, desk"}))

    def test_nut_that_says_no(self) -> None:
        self.assertEqual(self.key_of(ups.fetch_nut_ups, "127.0.0.1", self.tcp(lambda b: b"ERR ACCESS-DENIED\n").port)[0], "errDeviceSaid")
        self.assertEqual(self.key_of(ups.fetch_nut_ups, "127.0.0.1", self.nut(values={}).port)[0], "metricsErrNothing")
        gone = self.tcp(lambda b: b"")
        gone.close()
        self.assertEqual(self.key_of(ups.fetch_nut_ups, "127.0.0.1", gone.port)[0], "commonWrFailed")
        self.assertEqual(self.key_of(ups.fetch_nut_ups, "a b")[0], "hwErrHost")

    def test_apcupsd(self) -> None:
        rows = [b"MODEL    : Syn-UPS 700\n", b"STATUS   : ONLINE\n", b"BCHARGE  : 100.0 Percent\n", b"TIMELEFT : 42.5 Minutes\n", b"LOADPCT  : 9.0 Percent\n"]
        srv = self.tcp(lambda b: b"".join(len(r).to_bytes(2, "big") + r for r in rows) + b"\0\0")
        res = ups.fetch_apcupsd_nis("127.0.0.1", srv.port)
        self.assertEqual((res["status"], res["chargePct"], res["estMinutes"], res["outputLoadPct"]), ("ONLINE", 100.0, 42.5, 9.0))
        self.assertEqual(srv.asked, [b"\x00\x06status"])

    def test_apc_smart(self) -> None:
        says = {b"Y": b"SM\r\n", b"Q": b"50\r\n", b"\x01": b"Smart-UPS SYN\r\n", b"B": b"27.1\r\n", b"L": b"000.0\r\n", b"O": b"230.0\r\n", b"P": b"023.4\r\n", b"f": b"081.0\r\n", b"j": b"0027:\r\n", b"C": b"031.0\r\n"}
        res = ups.fetch_apc_smart_protocol("127.0.0.1", self.tcp(lambda b: says[b], by_byte=True).port)
        self.assertEqual((res["model"], res["status"], res["chargePct"], res["estMinutes"], res["inputVolt"]), ("Smart-UPS SYN", "OB LB", 81.0, 27.0, 0.0))

    def test_snmp(self) -> None:
        apc = {".318.1.1.1.2.2.3.0": 270000, ".318.1.1.1.2.2.1.0": 88}
        with mock.patch.object(ups.snmp_client, "snmp_get", lambda ip, oids, **k: {q: v for q in oids for o, v in apc.items() if q.endswith(o)}):
            res = ups.fetch_snmp_ups("192.0.2.9")
        self.assertEqual((res["protocol"], res["estMinutes"], res["chargePct"]), ("apc-powernet-snmp", 45.0, 88))
        with mock.patch.object(ups.snmp_client, "snmp_get", side_effect=OSError("syn")):
            self.assertEqual(self.key_of(ups.fetch_snmp_ups, "192.0.2.9"), ("snmpErrNoAnswer", {"host": "192.0.2.9"}))


APP = {"name": "syncloud", "state": "RUNNING", "human_version": "1.2", "active_workloads": {
    "used_ports": [{"container_port": 80, "protocol": "tcp", "host_ports": [{"host_port": 30080, "host_ip": "0.0.0.0"}, {"host_port": 30080, "host_ip": "::"}]}],
    "container_details": [{"id": "abc", "service_name": "web", "image": "syn/web", "state": "running"}]}}


class ContainerTests(ProbeCase):
    NAS = {"truenasHost": "nas.example", "truenasApiKey": "syn"}

    def test_the_truenas_key_never_goes_over_http_on_its_own(self) -> None:
        tried = []

        def refuse(url, *a, **k):
            tried.append(url)
            raise OSError("syn certificate")
        with mock.patch.object(truenas_apps, "_truenas_ws_call", refuse), mock.patch.object(truenas_apps, "_http_get_text", refuse), \
                mock.patch.object(docker, "_fetch_single_docker", return_value=([], "closed")):
            res = docker.fetch_device_containers("192.0.2.5", {"truenasHost": "192.0.2.5", "truenasApiKey": "syn"})
            asked = len(tried)
            none = docker.fetch_device_containers("192.0.2.6", {})
            self.assertFalse(truenas_apps.fetch_truenas_apps("192.0.2.5", "syn")["ok"])
        self.assertTrue(all(u.startswith("https://192.0.2.5") for u in tried), tried)
        self.assertEqual((asked, res["error_key"], "syn certificate" in res["error"], none["error_key"]), (3, "commonWrFailed", True, "dockerErrNone"))

    def test_the_apps_of_a_truenas_that_is_set_up_by_its_name(self) -> None:
        nodes = [{"id": "n1", "label": "TrueNAS", "ips": ["192.0.2.5"]}, {"id": "n2", "label": "Other", "ips": ["192.0.2.6"]}]
        with mock.patch.object(truenas_apps, "_truenas_ws_call", return_value=[APP]) as ws, mock.patch.object(docker, "_fetch_single_docker", return_value=([], "closed")):
            res = docker.fetch_device_containers("192.0.2.5", self.NAS, nodes)
            self.assertEqual([(c["name"], c["stack"], c["ports"], c["urls"]) for c in res["containers"]], [("web", "syncloud", [30080], ["http://nas.example:30080"])])
            self.assertFalse(docker.fetch_device_containers("192.0.2.6", self.NAS, nodes)["ok"], "another device never shows them")
            self.assertFalse(docker.fetch_device_containers("192.0.2.5", {**self.NAS, "truenasEnabled": False}, nodes)["ok"], "the TrueNAS card is off")
            self.assertEqual(ws.call_count, 1)

    def test_a_docker_that_refuses_is_not_an_empty_one(self) -> None:
        for err, key in (("HTTP 403", "commonWrFailed"), ("timed out", "dockerErrNone")):
            with mock.patch.object(docker, "_fetch_single_docker", return_value=([], err)):
                self.assertEqual(docker.fetch_device_containers("192.0.2.5")["error_key"], key)
        with mock.patch.object(docker, "_fetch_single_docker", return_value=([], "HTTP 500")), mock.patch.object(docker, "_is_own_ip", return_value=True), \
                mock.patch.object(docker.socket, "AF_UNIX", 1, create=True), mock.patch.object(docker.os.path, "exists", return_value=True):
            res = docker.fetch_device_containers("192.0.2.5")
        self.assertEqual((res["ok"], res["error_params"]), (False, {"vendor": "Docker (/var/run/docker.sock)", "detail": "HTTP 500"}))
        web = Recorder(lambda *a: (403, {"message": "syn"}))
        self.addCleanup(web.close)
        self.assertEqual(docker._fetch_single_docker(web.url), ([], "HTTP 403"))

    def test_both_views_wait_only_once_for_a_truenas_that_is_off(self) -> None:
        with mock.patch.object(truenas_apps, "_truenas_ws_call", side_effect=TimeoutError("timed out")), mock.patch.object(truenas_apps, "_http_get_text") as rest:
            self.assertEqual(truenas_apps.fetch_truenas_apps("192.0.2.5", "syn")["error"], "timed out")
        rest.assert_not_called()


class NeighbourTests(ProbeCase):
    def test_no_answer_is_not_no_neighbours(self) -> None:
        with mock.patch.object(lldp, "poll_lldp_cdp_neighbors", return_value=[]):
            with mock.patch.object(lldp, "snmp_get", return_value={}):
                self.assertEqual(lldp._neighbours("192.0.2.1", {}), [])
            with mock.patch.object(lldp, "snmp_get", side_effect=OSError("syn")):
                self.assertIsNone(lldp._neighbours("192.0.2.1", {}))


class LockTests(LiveServerCase):
    def test_a_probe_does_not_hold_up_a_save(self) -> None:
        """What waits for devices does so without the lock that scans and saves need, and keeps what was saved meanwhile."""
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [{"id": "a", "label": "A", "category": "switch", "ips": ["192.0.2.1"], "ports": [80, 9100], "online": True}]})

        def rename(*a, **k):
            free = self.sm._scan_lock.acquire(timeout=1)
            self.assertTrue(free, "the lock was held")
            self.sm._scan_lock.release()
            topo = self.sm.load_topology()
            topo["nodes"][0]["label"] = "Renamed"
            self.sm.save_topology(topo)

        def one(nid, ips, port, name, *a):
            rename()
            return nid, {"name": name, "port": port, "ok": True, "certDaysLeft": None}
        with mock.patch.object(services, "_probe_service", one):
            st, res = self.call("POST", "/api/service-check", {})
        node = self.sm.load_topology()["nodes"][0]
        self.assertEqual((st, node["label"], sorted(s["port"] for s in node["services"])), (200, "Renamed", [80, 9100]), res)
        with mock.patch.object(lldp, "_neighbours", lambda host, ask: rename()):
            st, res = self.call("POST", "/api/lldp/discover", {})
        self.assertEqual((st, res["silent"], res["silentCount"], res["polled"]), (200, ["Renamed"], 1, 0))


if __name__ == "__main__":
    unittest.main()
