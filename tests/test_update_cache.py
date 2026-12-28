"""Update cache of a site: who may keep updates, what the agents are told, and what the page saves. All data is made up."""
from __future__ import annotations

import live_server
import z9_rmm_agent as rmm
import z9_rmm_installers
import z9_update_cache as cache

PATH = "/api/v56/rmm-agent/update-cache"
GOOD = {"running": True, "used_bytes": 2048, "from_cache_bytes": 4096, "from_internet_bytes": 2048}


class UpdateCacheTests(live_server.LiveServerCase):
    def setUp(self) -> None:
        super().setUp()
        (self.d / "rmm_agents.json").unlink(missing_ok=True)

    def _pc(self, name: str, ip: str, **more) -> str:
        aid = rmm.register_rmm_agent(self.d, {"enroll_token": rmm.create_enrollment_token(self.d)["token"], "hostname": name, "os": "windows"})["agent_id"]
        st = rmm._load_state(self.d)
        st["agents"][aid].update({"ip": ip, "device_role": "workstation", "customer_id": "c1", "site": "Head Office", "features": ["update-cache"],
                                  "capabilities": {"remote_exec": True}, **more})
        rmm._save_state(self.d, st)
        return aid

    def _in(self, aid: str, **body) -> dict:
        ag = rmm._load_state(self.d)["agents"][aid]
        return rmm.ingest_agent_telemetry(self.d, aid, {"cpu_pct": 1.0, "ip": ag["ip"], "features": ag["features"], **body})

    def test_the_site_gets_the_address_while_the_cache_runs(self) -> None:
        srv = self._pc("syn-srv", "192.168.7.10", device_role="server")
        pc, away, linux = self._pc("syn-pc", "192.168.7.20"), self._pc("syn-away", "192.168.8.20", site="Branch"), self._pc("syn-linux", "192.168.7.30", os="linux")
        self.assertIsNone(self._in(srv)["update_cache"])
        self.assertEqual(self.call("POST", PATH, {"agent_id": srv, "enabled": True, "max_gb": 80})[1]["update_cache"], {"enabled": True, "max_gb": 80, "sources": []})
        self.assertEqual(self._in(srv)["update_cache"], {"max_gb": 80, "hosts": []})
        self.assertEqual(self._in(pc)["update_cache_host"], "")  # not running yet
        self._in(srv, update_cache=GOOD)
        self.assertEqual(self._in(pc)["update_cache_host"], "192.168.7.10")
        self.assertEqual(self._in(away)["update_cache_host"], "")
        self.assertEqual(self._in(linux)["update_cache_host"], "192.168.7.10")
        self.assertNotIn("update_cache_host", self._in(self._pc("syn-mac", "192.168.7.40", os="macos")))  # finds Apple's cache by itself
        self._in(srv, update_cache={"running": False, "error": "port 80: in use"})
        self.assertEqual(self._in(pc)["update_cache_host"], "")
        self._in(srv, update_cache=GOOD)
        st = rmm._load_state(self.d)
        st["agents"][srv]["last_seen_ts"] = 1
        rmm._save_state(self.d, st)
        self.assertEqual(self._in(pc)["update_cache_host"], "")  # the server is off
        self._in(srv, update_cache=GOOD)
        self.call("POST", PATH, {"agent_id": srv, "enabled": False})
        self.assertIsNone(self._in(srv)["update_cache"])
        self.assertEqual(self._in(pc)["update_cache_host"], "")
        self.assertEqual(rmm._load_state(self.d)["agents"][srv]["update_cache"]["max_gb"], 80)  # for the next time

    def test_the_mirror_for_packages(self) -> None:
        both = ["update-cache", "package-mirror"]
        srv = self._pc("syn-srv", "192.168.7.10", device_role="server", features=both)
        old = self._pc("syn-old-srv", "192.168.7.11", device_role="server")
        linux, mac = self._pc("syn-linux", "192.168.7.30", os="linux", features=both), self._pc("syn-mac", "192.168.7.40", os="macos", features=both)
        self.call("POST", PATH, {"agent_id": old, "enabled": True, "max_gb": 50})
        said = self.call("POST", PATH, {"agent_id": srv, "enabled": True, "max_gb": 50, "sources": "Repo.Example.com\nhttps://deb.example.org/debian/ repo.example.com"})[1]
        self.assertEqual(said["update_cache"]["sources"], ["repo.example.com", "deb.example.org"])
        self.assertEqual(self._in(srv, update_cache=GOOD)["update_cache"]["hosts"], ["repo.example.com", "deb.example.org"])
        self._in(old, update_cache=GOOD)
        want = {"caches": ["192.168.7.10"], "hosts": ["deb.example.org", "repo.example.com"]}  # the old server has no mirror
        self.assertEqual(self._in(linux)["package_mirror"], want)
        self.assertEqual(self._in(mac)["package_mirror"], want)
        self.assertNotIn("update_cache_host", self._in(mac))
        self.assertNotIn("package_mirror", self._in(self._pc("syn-pc", "192.168.7.20", features=both)))  # Windows
        self.assertNotIn("package_mirror", self._in(self._pc("syn-old-linux", "192.168.7.31", os="linux")))
        # A second server without the added names: computers use only what both serve.
        two = self._pc("syn-srv2", "192.168.7.12", device_role="server", features=both)
        self.call("POST", PATH, {"agent_id": two, "enabled": True, "max_gb": 50, "sources": "repo.example.com"})
        self._in(two, update_cache=GOOD)
        self.assertEqual(self._in(linux)["package_mirror"], {"caches": ["192.168.7.10", "192.168.7.12"], "hosts": ["repo.example.com"]})
        for aid in (srv, two):
            self.call("POST", PATH, {"agent_id": aid, "enabled": False})
        self.assertEqual(self._in(linux)["package_mirror"], {"caches": [], "hosts": []})
        self.assertEqual(rmm._load_state(self.d)["agents"][two]["update_cache"]["sources"], ["repo.example.com"])  # for the next time
        for bad in ("192.168.7.1", "localhost", "a b_c.example.com", "x@example.com", "repo.example.com:81", "-a.example.com"):
            self.assertEqual(self.call("POST", PATH, {"agent_id": srv, "enabled": True, "max_gb": 50, "sources": bad})[1].get("error_key"), "updCacheErrSource", bad)
        many = " ".join(f"r{i}.example.com" for i in range(41))
        self.assertEqual(self.call("POST", PATH, {"agent_id": srv, "enabled": True, "max_gb": 50, "sources": many})[1].get("error_key"), "updCacheErrMany")

    def test_only_a_server_that_can(self) -> None:
        for want, more in (("updCacheErrRole", {}), ("updCacheErrOld", {"device_role": "server", "features": []}),
                           ("commonErrRemoteExecDisabled", {"device_role": "server", "capabilities": {"remote_exec": False}})):
            aid = self._pc("syn-x", "192.168.7.11", **more)
            self.assertEqual(self.call("POST", PATH, {"agent_id": aid, "enabled": True, "max_gb": 50})[1].get("error_key"), want)
        srv = self._pc("syn-srv", "192.168.7.10", device_role="server")
        for size in (0, 4, 4001, "x", None):
            self.assertEqual(self.call("POST", PATH, {"agent_id": srv, "enabled": True, "max_gb": size})[1].get("error_key"), "updCacheErrSize", size)
        self.call("POST", PATH, {"agent_id": srv, "enabled": True, "max_gb": 50})
        st = rmm._load_state(self.d)
        st["agents"][srv]["device_role"] = "workstation"  # its role was changed later
        rmm._save_state(self.d, st)
        self.assertIsNone(self._in(srv)["update_cache"])

    def test_what_agents_say_is_checked(self) -> None:
        self.assertIsNone(cache.reported("x"))
        self.assertEqual(cache.reported({"running": "yes", "error": "e" * 900, "used_bytes": -1, "from_cache_bytes": float("nan"), "from_internet_bytes": True}),
                         {"running": False, "error": "e" * 200, "used_bytes": 0, "from_cache_bytes": 0, "from_internet_bytes": 0})
        mac = cache.reported({"running": True, "apple": {"running": True, "used_bytes": 5, "to_clients_bytes": "x", "more": 1}})
        self.assertEqual(mac["apple"], {"running": True, "error": "", "used_bytes": 5, "to_clients_bytes": 0, "from_internet_bytes": 0})
        self.assertNotIn("apple", cache.reported({"apple": "x"}))
        for ip, good in (("192.168.7.10", True), ("203.0.113.5", False), ("127.0.0.1", False), ("fd00::1", False), ("a & b", False)):
            self.assertEqual(bool(cache._address({"ip": ip})), good, ip)

    def test_an_old_agent_is_told_nothing(self) -> None:
        self.assertNotIn("update_cache", self._in(self._pc("syn-old", "192.168.7.9", features=[])))

    def test_the_uninstaller_takes_the_setting_back(self) -> None:
        import inspect
        text = inspect.getsource(z9_rmm_installers)
        self.assertLess(text.index("-Name 'DOCacheHost' -EA SilentlyContinue }}"), text.index("Remove-Item -Path 'HKLM:\\\\SOFTWARE\\\\LAN-NOC\\\\Agent',"))
