#!/usr/bin/env python3
"""
Zero-dependency Z9 Control Center API & Endpoint Smoke-Test Suite.
Boots serve_map.py on an ephemeral localhost port with a temporary DATA_DIR
and verifies core GET/POST endpoints, White-Label Branding, Ticketing, IT Glue,
CMDB, Spot-Price, Post-Mortem, Flow Pipelines, Approvals, Quarantine, DR Drill, and /status.
"""

from __future__ import annotations

import _paths  # noqa: F401
import base64
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class Z9ApiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="lannoc_smoke_", ignore_cleanup_errors=True)
        os.environ["DATA_DIR"] = cls._tmp.name
        import serve_map
        cls.sm = serve_map
        serve_map.DATA_DIR = Path(cls._tmp.name)
        # Its own settings file, so the Admin PIN of this test and of others stay apart.
        cls._old_settings = serve_map.SETTINGS_PATH
        serve_map.SETTINGS_PATH = Path(cls._tmp.name) / "settings.json"
        cls.server = serve_map.create_http_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        # A fresh install is locked until an administrator is made with the one-time setup token,
        # and reads require sign-in by default. Do what a real client does, then sign requests.
        setup_tok = (Path(cls._tmp.name) / "setup-token.txt").read_text(encoding="utf-8").strip()
        req = urllib.request.Request(
            cls.base + "/api/auth/setup",
            data=json.dumps({"setupToken": setup_tok, "username": "admin", "password": "smoke-test-pin-1", "pin": "smoke-test-pin-1"}).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            cls.token = json.loads(r.read().decode("utf-8"))["token"]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.sm.SETTINGS_PATH = cls._old_settings
        cls.sm.load_runtime_settings()
        cls._tmp.cleanup()

    def _get(self, path: str) -> tuple[int, bytes, str]:
        req = urllib.request.Request(self.base + path, headers={"X-Z9-Token": self.token})
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read(), r.headers.get("Content-Type", "")

    def _get_json(self, path: str) -> dict:
        st, raw, _ = self._get(path)
        self.assertEqual(st, 200, f"GET {path} returned {st}")
        return json.loads(raw.decode("utf-8"))

    def _post_json(self, path: str, payload: dict) -> dict:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, method="POST", headers={"Content-Type": "application/json", "X-Z9-Token": self.token})
        with urllib.request.urlopen(req, timeout=10) as r:
            self.assertEqual(r.status, 200, f"POST {path} returned {r.status}")
            return json.loads(r.read().decode("utf-8"))

    def test_00_companion_installers_pin_this_origin_and_skip_root(self) -> None:
        """The Tech Companion installers run it as the user, locked to the Control Center that served them."""
        want = f"companion --allow-origin http://127.0.0.1:{self.port}"
        for name in ("companion-install.ps1", "companion-install.sh"):
            st, raw, _ = self._get(f"/api/v56/rmm-agent/{name}")
            self.assertEqual(st, 200)
            body = raw.decode("utf-8")
            self.assertIn(want, body, name)
            self.assertNotIn("already provides the local companion", body, name)
        _, raw, _ = self._get("/api/v56/rmm-agent/companion-install.sh")
        self.assertIn('if [ "$(id -u)" = 0 ]', raw.decode("utf-8"))
        # A Host header that could break out of the command line is never pasted in.
        req = urllib.request.Request(self.base + "/api/v56/rmm-agent/companion-install.ps1",
                                     headers={"X-Z9-Token": self.token, "X-Forwarded-Host": "x'; calc #"})
        with urllib.request.urlopen(req, timeout=10) as r:
            body = r.read().decode("utf-8")
        self.assertNotIn("calc", body)
        self.assertIn("$CompArgs = 'companion'", body)

    def test_00_rmm_role_header_cannot_raise_a_signed_in_user(self) -> None:
        """A Business Mode / SSO user only gets the RMM roles their sign-in groups map to."""
        import urllib.error
        from unittest import mock
        import serve_map

        def fake_user(_saved, tok):
            groups = {"lmb_operator": ["Operators"], "lmb_admin": ["Administrators"]}.get(str(tok or ""))
            return {"id": 1, "username": str(tok), "displayName": str(tok), "groups": groups, "permissions": []} if groups else None

        def get(tok: str) -> int:
            req = urllib.request.Request(self.base + "/api/v56/rmm-agent/session-log", headers={"X-Z9-Token": tok, "X-Z9-Rmm-Group": "ugrp_admins"})
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                return e.code

        import z9_rmm_step_up_routes
        with mock.patch.object(serve_map, "bm_get_session_user", side_effect=fake_user), \
                mock.patch.object(z9_rmm_step_up_routes, "get_session_user", side_effect=fake_user):
            self.assertEqual(get("lmb_operator"), 403)
            self.assertEqual(get("lmb_admin"), 200)
            req = urllib.request.Request(self.base + "/api/v56/rmm-agent/my-roles", headers={"X-Z9-Token": "lmb_operator"})
            with urllib.request.urlopen(req, timeout=10) as r:
                roles = json.loads(r.read().decode("utf-8"))
            self.assertEqual((roles["restricted"], roles["allowed"], roles["active"]), (True, ["ugrp_support"], "ugrp_support"))
        # The Admin PIN session keeps full rights and may pick the role.
        self.assertEqual(get(self.token), 200)

    def test_00a_rmm_list_shows_only_the_roles_customers(self) -> None:
        from unittest import mock
        import serve_map
        import z9_rmm_agent
        fake = {"ok": True, "agents": [{"agent_id": "a1", "customer_id": "c1"}, {"agent_id": "a2", "customer_id": "c2"}],
                "commands": [{"cmd_id": "x1", "agent_id": "a1"}, {"cmd_id": "x2", "agent_id": "a2"}]}
        with mock.patch.object(serve_map, "list_rmm_agents", side_effect=lambda _d: json.loads(json.dumps(fake))), \
                mock.patch.object(z9_rmm_agent, "list_rmm_agents", side_effect=lambda _d: json.loads(json.dumps(fake))), \
                mock.patch.object(serve_map, "rmm_group_customer_scope", return_value=["c1"]), \
                mock.patch.object(z9_rmm_agent, "rmm_group_customer_scope", return_value=["c1"]):
            res = self._get_json("/api/v56/rmm-agent/list")
        self.assertEqual([a["agent_id"] for a in res["agents"]], ["a1"])
        self.assertEqual([c["cmd_id"] for c in res["commands"]], ["x1"])
        with mock.patch.object(serve_map, "list_rmm_agents", side_effect=lambda _d: json.loads(json.dumps(fake))), \
                mock.patch.object(z9_rmm_agent, "list_rmm_agents", side_effect=lambda _d: json.loads(json.dumps(fake))), \
                mock.patch.object(serve_map, "rmm_group_customer_scope", return_value=None), \
                mock.patch.object(z9_rmm_agent, "rmm_group_customer_scope", return_value=None):
            self.assertEqual(len(self._get_json("/api/v56/rmm-agent/list")["agents"]), 2)

    def test_00ab_rmm_actions_stay_inside_the_roles_customers(self) -> None:
        """A role limited to some customers could act on any agent id: kill processes, run commands, open sessions."""
        import urllib.error
        from unittest import mock
        import serve_map
        import z9_rmm_agent
        fake = {"ok": True, "agents": [{"agent_id": "a1", "customer_id": "c1"}, {"agent_id": "a2", "customer_id": "c2"}], "commands": []}
        with mock.patch.object(serve_map, "list_rmm_agents", side_effect=lambda _d: json.loads(json.dumps(fake))), \
                mock.patch.object(z9_rmm_agent, "list_rmm_agents", side_effect=lambda _d: json.loads(json.dumps(fake))), \
                mock.patch.object(serve_map, "rmm_group_customer_scope", return_value=["c1"]), \
                mock.patch("z9_rmm_customers.rmm_group_customer_scope", return_value=["c1"]), \
                mock.patch.object(z9_rmm_agent, "run_agent_service_or_kill", return_value={"ok": True}) as kill:
            with self.assertRaises(urllib.error.HTTPError) as cm:
                self._post_json("/api/v56/rmm-agent/ops/action", {"agent_id": "a2", "action": "kill_pid", "target": "1234"})
            self.assertEqual(cm.exception.code, 403)
            kill.assert_not_called()
            with self.assertRaises(urllib.error.HTTPError) as cm:
                self._get_json("/api/v56/rmm-agent/ops/processes?agent_id=a2")
            self.assertEqual(cm.exception.code, 403)
            self._post_json("/api/v56/rmm-agent/ops/action", {"agent_id": "a1", "action": "kill_pid", "target": "1234"})
            kill.assert_called_once()

    def test_00b_report_schedule_runs_and_oauth_state(self) -> None:
        import urllib.error
        from unittest import mock
        import serve_map
        # A sign-in this server did not start is refused (no login CSRF on the report mailbox).
        try:
            urllib.request.urlopen(self.base + "/api/reports/oauth-callback?code=x&state=report_gmail", timeout=10)
            self.fail("callback accepted an unknown state")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 400)
        # A schedule with every kind of report builds all attachments and sends one mail.
        sc = self._post_json("/api/v57/reports/schedules/save", {
            "name": "All", "frequency": "weekly", "run_hour": 0, "recipients": "ops@example.com",
            "report_types": ["network_executive", "exec_report", "assets_csv", "compliance_pack", "patch_summary", "terminal_usage"]})["schedule"]
        with serve_map._settings_lock:
            saved = serve_map._read_settings_file()
            saved["reports"] = {"provider": "smtp", "smtpHost": "mail.example.com", "to": "x@example.com"}
            saved["v42SslTargets"] = ["127.0.0.1:9"]
            serve_map._write_settings_file(saved)
        sent = {}
        def fake_send(cfg, subject, body, atts):
            sent.update(to=cfg["to"], subject=subject, body=body, names=[a[0] for a in atts])
            return {"ok": True}
        with mock.patch.object(serve_map._z9_report_mail_routes_mod, "send_report_email", side_effect=fake_send):
            res = self._post_json("/api/v57/reports/schedules/run", {"id": sc["id"]})
        self.assertTrue(res["ok"], res)
        self.assertEqual(sent["to"], "ops@example.com")
        self.assertEqual(len(sent["names"]), 1 + 1 + 1 + 1 + 2 + 2, sent)
        self.assertNotIn("could not be generated", sent["body"])
        lst = self._get_json("/api/v57/reports/schedules")["schedules"]
        self.assertEqual(next(x for x in lst if x["id"] == sc["id"])["last_status"], "sent")

    def test_00bb_anonymous_posts_are_refused(self) -> None:
        """Nothing that changes data answers a POST without a session (these were all open)."""
        import urllib.error
        import serve_map

        def anon(path: str, body: bytes = b"{}") -> int:
            req = urllib.request.Request(self.base + path, data=body, method="POST", headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                return e.code

        nodes_before = len(self._get_json("/api/topology").get("nodes") or [])
        for path in ("/api/onboarding/complete", "/api/noc/guest-tokens", "/api/noc/maintenance", "/api/v61/home-view",
                     "/api/v62/ca/init", "/api/v62/app-patching/run", "/api/v63/golden-templates/save", "/api/v63/rmm/merge",
                     "/api/dns-guard", "/api/quick-scan", "/api/service-check"):
            self.assertIn(anon(path), (401, 403), path)
        self.assertEqual(len(self._get_json("/api/topology").get("nodes") or []), nodes_before)
        # Agents, probes and the login itself keep working without a browser session (they bring their own credential).
        self.assertEqual(anon("/api/v56/rmm-agent/telemetry"), 401)  # refused by the agent-token check, not the login gate
        self.assertNotEqual(anon("/api/auth/unlock", b'{"pin":"wrong"}'), 404)
        # Every v63 route is now reachable (they all returned 404 before) and admin-only.
        for p in ("/api/v63/golden-templates/save", "/api/v63/honeypot/config", "/api/v63/rmm/ai-script"):
            self.assertIn(p, serve_map.ADMIN_PROTECTED_POST_PATHS)
        self.assertTrue(self._post_json("/api/v63/golden-templates/save", {"name": "Smoke baseline"})["ok"])

    def test_00bc_drive_oauth_needs_state_and_escapes_errors(self) -> None:
        import urllib.error
        try:
            urllib.request.urlopen(self.base + "/api/cloud-backup/oauth-callback?code=x&state=gdrive_forged", timeout=10)
            self.fail("Drive callback accepted a sign-in this server did not start")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 400)
        with urllib.request.urlopen(self.base + "/api/cloud-backup/oauth-callback?error=%3Cscript%3Ealert(1)%3C/script%3E", timeout=10) as r:
            page = r.read().decode("utf-8")
        self.assertNotIn("<script>alert(1)", page)
        self.assertIn("&lt;script&gt;", page)

    def test_00c_status_settings_need_admin(self) -> None:
        import urllib.error
        req = urllib.request.Request(self.base + "/api/v39/status-page/config", data=b'{"excludeIds":["x"]}', method="POST", headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=10)
            self.fail("status settings saved without the Admin PIN")
        except urllib.error.HTTPError as e:
            self.assertIn(e.code, (401, 403))
        self.assertEqual(self._post_json("/api/v39/status-page/config", {"excludeIds": ["x"]})["config"]["excludeIds"], ["x"])
        self._post_json("/api/v39/status-page/config", {"excludeIds": []})

    def test_01_ui_and_status_page(self) -> None:
        import re as _re
        st, raw, ct = self._get("/")
        self.assertEqual(st, 200)
        self.assertIn("text/html", ct)
        self.assertIn(b"z9-core.js", raw)
        self.assertIn(b"z9-rmm-page.js", raw)
        # Verify EVERY local script and stylesheet returns HTTP 200 (catches files that the server does not know!)
        html_txt = raw.decode("utf-8", errors="replace")
        styles = _re.findall(r'<link rel="stylesheet" href="([^"]+)"', html_txt)
        self.assertGreater(len(styles), 10)
        self.assertEqual([s for s in styles if "?v=" not in s], [], "without the version, a browser may keep the old look after an update")
        for src_attr in set(_re.findall(r'<script[^>]+src="([^"]+)"', html_txt)) | set(styles):
            if src_attr.startswith(("http://", "https://", "//")) or "'" in src_attr or " " in src_attr:
                continue
            path = "/" + src_attr.lstrip("/")
            sst, sraw, _ = self._get(path)
            self.assertEqual(sst, 200, f"Static file {path} returned HTTP {sst}")
            self.assertGreater(len(sraw), 20, f"Static file {path} is empty")

        st2, raw2, _ = self._get("/status")
        self.assertEqual(st2, 200)
        self.assertIn(b"Monitored Infrastructure", raw2)

    def test_02_power_cost_both_routes(self) -> None:
        d1 = self._get_json("/api/v41/power-cost")
        d2 = self._get_json("/api/v41/power/cost")
        self.assertTrue(d1.get("ok"))
        self.assertTrue(d2.get("ok"))
        saved = self._post_json("/api/v41/power/cost", {"rateEurKwh": 0.22, "includeRack": True, "extraDevices": [{"label": "UPS", "watts": 40}]})
        self.assertAlmostEqual(saved.get("rateEurKwh"), 0.22, places=2)
        self.assertGreaterEqual(saved.get("totalWatts", 0), 40)

    def test_03_branding_multislot_and_reset(self) -> None:
        # 1x1 transparent PNG
        png_b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
        res = self._post_json("/api/v48/branding", {
            "enabled": True,
            "brandName": "Acme Test NOC",
            "topbarMaxHeightPx": 28,
            "topbarLogoDataUrl": f"data:image/png;base64,{png_b64}",
            "reportLogoDataUrl": f"data:image/png;base64,{png_b64}",
            "faviconLogoDataUrl": f"data:image/png;base64,{png_b64}",
        })
        self.assertTrue(res.get("hasTopbarLogo"))
        self.assertTrue(res.get("hasReportLogo"))
        self.assertTrue(res.get("hasFaviconLogo"))
        for slot in ("topbar", "report", "favicon"):
            st, raw, ct = self._get(f"/api/v48/branding/logo?slot={slot}")
            self.assertEqual(st, 200)
            self.assertEqual(ct, "image/png")
            self.assertEqual(raw, base64.b64decode(png_b64))
        rst = self._post_json("/api/v48/branding/reset", {})
        self.assertFalse(rst.get("enabled"))
        self.assertFalse(rst.get("hasTopbarLogo"))

    def test_04_flows_templates_and_dry_run(self) -> None:
        tpls = self._get_json("/api/v41/flows/templates")
        self.assertGreaterEqual(len(tpls.get("templates") or []), 7)
        fl = self._get_json("/api/v41/flows")
        fid = fl["flows"][0]["id"]
        run = self._post_json("/api/v41/flows/run", {"id": fid, "dryRun": True})
        self.assertTrue(run.get("ok"))
        self.assertGreaterEqual(len(run.get("trace") or []), 1)

    def test_05_phase7_phase8_phase9_endpoints(self) -> None:
        for path in (
            "/api/v48/ticketing/config",
            "/api/v48/ticketing/tickets",
            "/api/v48/itglue/config",
            "/api/v49/wifi-radar",
            "/api/v49/presence",
            "/api/v49/spot-price",
            "/api/v49/cmdb/config",
            "/api/v49/audio/config",
            "/api/v50/scheduler/status",
            "/api/v50/approvals",
            "/api/v50/jsm-assets/config",
            "/api/v50/workspaces",
            "/api/v50/quarantine",
            "/api/v50/syslog-rules",
            "/api/v50/tco-forecast",
        ):
            res = self._get_json(path)
            self.assertIsInstance(res, dict, f"{path} did not return dict")

        dr = self._post_json("/api/v50/dr-drill", {})
        self.assertIn("score", dr)
        q = self._post_json("/api/v50/quarantine", {"ip": "192.168.0.222", "reason": "smoke-test"})
        self.assertEqual(q.get("action"), "quarantined")
        q2 = self._post_json("/api/v50/quarantine", {"ip": "192.168.0.222", "release": True})
        self.assertEqual(q2.get("action"), "released")
        pm = self._post_json("/api/v49/postmortem/generate", {"title": "Smoke Test Outage", "durationMin": 5})
        self.assertTrue(pm.get("ok"))

    def test_06_phase10_local_ai_endpoints(self) -> None:
        opts = self._get_json("/api/v51/ai/options")
        self.assertTrue(opts.get("ok"))
        fl = self._post_json("/api/v51/ai/build-flow", {"prompt": "Daily pull IT Glue expiring items, AI triage, and open Zendesk ticket"})
        self.assertTrue(fl.get("ok"))
        self.assertGreaterEqual(len((fl.get("flow") or {}).get("nodes") or []), 3)
        ex = self._post_json("/api/v51/ai/exec-summary", {"lang": "en"})
        self.assertTrue(ex.get("ok"))
        inc = self._post_json("/api/v51/ai/incident-report", {"title": "Core Outage", "device": "Router", "durationMin": 12})
        self.assertTrue(inc.get("ok"))
        self.assertIn("[to fill in]", inc.get("markdown") or "", "without AI nothing is made up")
        fz = self._post_json("/api/v51/ai/fuzzy-match", {"rawText": "Host,IPAddr\nASUS Router,192.168.0.1\n"})
        self.assertEqual(fz.get("rowCount"), 1)
        with self.assertRaises(urllib.error.HTTPError) as no_ai:
            self._post_json("/api/v51/ai/explain", {"kind": "diff", "content": "+ permit ip any any"})
        self.assertEqual(no_ai.exception.code, 400, "only a model can explain it")
        nlq = self._post_json("/api/v51/ai/map-query", {"query": "Show offline devices"})
        self.assertTrue(nlq.get("ok"))

    def test_07_guest_wifi_delivery_and_infoscreen(self) -> None:
        # Public zero-login Infoscreen, SVG, and PNG endpoints
        st, raw, ct = self._get("/guest-wifi/qr.svg")
        self.assertEqual(st, 200)
        self.assertIn("image/svg+xml", ct)
        self.assertIn(b"<svg", raw)
        st, raw, _ = self._get("/guest-wifi/qr.svg?qr_only=1")
        self.assertEqual(st, 200)
        self.assertIn(b"<svg", raw)
        st, raw, ct = self._get("/guest-wifi/qr.png")
        self.assertEqual(st, 200)
        self.assertIn("image/png", ct)
        self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))
        st, raw, _ = self._get("/guest-wifi/screen?theme=light")
        self.assertEqual(st, 200)
        body = raw.decode("utf-8", "ignore")
        self.assertIn("<svg", body)
        self.assertIn("gw-clock", body)
        st, raw, ct = self._get("/api/v47/guest-wifi/poster.pdf")
        self.assertEqual(st, 200)
        self.assertIn("application/pdf", ct)
        self.assertTrue(raw.startswith(b"%PDF-1.4"))
        saved = self._post_json("/api/v47/guest-wifi", {
            "publicInfoscreen": True,
            "infoscreenTheme": "light",
            "autoScheduleEnabled": True,
            "autoScheduleCron": "06:30",
            "printMode": "ipp",
            "printFormat": "pdf",
            "ftpProtocol": "ftps",
            "ftpFormat": "both",
        })
        self.assertTrue(saved.get("ok"))
        self.assertEqual((saved.get("config") or {}).get("autoScheduleCron"), "06:30")
        self.assertEqual((saved.get("config") or {}).get("ftpProtocol"), "ftps")

    def test_08_phase11_telemetry_switch_env_isp_redundancy_backup(self) -> None:
        # 1. NetFlow / sFlow Traffic Matrix
        nf = self._post_json("/api/v52/netflow/ingest", {"src": "192.168.0.10", "dst": "10.20.0.5", "dstPort": 443, "proto": 6, "bytes": 5242880, "packets": 4000})
        self.assertTrue(nf.get("ok"))
        self.assertGreaterEqual(nf.get("flowsIngested", 0), 1)
        # 2. Active Switch Port Control -> ITIL Log
        with self.sm._scan_lock:
            topo = self.sm.load_topology()
            topo["nodes"].append({"id": "sw-test", "label": "Core-SW1", "category": "switch", "ips": ["192.0.2.2"]})
            self.sm.save_topology(topo)
        # a PoE bounce is never sent to a switch, so it must say so instead of reporting success
        try:
            bad = self._post_json("/api/v52/switch/port-action", {"switchId": "sw-test", "switchName": "Core-SW1", "port": "4", "action": "poe_bounce"})
            self.assertFalse(bad.get("ok"))
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 400)
        pa = self._post_json("/api/v52/switch/port-action", {"switchId": "sw-test", "switchName": "Core-SW1", "port": "4", "action": "set_vlan", "vlan": "20"})
        self.assertTrue(pa.get("ok"))
        acts = self._get_json("/api/v52/switch/port-actions")
        self.assertGreaterEqual(len(acts.get("actions") or []), 1)
        # 3. Rack Environmental & Leak Sensor Wall
        env = self._post_json("/api/v52/rack-env", {"name": "Top-of-Rack Temp", "rack": "Main Rack", "type": "temp", "source": "manual", "value": 26.2})
        self.assertTrue(env.get("ok"))
        self.assertGreaterEqual(len(env.get("sensors") or []), 1)
        # 4. ISP Outage & SLA Dispute Evidence Pack
        isp = self._post_json("/api/v52/isp-sla", {"ispName": "FiberCo", "circuitId": "FIB-991", "contractDownMbps": 1000, "contractUpMbps": 1000, "slaTargetPct": 99.9})
        self.assertTrue(isp.get("ok"))
        st, raw, _ = self._get("/api/v52/isp-sla/report.html")
        self.assertEqual(st, 200)
        self.assertIn(b"FiberCo", raw)
        st, raw, _ = self._get("/api/v52/isp-sla/report.csv")
        self.assertEqual(st, 200)
        self.assertIn(b"timestamp_utc", raw)
        # 5. TrueNAS & Google Drive Cloud Backup config + ZIP bundle
        cb = self._post_json("/api/v52/cloud-backup/config", {"scheduleEnabled": True, "scheduleTime": "03:30", "truenasMode": "webdav"})
        self.assertTrue(cb.get("ok"))
        st, raw, ct = self._get("/api/v52/cloud-backup/download.zip")
        self.assertEqual(st, 200)
        self.assertIn("application/zip", ct)
        self.assertTrue(raw.startswith(b"PK"))

    def test_09_plugin_sdk_flow_and_war_room(self) -> None:
        self.token = self.sm._auth.issue_token()  # of an emergency code: it can be anybody, so the typed names count
        # 1. Plugin SDK scaffold, hot-reload, poll & flow_block execution
        sc = self._post_json("/api/v53/plugins/scaffold", {})
        self.assertTrue(sc.get("ok"))
        self.assertGreaterEqual(len(sc.get("plugins") or []), 1)
        self.assertGreaterEqual(len(sc.get("flowBlocks") or []), 1)
        self.assertGreaterEqual(len(sc.get("statsCards") or []), 1)
        run_p = self._post_json("/api/v53/plugins/run", {"id": "sample_ping_health", "action": "flow_block", "params": {"blockId": "sample_log_summary"}})
        self.assertTrue(run_p.get("ok"))
        self.assertIn("totalNodes", run_p.get("result") or {})
        # 2. Live Incident War Room: open, pin note, device lock & collision conflict
        wr = self._post_json("/api/v53/warroom/incident", {"action": "open", "owner": "Alice", "title": "Core Switch Outage"})
        self.assertTrue(wr.get("active"))
        nt = self._post_json("/api/v53/warroom/note", {"nodeId": "sw-1", "nodeLabel": "Core-SW1", "author": "Alice", "text": "Checking SFP uplink"})
        self.assertGreaterEqual(len(nt.get("notes") or []), 1)
        lk = self._post_json("/api/v53/warroom/lock", {"nodeId": "sw-1", "nodeLabel": "Core-SW1", "owner": "Alice", "action": "Reboot", "ttlSec": 300})
        self.assertTrue(lk.get("ok"))
        # Second engineer trying to lock the same switch must get HTTP 409 Conflict
        req = urllib.request.Request(
            self.base + "/api/v53/warroom/lock",
            data=json.dumps({"nodeId": "sw-1", "nodeLabel": "Core-SW1", "owner": "Bob", "action": "Reboot"}).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "X-Z9-Token": self.token},
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(ctx.exception.code, 409)
        self._post_json("/api/v53/warroom/incident", {"action": "resolve", "owner": "Alice"})
        # 3. Zero-Trust Remote Edge Ring
        re_add = self._post_json("/api/v53/remote-edge", {"name": "Road-Warrior Laptop", "provider": "wireguard", "tunnelIp": "10.8.0.5", "latencyMs": 19.5})
        self.assertTrue(re_add.get("ok"))
        self.assertGreaterEqual(re_add.get("totalCount", 0), 1)
        re_get = self._get_json("/api/v53/remote-edge")
        self.assertTrue(re_get.get("ok"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
