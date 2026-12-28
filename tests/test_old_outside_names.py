"""Names other programs and people use: the one from before 5.41 still works next to the new one (docs/RENAME-PLAN.md, batch 6)."""
from __future__ import annotations

import _paths  # noqa: F401
import http.client
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import z9_ansible
import z9_backup_offsite
import z9_prometheus_metrics
import z9_rmm_script_sdk
import z9_site_agents
from live_server import LiveServerCase

ROOT = Path(__file__).resolve().parent.parent
PAGES = ("network-map.html", "mobile.html", "setup.html")
NODE = {"id": "syn-1", "label": "syn-host", "ip": "192.0.2.5", "mac": "02:00:00:00:00:05", "category": "server", "online": True}


class SignInNames(LiveServerCase):
    def ask(self, **headers: str) -> tuple[int, http.client.HTTPMessage]:
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=20)
        try:
            c.request("GET", "/api/settings", headers={k.replace("_", "-"): v for k, v in headers.items()})
            r = c.getresponse()
            r.read()
            return r.status, r.headers
        finally:
            c.close()

    def test_both_headers_and_both_cookies_sign_in(self) -> None:
        for headers in ({"X_Z9_Token": self.token}, {"X_LanMap_Token": self.token}, {"x_lanmap_token": self.token},
                        {"Cookie": f"z9_session={self.token}"}, {"Cookie": f"lanmap_session={self.token}"}):
            self.assertEqual(self.ask(**headers)[0], 200, list(headers))
        self.assertEqual(self.ask()[0], 401)

    def test_the_new_name_counts_when_both_are_there(self) -> None:
        self.assertEqual(self.ask(X_Z9_Token="syn-wrong", X_LanMap_Token=self.token)[0], 401)
        self.assertEqual(self.ask(X_Z9_Token=self.token, X_LanMap_Token="syn-wrong")[0], 200)
        self.assertEqual(self.ask(Cookie=f"lanmap_session=syn-wrong; z9_session={self.token}")[0], 200)

    def test_the_old_cookie_goes_with_a_new_sign_in_or_a_sign_out(self) -> None:
        import serve_map

        class Sent(serve_map.Z9Handler):
            def __init__(self, cookie: str) -> None:
                self.headers, self.connection, self.out = {"Cookie": cookie}, None, []
                self._headers_buffer, self.request_version, self.wfile = [], "HTTP/1.1", mock.Mock()

            def send_header(self, k: str, v: str) -> None:
                self.out.append((k, v))

        for token in ("syn-new", ""):
            h = Sent("lanmap_session=syn-old")
            h._set_session_cookie(token)
            h.end_headers()
            cookies = [v for k, v in h.out if k == "Set-Cookie"]
            self.assertTrue(cookies[0].startswith(f"z9_session={token};"))
            self.assertTrue(cookies[1].startswith("lanmap_session=;") and "Max-Age=0" in cookies[1])


class ServerSettings(unittest.TestCase):
    def test_an_old_setting_counts_unless_the_new_one_is_set(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            env = {**os.environ, "DATA_DIR": d, "LANMAP_CORS_ORIGINS": "https://old.example", "LANMAP_SYN_A": "old", "Z9_SYN_A": "new"}
            code = "import os,serve_map as s;print(sorted(s.CORS_ALLOWED_ORIGINS),os.environ['Z9_SYN_A'])"
            out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(out.stdout.strip().splitlines()[-1:], ["['https://old.example'] new"], out.stderr)


class BrowserSettings(unittest.TestCase):
    def test_every_page_moves_them_before_it_reads_one(self) -> None:
        found = set()
        for name in PAGES:
            text = (ROOT / name).read_text(encoding="utf-8")
            move = re.search(r"<script>/\* Settings from before 5\.41.*?</script>", text)
            self.assertIsNotNone(move, name)
            found.add(move[0])
            first = re.search(r"z9_\w+_v1|<script src=", text)
            self.assertLess(move.start(), first.start(), name)
        self.assertEqual(len(found), 1, "the pages must hold the same lines")
        status = (ROOT / "modules" / "map" / "z9-status-page.js").read_text(encoding="utf-8")  # the status page holds no script of its own
        self.assertTrue(status.startswith(found.pop().removeprefix("<script>").removesuffix("</script>")))

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_move_itself(self) -> None:
        code = re.search(r"<script>(/\* Settings from before 5\.41.*?)</script>", (ROOT / "mobile.html").read_text(encoding="utf-8"))[1]
        js = """class S{constructor(o){Object.assign(this,o)}getItem(k){return this[k]??null}setItem(k,v){this[k]=v}removeItem(k){delete this[k]}}
var localStorage=new S({lanmap_theme_v1:'paper','lanmap.rdFps':'30',lannoc_roll_hidden_v1:'1',lanmap_lang_v1:'fi',z9_lang_v1:'en',other_app:'x'}),sessionStorage=new S({lanmap_auth_token_v1:'syn'});
""" + code + "\nconsole.log(JSON.stringify([localStorage,sessionStorage]))"
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(json.loads(out.stdout), [{"z9_theme_v1": "paper", "z9.rdFps": "30", "z9_roll_hidden_v1": "1", "z9_lang_v1": "fi", "other_app": "x"},
                                                  {"z9_auth_token_v1": "syn"}], out.stderr)


class NamesInOtherPrograms(unittest.TestCase):
    def test_prometheus_gets_each_value_under_both_names(self) -> None:
        lines = z9_prometheus_metrics.format_prometheus_metrics({"nodes": [NODE], "meta": {"router": {"wanDownMbps": 5}}}).splitlines()
        new = [x for x in lines if x.startswith("z9_")]
        self.assertGreaterEqual(len(new), 4)
        self.assertEqual(sorted("lanmap_" + x[3:] for x in new), sorted(x for x in lines if x.startswith("lanmap_")))

    def test_ansible_gets_each_variable_under_both_names(self) -> None:
        host = z9_ansible.build_ansible_inventory({"nodes": [{**NODE, "vlan": 7}]})["_meta"]["hostvars"]["syn-host"]
        self.assertEqual((host["z9_mac"], host["z9_vlan"], host["z9_online"]), ("02:00:00:00:00:05", 7, True))
        self.assertEqual({k[3:]: v for k, v in host.items() if k.startswith("z9_")}, {k[7:]: v for k, v in host.items() if k.startswith("lanmap_")})

    def test_a_script_gets_its_variables_under_both_names(self) -> None:
        for shell in ("bash", "powershell"):
            text = z9_rmm_script_sdk.build_script_preamble(shell, {"who": "Ann"})
            self.assertTrue("Z9_VAR_WHO" in text and "LANNOC_VAR_WHO" in text, shell)

    def test_the_probe_reads_both_names_and_keeps_its_old_file(self) -> None:
        spec = importlib.util.spec_from_file_location("z9_probe_names", ROOT / "modules" / "rmm" / "z9-probe.py")
        probe = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(probe)
        with mock.patch.dict(os.environ, {"LANNOC_SITE": "old", "LANNOC_SERVER": "https://old.example", "Z9_SERVER": "https://new.example"}):
            self.assertEqual((probe._setting("SITE"), probe._setting("SERVER"), probe._setting("SUBNET")), ("old", "https://new.example", ""))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(probe.Path, "home", return_value=Path(d)):
            self.assertEqual(probe._default_state_path().name, ".z9-probe.json")
            (Path(d) / ".lannoc-probe.json").write_text("{}", encoding="utf-8")
            self.assertEqual(probe._default_state_path().name, ".lannoc-probe.json")

    def test_the_site_agent_reads_both_names(self) -> None:
        code = z9_site_agents.generate_agent_script("https://made.example", "Syn-Site")
        with mock.patch.dict(os.environ, {"LANNOC_API_KEY": "syn-old", "LANNOC_SITE": "old", "Z9_SITE": "new"}):
            space: dict = {"__name__": "site_agent"}
            exec(compile(code, "z9-site-agent.py", "exec"), space)
        self.assertEqual((space["API_KEY"], space["SITE"], space["SERVER"]), ("syn-old", "new", "https://made.example"))

    def test_old_backups_are_found_and_sorted_with_the_new_ones(self) -> None:
        names = ["lannoc-backup-20261201-010101.lannoc-backup.gz", "z9-backup-20261228-010101.z9-backup.enc", "lannoc-backup-20261227-010101.lannoc-backup.enc"]
        with tempfile.TemporaryDirectory() as d:
            for n in [*names, "somebody-elses.txt"]:
                (Path(d) / n).write_bytes(b"x")
            here = z9_backup_offsite._FolderPlace.__new__(z9_backup_offsite._FolderPlace)
            here.dir, here.place = Path(d), "syn"
            self.assertEqual([x["name"] for x in here.earlier()], [names[1], names[2], names[0]])


if __name__ == "__main__":
    unittest.main()
