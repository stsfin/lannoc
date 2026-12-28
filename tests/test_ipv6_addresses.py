"""IPv6 addresses in address fields, URLs and on the map (made-up devices, and a web server on ::1)."""
import http.server
import re
import socket
import subprocess
import threading
import unittest
from unittest import mock

import _paths  # noqa: F401
import aruba_client
import dirigera_client
import fiber_ont_client
import ha_client
import homey_client
import hue_client
import ilo_client
import routeros_client
import sagemcom_client
import swos_client
import z9_dhcp_dns_check
import z9_diagnostics
import z9_docker_actions
import z9_ping_matrix
import z9_proxmox
from z9_client_sync import find_node, now_at
from z9_common import KeyedError, build_base_url, first_node_ip, validate_ip, has_address, http_get_text, ipv6_literal, put_address, split_host_port, url_host
from z9_containers import build_port_map
from z9_hub_map import add_hub

CHECKS = {
    "aruba": aruba_client.validate_aruba_host, "dirigera": dirigera_client.validate_dirigera_host, "fiber": fiber_ont_client.validate_fiber_host,
    "ha": ha_client.validate_ha_host, "homey": homey_client.validate_homey_host, "hue": hue_client.validate_hue_host,
    "ilo": ilo_client.validate_ilo_host, "routeros": routeros_client.validate_ros_host, "sagemcom": sagemcom_client.validate_sagemcom_host,
    "swos": swos_client.validate_swos_host,
}


class HelperTests(unittest.TestCase):
    def test_literal_and_url(self):
        for typed in ("2001:DB8:0::1", "[2001:db8::1]", " 2001:db8::1 "):
            self.assertEqual((ipv6_literal(typed), url_host(typed)), ("2001:db8::1", "[2001:db8::1]"))
        for other in ("192.0.2.1", "nas.example", "nas.example:80", "", None, "fe80::1%eth0", "[nas]"):
            self.assertEqual(ipv6_literal(other), "")
        self.assertEqual((url_host("192.0.2.1"), url_host("nas.example")), ("192.0.2.1", "nas.example"))

    def test_split(self):
        for typed, want in {"nas": ("nas", 443), "nas:8443": ("nas", 8443), "192.0.2.1:22": ("192.0.2.1", 22), "2001:db8::1": ("2001:db8::1", 443),
                            "2001:db8::443": ("2001:db8::443", 443), "[2001:db8::1]": ("2001:db8::1", 443), "[2001:db8::1]:8443": ("2001:db8::1", 8443)}.items():
            self.assertEqual(split_host_port(typed, 443), want, typed)

    def test_base_url(self):
        self.assertEqual(build_base_url("2001:db8::1", "https"), ("https://[2001:db8::1]", "2001:db8::1"))
        self.assertEqual(build_base_url("http://[2001:db8::1]:81/", "https"), ("http://[2001:db8::1]:81", "2001:db8::1"))
        self.assertEqual(build_base_url("nas:81", "https"), ("https://nas:81", "nas"))


class FieldTests(unittest.TestCase):
    def test_every_client_takes_an_ipv6_address(self):
        for name, check in CHECKS.items():
            with self.subTest(name):
                self.assertEqual([check("2001:db8::1"), check("[2001:DB8::1]"), check("192.0.2.1"), check("hub.example")],
                                 ["2001:db8::1", "2001:db8::1", "192.0.2.1", "hub.example"])

    def test_proxmox_url(self):
        with mock.patch("urllib.request.Request", side_effect=RuntimeError("stop")) as req, self.assertRaises(RuntimeError):
            z9_proxmox.fetch_proxmox_resources("2001:db8::1", "id", "secret")
        self.assertEqual(req.call_args[0][0], "https://[2001:db8::1]:8006/api2/json/cluster/resources")

    def test_saving_proxmox(self):
        for typed, want in {"2001:db8::1": ("2001:db8::1", 8006), "https://[2001:db8::1]:8007/#v1": ("2001:db8::1", 8007), "pve:8007": ("pve", 8007)}.items():
            saved = {}
            z9_proxmox.save_proxmox_config(saved, {"host": typed, "tokenId": "root@pam!syn", "tokenSecret": "synthetic"})
            self.assertEqual((saved["proxmox"]["host"], saved["proxmox"]["port"]), want)

    def test_docker_host(self):
        for typed, want in {"2001:db8::1": ("2001:db8::1", 2375), "[2001:db8::1]:2376": ("2001:db8::1", 2376), "tcp://nas:2376": ("nas", 2376)}.items():
            with mock.patch("http.client.HTTPConnection", side_effect=RuntimeError("stop")) as conn, self.assertRaises(RuntimeError):
                z9_docker_actions.run_docker_quick_action("web", "restart", host=typed)
            self.assertEqual(conn.call_args[0], want)

    def test_containers_on_one_host(self):
        rows = [{"host": h, "name": n, "ports": ["80->80/tcp"]} for h, n in (("[2001:db8::1]:2375", "a"), ("2001:db8::1", "b"))]
        self.assertEqual(len(build_port_map(rows)), 1)

    def test_a_web_page_over_ipv6(self):
        class Server(http.server.HTTPServer):
            address_family = socket.AF_INET6

        class Page(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(self.headers["Host"].encode())

            def log_message(self, *_a):
                pass
        try:
            srv = Server(("::1", 0), Page)
        except OSError:
            self.skipTest("this computer has no IPv6")
        self.addCleanup(srv.server_close)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        port = srv.server_address[1]
        self.assertEqual(http_get_text(f"http://{url_host('::1')}:{port}/"), f"[::1]:{port}")


    def test_no_address_goes_into_a_url_without_brackets(self):
        fine = {"host", "host_hdr", "host.lower()", "target_host", "row['host']"}  # a Host header has its brackets, and a cloud service has a name
        left = []
        for f in [_paths.ROOT / "serve_map.py", *(_paths.ROOT / "modules").rglob("*.py")]:
            if "agent" in f.name or f.name == "z9_config_schedules.py":
                continue  # separate programs, and a text that is only compared
            for no, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                for part in re.findall(r"://\{([^{}]+)\}", line):
                    known = part in fine and f.name in ("z9_android_companion.py", "serve_map.py", "z9_rmm_enroll_routes.py", "z9_report_mail_routes.py",
                                                        "z9_sso.py", "z9_gdrive_backup.py", "z9_network_devices.py", "nokia_client.py", "router_fw_client.py", "z9_cloud_accounts.py")
                    if re.search(r"\b(\w*host\w*|\w*ip|target)\b", part) and "url_host" not in part and "headers.get" not in part and not known:
                        left.append(f"{f.name}:{no} {part}")
        self.assertEqual(left, [])


class CheckTests(unittest.TestCase):
    """The checks of the device panel."""

    def test_what_counts_as_an_answer_to_a_ping(self):
        said = {"\nReply from 2001:db8::1: time<1ms \n": 1.0, "\nVastaus isännältä 2001:db8::1: aika=12 ms\n": 12.0,
                "\nReply from 2001:db8::1: Destination host unreachable.\n Packets: Sent = 1, Received = 1, Lost = 0\n": None}
        for text, want in said.items():
            done = subprocess.CompletedProcess([], 0, text, "")
            with mock.patch.object(z9_ping_matrix.os, "name", "nt"), mock.patch.object(z9_ping_matrix.subprocess, "run", return_value=done):
                self.assertEqual(z9_ping_matrix.icmp_ms("2001:db8::1"), want, text)
            with mock.patch.object(z9_diagnostics.sys, "platform", "win32"), mock.patch.object(z9_diagnostics.subprocess, "run", return_value=done):
                self.assertEqual(z9_diagnostics.run_ping_burst("2001:DB8:0::1", count=1)["received"], int(want is not None), text)

    def test_ports_over_ipv6(self):
        with mock.patch.object(z9_diagnostics.socket, "create_connection") as conn:
            got = z9_diagnostics.run_diagnostics("[2001:db8::1]", "ports")
        self.assertEqual((got["ip"], got["openPorts"]), ("2001:db8::1", sorted(z9_diagnostics.DIAG_PORTS)))
        self.assertEqual({c.args[0][0] for c in conn.call_args_list}, {"2001:db8::1"})

    def test_validate(self):
        self.assertEqual([validate_ip("192.0.2.1"), validate_ip("2001:DB8::1")], ["192.0.2.1", "2001:db8::1"])
        for bad in ("nas", "-c", "192.0.2.1; id", "2001:db8::1%eth0", None, ""):
            self.assertRaises(KeyedError, validate_ip, bad)

    def test_a_device_with_only_ipv6_is_asked_there(self):
        self.assertEqual(first_node_ip({"ipv6": ["2001:DB8::1"], "ipv6Found": ["2001:db8::2"]}), "2001:db8::1")
        self.assertEqual(first_node_ip({"ips": ["192.0.2.1"], "ipv6": ["2001:db8::1"]}), "192.0.2.1")
        self.assertEqual(first_node_ip({"ipv6": "nonsense"}), "")

    def test_dns_check(self):
        node = {"id": "a", "label": "Syn", "ips": [], "ipv6": ["2001:db8::1"]}
        both = [(0, 0, 0, "", ("192.0.2.9", 0)), (0, 0, 0, "", ("2001:db8::1", 0, 0, 0))]
        with mock.patch("socket.gethostbyaddr", return_value=("syn.example", [], [])), mock.patch("socket.getaddrinfo", return_value=both):
            row = z9_dhcp_dns_check.analyze_dhcp_and_dns({"nodes": [node]})["dnsRows"][0]
        self.assertEqual((row["ip"], row["forwardIp"], row["mismatch"]), ("2001:db8::1", "2001:db8::1", False))


class MapTests(unittest.TestCase):
    def test_found_by_any_spelling(self):
        node = {"id": "a", "ips": ["192.0.2.1"], "ipv6": ["2001:DB8:0::1"], "ipv6Found": ["2001:db8::2"]}
        self.assertTrue(all(has_address(node, a) for a in ("192.0.2.1", "2001:db8::1", "2001:db8::2")))
        self.assertFalse(has_address(node, "2001:db8::3") or has_address(node, "") or has_address(None, "2001:db8::1"))
        self.assertIs(find_node([{"id": "b"}, node], "aruba", host="2001:db8::1"), node)

    def test_an_ipv6_address_goes_to_its_own_field(self):
        node = {"id": "a", "ips": ["192.0.2.1"], "aruba": {"host": "192.0.2.1"}}
        now_at(node, "aruba", "2001:db8::1")
        self.assertEqual((node["ips"], node["ipv6"]), ([], ["2001:db8::1"]))
        node["aruba"]["host"] = "2001:db8::1"
        now_at(node, "aruba", "192.0.2.9")
        self.assertEqual((node["ips"], node["ipv6"]), (["192.0.2.9"], []))
        put_address(node, "192.0.2.9")
        self.assertEqual(node["ips"], ["192.0.2.9"])

    def test_a_new_hub(self):
        hub = add_hub({"nodes": []}, "hub", "Syn-Hub", "Syn", "2001:db8::1", "now")
        self.assertEqual((hub["ips"], hub["ipv6"]), ([], ["2001:db8::1"]))


if __name__ == "__main__":
    unittest.main()
