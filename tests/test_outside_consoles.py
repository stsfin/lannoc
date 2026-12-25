"""Ansible, Syncro/Datto, Google Cloud, Docker/Proxmox actions and Uptime Kuma against made-up services on 127.0.0.1."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import tempfile
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

import business_mode as bm
import gcp_client
import lannoc_ansible
import lannoc_ansible_bridge
import lannoc_status_page
import lannoc_neighbour_links
import lannoc_docker_actions
import lannoc_proxmox
import lannoc_uptime_kuma
import rmm_client
from http_recorder import Recorder
from lannoc_common import KeyedError
from live_server import LiveServerCase


class AnsibleTests(unittest.TestCase):
    def node(self, **ans) -> dict:
        return {"nodes": [{"id": "n", "label": "n", "ips": ["192.0.2.2"], "mac": "02:00:00:00:00:01 / 02:00:00:00:00:02", "ansible": ans}]}

    def test_an_inventory_row_holds_only_what_was_meant(self) -> None:
        ini = lannoc_ansible.build_ansible_ini(self.node(user="ops ansible_connection=local"))
        row = next(x for x in ini.splitlines() if x.startswith("n "))
        self.assertNotIn("ansible_connection", row)
        self.assertIn("lanmap_mac=02:00:00:00:00:01", row)
        self.assertNotIn(" / ", row)
        host = lannoc_ansible.build_ansible_inventory(self.node())["_meta"]["hostvars"]["n"]
        self.assertNotIn("lanmap_online", host, "never scanned: nobody knows")

    def test_a_user_name_is_not_an_option(self) -> None:
        for bad in ("-oProxyCommand=x", "a b", "a;b", "a\nb"):
            with self.assertRaises(KeyedError):
                lannoc_ansible._login_name(bad)
        for good in ("ops", "LAB\\\\ops", "ops@example.test", "svc$", ""):
            self.assertEqual(lannoc_ansible._login_name(good), good)

    def test_a_long_playbook_comes_back_whole(self) -> None:
        with tempfile.TemporaryDirectory() as t:
            text = "# x\n" * 9000
            lannoc_ansible.save_playbook(Path(t), "long.yml", text.replace("\n", "\r\n"))
            got = next(p for p in lannoc_ansible.list_playbooks(Path(t))["playbooks"] if p["name"] == "long.yml")
            self.assertEqual(got["content"], text)
            self.assertEqual([p.name for p in Path(t).rglob("*.tmp")], [])

    def test_two_jobs_at_once_are_two_jobs(self) -> None:
        with mock.patch.object(lannoc_ansible.time, "time", return_value=1000.0):
            self.assertNotEqual(lannoc_ansible._create_job("x", "a", "a")["id"], lannoc_ansible._create_job("x", "b", "b")["id"])


class RmmConsoleTests(unittest.TestCase):
    """_http_json refuses anything but https, so the answers are put in its place."""

    @staticmethod
    def page(url: str) -> int:
        return int(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["page"][0])

    def test_syncro_reads_every_page(self) -> None:
        def answer(url, *a, **kw):
            if "customer_assets" not in url:
                raise RuntimeError("HTTP 403")
            n = self.page(url)
            return {"assets": [{"id": n, "name": f"pc{n}", "rmm_store": [{"online": True}, {"online": False}, {}][n - 1]}],
                    "meta": {"total_pages": 3, "total_entries": 3}}
        with mock.patch.object(rmm_client, "_http_json", side_effect=answer):
            r = rmm_client.fetch_syncro_msp({"syncroMsp": {"url": "syn.example.test", "apiKey": "k"}})
        self.assertEqual((r["ok"], r["total"], r["online"], [d["name"] for d in r["devices"]]), (True, 3, 1, ["pc1", "pc2", "pc3"]))
        self.assertEqual([d["online"] for d in r["devices"]], [True, False, None], "no word about it is not online")
        self.assertIn("403", r["alertsError"], "refused is not the same as no alerts")

    def test_datto_reads_every_page_and_tries_a_new_secret(self) -> None:
        asked = []

        def answer(url, *a, **kw):
            asked.append(url)
            if "/auth/oauth/token" in url:
                return {"access_token": "t", "expires_in": 3600}
            if "alerts" in url:
                return {"alerts": []}
            n = self.page(url)
            return {"devices": [{"id": n, "hostname": f"srv{n}", "online": n == 0}],
                    "pageDetails": {"totalCount": 2, "nextPageUrl": "more" if n == 0 else None}}
        cfg = {"url": "https://syn.example.test", "apiKey": "k", "apiSecret": "one"}
        with mock.patch.object(rmm_client, "_http_json", side_effect=answer):
            r = rmm_client.fetch_datto_rmm({"dattoRmm": cfg})
            self.assertEqual((r["ok"], r["total"], r["online"], len(r["devices"]), r["alertsError"]), (True, 2, 1, 2, ""), r)
            rmm_client.fetch_datto_rmm({"dattoRmm": {**cfg, "apiSecret": "two"}})
        self.assertEqual(sum("oauth/token" in u for u in asked), 2, "the token of the old secret is not used")


class GoogleCloudTests(unittest.TestCase):
    SAVED = {"gcp": {"enabled": True, "projectId": "syn", "authMode": "access_token", "accessToken": "t"}}

    def overview(self, answer, topo=None) -> dict:
        with mock.patch.object(gcp_client, "_http_json", side_effect=answer):
            return gcp_client.fetch_gcp_overview(self.SAVED, topo or {})

    def test_what_is_refused_is_told(self) -> None:
        def none(url, **kw):
            raise RuntimeError("GCP HTTP 403: no permission")
        with self.assertRaisesRegex(RuntimeError, "403"):
            self.overview(none)

        def some(url, **kw):
            return none(url) if "instances" in url else {}
        r = self.overview(some)
        self.assertEqual((r["ok"], [p["what"] for p in r["problems"]]), (True, ["VM"]))

    def test_pages_counts_and_overlaps(self) -> None:
        def answer(url, **kw):
            if "instances" in url:
                more = "pageToken" in url
                return {"items": {"zones/z": {"instances": [{"name": f"vm{more}{i}", "status": "RUNNING", "networkInterfaces": [{"networkIP": f"10.128.{int(more)}.{i + 5}"}]}
                                                            for i in range(30)]}}, **({} if more else {"nextPageToken": "a b"})}
            if "subnetworks" in url:
                return {"items": {"regions/r": {"subnetworks": [{"name": "main", "ipCidrRange": "10.128.0.0/20",
                                                                 "secondaryIpRanges": [{"ipCidrRange": "192.168.60.0/22"}]}]}}}
            return {}
        cloud = {"id": "v", "ips": ["10.128.0.5"]}
        r = self.overview(answer, {"nodes": [cloud]})
        self.assertEqual((r["counts"]["vms"], len(r["vms"]), r["overlaps"]), (60, 40, []), "a cloud machine on the map is no local network")
        r = self.overview(answer, {"nodes": [cloud, {"id": "l", "ips": ["192.168.61.9"]}]})
        self.assertEqual([(o["name"], o["cidr"], o["local"]) for o in r["overlaps"]], [("main", "192.168.60.0/22", "192.168.61.0/24")])

    def test_a_changed_secret_is_tried(self) -> None:
        cfg = {"projectId": "p", "authMode": "oauth", "clientId": "c", "clientSecret": "one", "refreshToken": "r"}
        with mock.patch.object(gcp_client, "_http_json", return_value={"access_token": "t", "expires_in": 3600}) as http:
            gcp_client._get_access_token(cfg)
            gcp_client._get_access_token(cfg)
            self.assertEqual(http.call_count, 1)
            gcp_client._get_access_token({**cfg, "clientSecret": "two"})
            self.assertEqual(http.call_count, 2)


class QuickActionTests(unittest.TestCase):
    def test_docker_address_with_a_port(self) -> None:
        asked = []

        def conn(host, port, timeout):
            asked.append((host, port))
            raise OSError("closed")
        with mock.patch.object(lannoc_docker_actions.http.client, "HTTPConnection", side_effect=conn):
            for host in ("192.0.2.5:2376", "tcp://192.0.2.5:2376", "192.0.2.5"):
                with self.assertRaises(OSError):
                    lannoc_docker_actions.run_docker_quick_action("web", "stop", host=host)
        self.assertEqual(asked, [("192.0.2.5", 2376), ("192.0.2.5", 2376), ("192.0.2.5", 2375)])

    def test_proxmox_connection(self) -> None:
        saved: dict = {}
        save = lannoc_proxmox.save_proxmox_config
        good = {"host": "https://pve.example.test:8007/#v1", "tokenId": "root@pam!z9", "tokenSecret": "s1"}
        self.assertEqual(save(saved, good), {"host": "pve.example.test", "port": 8007, "tokenId": "root@pam!z9", "hasSecret": True, "verifyTls": True})
        save(saved, {**good, "tokenSecret": "", "verifyTls": False})
        self.assertFalse(saved["proxmox"]["verifyTls"])
        self.assertEqual(saved["proxmox"]["tokenSecret"], "s1", "an empty secret keeps the saved one")
        for bad, key in (({"host": "other.example.test"}, "pveErrSecret"), ({"tokenId": "root"}, "pveErrToken"), ({"host": "a b"}, "pveErrHost")):
            with self.assertRaises(KeyedError) as e:
                save(saved, {**good, "tokenSecret": "", **bad})
            self.assertEqual(e.exception.refusal()["error_key"], key)
        self.assertEqual(saved["proxmox"]["host"], "pve.example.test", "a refused change changes nothing")
        save(saved, {"host": ""})
        self.assertNotIn("proxmox", saved)

    def test_proxmox_action_reaches_the_host(self) -> None:
        class Answer:
            status = 200

            def read(self) -> bytes:
                return b'{"data": "UPID:syn"}'

            def __enter__(self):
                return self

            def __exit__(self, *a) -> None:
                pass
        pve = {"proxmox": {"host": "192.0.2.9", "port": 8006, "tokenId": "root@pam!z9", "tokenSecret": "s1"}}
        with mock.patch.object(lannoc_proxmox.urllib.request, "urlopen", return_value=Answer()) as op:
            r = lannoc_proxmox.run_proxmox_quick_action(pve, "pve", "lxc", "101", "reboot")
        req = op.call_args.args[0]
        self.assertEqual((r["ok"], req.full_url, req.get_method()), (True, "https://192.0.2.9:8006/api2/json/nodes/pve/lxc/101/status/reboot", "POST"))
        self.assertIn("root@pam!z9=s1", req.get_header("Authorization"))
        self.assertTrue(op.call_args.kwargs["context"].check_hostname, "the token goes only to a host with a good certificate")
        for node, vmid in (("", "101"), ("pve", ""), ("pve", "../x")):
            with self.assertRaises(KeyedError):
                lannoc_proxmox.run_proxmox_quick_action(pve, node, "lxc", vmid, "reboot")


class LldpAnswerTests(unittest.TestCase):
    def test_asked_and_answered_are_two_numbers(self) -> None:
        topo = {"nodes": [{"id": f"s{i}", "label": f"s{i}", "category": "switch", "ip": f"192.0.2.{i}"} for i in (1, 2)], "links": []}

        def get(host, oids, **kw):
            if host.endswith(".2"):
                raise TimeoutError
            return {}
        with mock.patch.object(lannoc_neighbour_links, "poll_lldp_cdp_neighbors", return_value=[]), mock.patch.object(lannoc_neighbour_links, "snmp_get", side_effect=get):
            r = lannoc_neighbour_links.discover_lldp_cdp_links(topo, {})
        self.assertEqual((r["probedSwitches"], r["answered"]), (2, 1))


class KumaTests(unittest.TestCase):
    def setUp(self) -> None:
        def answer(m, path, b):
            if "heartbeat" in path:
                return 200, {"heartbeatList": {str(i): [{"status": i}] for i in range(4)}, "uptimeList": {"1_24": 0.995}}
            return 200, {"publicGroupList": [{"name": "Web", "monitorList": [{"id": i, "name": f"mon-{i}"} for i in range(4)]}]}
        self.rec = Recorder(answer)
        self.addCleanup(self.rec.close)
        lannoc_uptime_kuma._kuma_last.update(key=None, at=0.0, res={})
        self.saved = {"statusPage": {"kumaEnabled": True, "kumaUrl": self.rec.url.replace("http://", ""), "kumaSlug": "s", "title": "Synthetic <b>status"}}

    def page(self) -> str:
        with tempfile.TemporaryDirectory() as t:
            return lannoc_status_page.build_status_page_html(self.saved, {"nodes": []}, Path(t))

    def test_states(self) -> None:
        mons = lannoc_uptime_kuma.fetch_uptime_kuma(self.saved)["monitors"]
        self.assertEqual([m["state"] for m in mons], ["down", "up", "pending", "maintenance"])

    def test_the_public_page_shows_title_and_monitors(self) -> None:
        page = self.page()
        self.assertIn("Synthetic &lt;b&gt;status", page)
        self.assertIn("mon-3", page)
        self.assertIn("99.5%", page)
        self.assertIn("1 Device(s) Currently Offline", page)
        n = len(self.rec.calls)
        self.page()
        self.assertEqual(len(self.rec.calls), n, "a reload does not ask Kuma again")

    def test_a_silent_kuma_does_not_give_its_address_away(self) -> None:
        self.saved["statusPage"]["kumaUrl"] = "127.0.0.1:1"
        page = self.page()
        self.assertIn("Uptime Kuma", page)
        self.assertNotIn("127.0.0.1", page)


class WhoMayTests(LiveServerCase):
    """The same routes as an administrator, an engineer and a viewer."""

    def setUp(self) -> None:
        self.sm._auth_throttle._state.clear()
        dsn = "sqlite://" + (self.d / f"bm-{time.time_ns()}.db").as_posix()
        with bm.open_db_client(dsn) as db:
            bm.ensure_schema(db)
            for name, group in (("eve", "Network Engineers"), ("ann", "Viewers")):
                db.query(f"INSERT INTO lanmap_users (username, display_name, password_hash, is_active) VALUES ('{name}', '{name}', {bm.sql_lit(bm._hash_password('Synthetic-pass-1'))}, TRUE);")
                uid = db.query(f"SELECT id FROM lanmap_users WHERE username = '{name}';")[0]["id"]
                gid = db.query(f"SELECT id FROM lanmap_security_groups WHERE name = '{group}';")[0]["id"]
                db.query(f"INSERT INTO lanmap_user_groups (user_id, group_id) VALUES ({uid}, {gid});")
        self.sm._update_settings_under_lock(lambda cur: cur.update(
            businessMode={"enabled": True, "dsn": dsn}, ansibleBridge={"provider": "awx", "url": "https://awx.example.test", "token": "bridge-secret"},
            syncroMsp={"url": "https://syn.example.test", "apiKey": "syncro-secret"}, dattoRmm={"url": "", "apiKey": "", "apiSecret": ""},
            proxmox={"host": "192.0.2.9", "port": 8006, "tokenId": "root@pam!z9", "tokenSecret": "pve-secret"},
            statusPage={"kumaEnabled": False, "kumaUrl": "http://kuma.example.test", "kumaSlug": "s", "excludeIds": ["hidden-1"]}))
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: cur.pop("businessMode"))
        self.tok = {n: self.call("POST", "/api/v34/business/login", {"username": n, "password": "Synthetic-pass-1"}, token=False)[1]["token"] for n in ("eve", "ann")}

    def as_(self, user: str, method: str, path: str, body: object = None) -> tuple[int, dict]:
        st, raw, _ = self.raw(method, path, body, token=False, headers={"X-LanMap-Token": self.tok[user]})
        return st, json.loads(raw.decode("utf-8") or "{}")

    def test_playbooks_and_their_output(self) -> None:
        lannoc_ansible.save_playbook(self.d, "syn.yml", "password: hunter2")
        for user, sees in (("eve", True), ("ann", False)):
            st, res = self.as_(user, "GET", "/api/v30/ansible/playbooks")
            self.assertEqual((st, res["canRun"], "hunter2" in json.dumps(res)), (200, sees, sees), user)
            self.assertEqual(self.as_(user, "GET", "/api/v30/ansible/jobs")[0], 200 if sees else 403, user)

    def test_saved_connections_are_shown_without_their_secrets(self) -> None:
        with mock.patch.object(lannoc_ansible_bridge, "fetch_bridge_status", return_value={"ok": True, "configured": True}):
            st, res = self.call("GET", "/api/v30/ansible/bridge")
            self.assertEqual(res["config"], {"provider": "awx", "url": "https://awx.example.test", "projectId": "1", "hasToken": True})
            self.assertNotIn("config", self.as_("eve", "GET", "/api/v30/ansible/bridge")[1])
        st, rmm = self.call("GET", "/api/v30/rmm/config")
        self.assertEqual(rmm["config"]["syncro"], {"url": "https://syn.example.test", "hasKey": True})
        st, pve = self.call("GET", "/api/v37/proxmox/config")
        self.assertEqual(pve["config"], {"host": "192.0.2.9", "port": 8006, "tokenId": "root@pam!z9", "hasSecret": True, "verifyTls": True})
        self.assertNotIn("secret", json.dumps([res, rmm, pve]).replace("hasSecret", ""))
        for path in ("/api/v30/rmm/config", "/api/v37/proxmox/config"):
            self.assertEqual(self.as_("eve", "GET", path)[0], 403, path)

    def test_an_engineer_cannot_point_the_bridge_elsewhere(self) -> None:
        st, _ = self.as_("eve", "POST", "/api/v30/ansible/bridge/config", {"provider": "awx", "url": "https://elsewhere.example.test"})
        self.assertEqual((st, self.sm._read_settings_file()["ansibleBridge"]["url"]), (403, "https://awx.example.test"))

    def test_actions_of_an_engineer(self) -> None:
        with mock.patch.object(lannoc_docker_actions, "run_docker_quick_action", return_value={"ok": True}):
            body = {"target": "docker", "action": "restart", "container": "web"}
            self.assertEqual([self.as_(u, "POST", "/api/v37/quick-action", body)[0] for u in ("eve", "ann")], [200, 403])
        self.assertEqual([self.as_(u, "POST", "/api/v39/lldp/apply", {"links": []})[0] for u in ("eve", "ann")], [200, 403])
        self.assertEqual(self.as_("eve", "POST", "/api/v37/proxmox/config", {"host": ""})[0], 403)

    def test_the_proxmox_connection_is_saved(self) -> None:
        self.assertEqual(self.call("POST", "/api/v37/proxmox/config", {"host": "pve2.example.test", "tokenId": "root@pam!z9"})[1]["error_key"], "pveErrSecret")
        st, res = self.call("POST", "/api/v37/proxmox/config", {"host": "pve2.example.test:8006", "tokenId": "root@pam!z9", "tokenSecret": "new"})
        self.assertEqual((st, res["config"]["host"], self.sm._read_settings_file()["proxmox"]["tokenSecret"]), (200, "pve2.example.test", "new"))

    def test_guests_do_not_see_where_kuma_is(self) -> None:
        self.assertIn("kumaUrl", self.call("GET", "/api/v39/status-page/config")[1]["config"])
        cfg = self.as_("ann", "GET", "/api/v39/status-page/config")[1]["config"]
        self.assertFalse({"kumaUrl", "kumaSlug", "excludeIds"} & set(cfg))


if __name__ == "__main__":
    unittest.main()
