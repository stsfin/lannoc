"""Shutdown sequences on made-up hosts: no SSH connection and no UPS is contacted."""
import _paths  # noqa: F401
import live_server

import tempfile
import time
import json
import unittest
from pathlib import Path
from unittest import mock

import z9_remote_console
import z9_shutdown_seq as sd


class ShutdownTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_sd_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.ssh, self.waits = [], []
        self.answers = {}

        def fake(data_dir, host, script, **kw):
            self.ssh.append((host, script, kw))
            ans = self.answers.get(host, {"ok": True, "exitCode": 0, "stdout": "", "stderr": ""})
            if isinstance(ans, Exception):
                raise ans
            return ans
        for p in (mock.patch.object(z9_remote_console, "run_remote_script", fake), mock.patch.object(sd, "_wait", self.waits.append)):
            p.start()
            self.addCleanup(p.stop)

    def save(self, **kw):
        body = {"name": "Syn rack", "steps": [{"host": "10.9.0.11", "user": "ops", "keyId": "k1"}, {"host": "10.9.0.12", "delaySec": 300}], **kw}
        return sd.save_shutdown_seq(self.d, body)["sequence"]["id"]

    def done(self):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            s = sd.list_shutdown_seqs(self.d)["sequences"][0]
            if s.get("lastRun") and s["lastRun"]["finishedAt"] and not s["running"]:
                return s["lastRun"]
            time.sleep(0.02)
        self.fail("run did not finish")

    def test_dry_run_touches_nothing(self):
        res = sd.run_shutdown_seq(self.d, self.save())
        self.assertEqual([s["status"] for s in res["steps"]], ["dry-run", "dry-run"])
        self.assertIn("ops@10.9.0.11", res["steps"][0]["detail"])
        self.assertEqual(self.ssh, [])

    def test_live_run_reaches_every_host_with_its_user_key_and_full_wait(self):
        self.answers["10.9.0.11"] = OSError("syn unreachable")
        self.assertTrue(sd.run_shutdown_seq(self.d, self.save(), dry_run=False)["started"])
        run = self.done()
        self.assertEqual([s["status"] for s in run["steps"]], ["error", "ok"])
        self.assertEqual(self.ssh[0], ("10.9.0.11", "sudo shutdown -h now", {"user": "ops", "key_id": "k1", "timeout": 25}))
        self.assertEqual(self.waits, [300])

    def test_a_host_that_hangs_up_is_going_down_but_a_refused_login_is_an_error(self):
        self.answers["10.9.0.11"] = {"ok": False, "exitCode": 255, "stdout": "", "stderr": "Connection to 10.9.0.11 closed by remote host."}
        self.answers["10.9.0.12"] = {"ok": False, "exitCode": 255, "stdout": "", "stderr": "Permission denied (publickey)."}
        sd.run_shutdown_seq(self.d, self.save(), dry_run=False)
        self.assertEqual([s["status"] for s in self.done()["steps"]], ["ok", "error"])

    def test_the_same_sequence_does_not_run_twice_at_once(self):
        sid = self.save()
        with mock.patch.object(sd, "_RUNNING", {sid}):
            self.assertFalse(sd.run_shutdown_seq(self.d, sid, dry_run=False)["ok"])

    def test_ups_starts_it_once_and_only_when_armed_on_battery_and_low(self):
        ups = {"ok": True, "status": "OL CHRG", "chargePct": 10}
        sent = []

        def check():
            return sd.check_ups(self.d, lambda *a: sent.append(a), lambda *a: dict(ups))
        sid = self.save()
        ups.update(status="OB DISCHRG")
        self.assertEqual(check(), [])  # not armed
        self.save(id=sid, autoRun=True, upsHost="10.9.0.50", upsThresholdPct=20)
        ups.update(status="OL CHRG")
        self.assertEqual(check(), [])  # low, but on mains
        ups.update(status="OB DISCHRG", chargePct=60)
        self.assertEqual(check(), [])
        ups.update(chargePct=20)
        self.assertEqual(check(), [sid])
        self.assertEqual(self.done()["reason"], "ups")
        self.assertEqual(check(), [])  # once per outage
        ups.update(ok=False, status="", chargePct=None)
        self.assertEqual(check(), [])  # no answer does not arm it again
        ups.update(ok=True, status="OB LB")
        self.assertEqual(check(), [])
        ups.update(status="OL", chargePct=80)
        check()
        ups.update(status="OB LB", chargePct=None)
        self.assertEqual(check(), [sid])
        self.done()
        self.assertEqual([a[0] for a in sent], ["ups_shutdown", "ups_shutdown"])

    def test_ups_watch_runs_with_the_flows_module_off(self):
        import threading
        import z9_modules
        z9_modules.save_modules_config(self.d, {"modules": {"flows": False}})
        self.addCleanup(z9_modules.save_modules_config, self.d, {"profile": "enterprise_msp"})
        stop, asked = threading.Event(), threading.Event()
        self.addCleanup(stop.set)
        with mock.patch.object(sd, "_UPS_EVERY_SEC", 0.02), mock.patch.object(sd, "check_ups", lambda *_a: asked.set() or []):
            sd.start_ups_watch(self.d, stop)
            self.assertTrue(asked.wait(10))
            stop.set()

    def test_auto_run_needs_a_ups_and_a_webhook_secret_is_not_shown(self):
        self.assertFalse(sd.save_shutdown_seq(self.d, {"name": "x", "steps": [{"host": "h"}], "autoRun": True})["ok"])
        full = "https://hook.test/x?token=syn-secret"
        sid = self.save(steps=[{"method": "webhook", "webhookUrl": full}])
        shown = sd.list_shutdown_seqs(self.d)["sequences"][0]
        self.assertNotIn("syn-secret", str(shown) + str(sd.run_shutdown_seq(self.d, sid)))
        sd.save_shutdown_seq(self.d, {"id": sid, "name": "y", "steps": shown["steps"]})
        self.assertIn("syn-secret", (self.d / "v45_shutdown_seqs.json").read_text(encoding="utf-8"))


class ShutdownHttpEditTests(live_server.LiveServerCase):
    def test_edit_saved_sequence_commands_waits_and_order_over_http(self):
        st, res = self.call("POST", "/api/v45/shutdown-seqs", {
            "name": "Rack A",
            "steps": [
                {"label": "PVE", "method": "ssh", "host": "192.168.50.10", "user": "root", "command": "sudo shutdown -h now", "delaySec": 0},
                {"label": "NAS", "method": "ssh", "host": "192.168.50.20", "user": "admin", "command": "sudo shutdown -h now", "delaySec": 15},
            ],
        })
        self.assertEqual(st, 200)
        self.assertTrue(res["ok"])
        sid = res["sequence"]["id"]

        # Edit existing sequence by ID: rename, reorder, custom command & wait
        st2, res2 = self.call("POST", "/api/v45/shutdown-seqs", {
            "id": sid,
            "name": "Rack A (Edited)",
            "autoRun": True,
            "upsHost": "192.168.50.5",
            "upsThresholdPct": 25,
            "steps": [
                {"label": "NAS", "method": "ssh", "host": "192.168.50.20", "user": "admin", "command": "midclt call system.shutdown", "delaySec": 0},
                {"label": "PVE", "method": "ssh", "host": "192.168.50.10", "user": "root", "command": "pvesh create /nodes/pve/status -command shutdown", "delaySec": 45},
            ],
        })
        self.assertEqual(st2, 200)
        self.assertEqual(res2["sequence"]["id"], sid)

        st_l, lst = self.call("GET", "/api/v45/shutdown-seqs")
        self.assertEqual(st_l, 200)
        self.assertEqual(len(lst["sequences"]), 1)
        seq = lst["sequences"][0]
        self.assertEqual(seq["name"], "Rack A (Edited)")
        self.assertEqual(seq["upsThresholdPct"], 25)
        self.assertEqual(seq["steps"][0]["command"], "midclt call system.shutdown")
        self.assertEqual(seq["steps"][1]["delaySec"], 45)

        # Dry-run reflects edited order, command and wait
        st_d, dry = self.call("POST", "/api/v45/shutdown-seqs/run", {"id": sid, "dryRun": True})
        self.assertEqual(st_d, 200)
        self.assertIn("midclt call system.shutdown", dry["steps"][0]["detail"])
        self.assertIn("+45 s", dry["steps"][1]["detail"])

        # A webhook step keeps its secret when it moves, and the name of the UPS stays although the page doesn't send it
        hook = {"label": "Hook", "method": "webhook", "webhookUrl": "https://hook.example/off?token=syn-secret-9"}
        self.call("POST", "/api/v45/shutdown-seqs", {"id": sid, "name": "B", "upsName": "rack-ups", "steps": [hook, {"label": "NAS", "host": "192.168.50.20"}]})
        shown = self.call("GET", "/api/v45/shutdown-seqs")[1]["sequences"][0]["steps"]
        self.assertNotIn("syn-secret-9", str(shown))
        self.call("POST", "/api/v45/shutdown-seqs", {"id": sid, "name": "B", "steps": [{**shown[1], "was": 1}, {**shown[0], "was": 0}]})
        saved = json.loads((self.d / "v45_shutdown_seqs.json").read_text(encoding="utf-8"))
        saved = next(x for x in (saved if isinstance(saved, list) else saved["sequences"]) if x["id"] == sid)
        self.assertEqual((saved["steps"][1]["webhookUrl"], saved["upsName"]), (hook["webhookUrl"], "rack-ups"))

        # Delete cleans up
        st_x, dx = self.call("POST", "/api/v45/shutdown-seqs/delete", {"id": sid})
        self.assertEqual(st_x, 200)
        self.assertEqual(dx["deleted"], 1)


if __name__ == "__main__":
    unittest.main()
