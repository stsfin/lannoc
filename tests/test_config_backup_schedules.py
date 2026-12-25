"""Scheduled configuration backups: what is saved, when they run, and what happens when one fails.

Synthetic configs and addresses only; the devices are faked, nothing reaches a real one.
"""
import _paths  # noqa: F401

import inspect
import json
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import lannoc_secret_refs
import lannoc_config_backup as store
import lannoc_config_schedules as cf
import lannoc_config_capture as noc
from lannoc_common import KeyedError
from live_server import LiveServerCase

CFG = "# {at} by RouterOS 7.16\n# software id = SYNT-0001\n/system identity set name=syn-sw\n{more}"
REFUSED = KeyedError("vndErrLogin", "The device refused the sign-in. Check the user name and the password.")


class ScheduleCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_cfgsched_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.alerts, self.asked, self.answers = [], [], {}
        self.now = 1_800_000_000.0
        for p in (mock.patch.object(noc, "open_url", self.closed), mock.patch.object(noc, "run_with_password", self.ssh),
                  mock.patch.object(cf.time, "time", lambda: self.now)):
            p.start()
            self.addCleanup(p.stop)

    @staticmethod
    def closed(*a, **k):
        raise OSError("closed")

    def ssh(self, host, port, user, password, command, timeout):
        self.asked.append((host, password))
        res = self.answers.get(host, CFG.format(at="2026-12-24 03:00:00", more=""))
        if callable(res):
            res = res()
        if isinstance(res, Exception):
            raise res
        return res

    def add(self, n=1, **more):
        row = {"id": f"s{n}", "nodeId": f"syn-{n}", "label": f"Syn {n}", "ip": f"192.0.2.{n}", "kind": "routeros", "username": "admin",
               "password": f"syn-pw-{n}", "intervalHours": 24, "alertOnDrift": True, "enabled": True, **more}
        return cf.save_config_schedule(self.d, row)

    def run_due(self, hours=0.0, **k):
        self.now += hours * 3600
        return cf.run_due_config_backups(self.d, lambda *a: self.alerts.append(a), **k)

    def rows(self):
        return {r["id"]: r for r in cf.get_config_schedules(self.d, include_secrets=True)}


class SavingTests(ScheduleCase):
    def test_the_same_device_is_kept_once(self):
        self.add(1, id="")
        self.add(1, id="", intervalHours=6)
        self.assertEqual([r["intervalHours"] for r in self.rows().values()], [6])

    def test_one_can_be_removed_and_turned_off(self):
        self.add(1), self.add(2)
        cf.save_config_schedule(self.d, {"id": "s1", "enabled": False})
        self.assertEqual((self.rows()["s1"]["enabled"], self.rows()["s1"]["ip"], self.rows()["s1"]["password"]), (False, "192.0.2.1", "syn-pw-1"))
        self.run_due()
        self.assertEqual([h for h, _ in self.asked], ["192.0.2.2"])
        cf.delete_config_schedule(self.d, "s2")
        self.assertEqual(list(self.rows()), ["s1"])

    def test_a_bad_address_or_number_is_refused(self):
        for bad in ({"ip": "syn-switch"}, {"ip": ""}, {"port": "abc"}, {"port": 70000}, {"intervalHours": 0}, {"kind": "telnet"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.add(1, **bad)
        self.assertEqual(self.rows(), {})

    def test_the_saved_password(self):
        self.add(1)
        shown = cf.get_config_schedules(self.d)[0]
        self.assertNotIn("syn-pw-1", json.dumps(shown))
        self.assertTrue(shown["hasPassword"])
        self.add(1, password="")
        self.assertEqual(self.rows()["s1"]["password"], "syn-pw-1", "empty keeps it")
        with self.subTest("another address does not get it"), self.assertRaises(KeyedError):
            self.add(1, password="", ip="198.51.100.9")
        self.add(1, password="", clearPassword=True)
        self.assertEqual(self.rows()["s1"]["password"], "")


class RunningTests(ScheduleCase):
    def test_one_bad_address_does_not_stop_the_others(self):
        self.add(1), self.add(3)
        rows = json.loads((self.d / "config_schedules.json").read_text(encoding="utf-8"))
        rows.insert(1, {**rows[0], "id": "bad", "nodeId": "bad", "ip": "not an address"})  # saved by an older version
        rows.insert(2, {**rows[0], "id": "odd", "nodeId": "odd", "lastRunTs": "z", "ip": "192.0.2.77", "port": "x", "intervalHours": "y"})
        (self.d / "config_schedules.json").write_text(json.dumps(rows), encoding="utf-8")
        res = self.run_due()
        self.assertEqual((res["ran"], res["failed"]), (3, 1))
        self.assertEqual(self.rows()["bad"]["lastError"]["error_key"], "hwErrHost")
        self.asked.clear()
        self.run_due(0.1)
        self.assertEqual(self.asked, [], "those that worked wait for their next time")

    def test_a_schedule_saved_or_removed_meanwhile_stays_so(self):
        self.add(1), self.add(2)

        def meanwhile():
            self.add(3)
            cf.delete_config_schedule(self.d, "s2")
            cf.save_config_schedule(self.d, {"id": "s1", "intervalHours": 48})
            return "/system identity set name=x\n"
        self.answers["192.0.2.1"] = meanwhile
        with mock.patch.object(cf, "_BACKUPS_AT_ONCE", 1):
            self.run_due()
        self.assertEqual(sorted(self.rows()), ["s1", "s3"])
        self.assertEqual((self.rows()["s1"]["intervalHours"], self.rows()["s1"]["lastRunTs"]), (48, int(self.now)))

    def test_a_slow_device_does_not_hold_up_the_others(self):
        self.add(1), self.add(2)
        second_done = threading.Event()
        self.answers["192.0.2.1"] = lambda: "/a\n" if second_done.wait(5) else KeyedError("x", "held up")
        self.answers["192.0.2.2"] = lambda: second_done.set() or "/b\n"
        self.assertEqual(self.run_due()["ran"], 2)

    def test_the_first_backups_of_several_devices_at_once(self):
        """On Windows some were refused as "Invalid device ID" while another thread made the folder."""
        for n in range(1, 5):
            self.add(n)
        for _ in range(15):
            shutil.rmtree(self.d / "config_backups", ignore_errors=True)
            self.assertEqual(self.run_due(25)["failed"], 0)

    def test_the_same_one_does_not_run_twice_at_once(self):
        self.add(1)
        self.answers["192.0.2.1"] = lambda: self.run_due() and "/a\n"
        self.run_due()
        self.assertEqual(len(self.asked), 1)

    def test_run_now(self):
        self.add(1), self.add(2)
        self.run_due()
        self.asked.clear()
        self.assertEqual(self.run_due(only="s2")["ran"], 1)
        self.assertEqual(self.asked, [("192.0.2.2", "syn-pw-2")])
        with self.assertRaises(KeyedError):
            self.run_due(only="gone")

    def test_the_scan_does_not_wait_for_them(self):
        import serve_map
        self.assertNotIn("run_due_config_backups", inspect.getsource(serve_map.run_quick_scan))
        stop, ran = threading.Event(), threading.Event()
        with mock.patch.object(cf, "_SCHEDULE_CHECK_SEC", 0.01), mock.patch.object(cf, "_schedules_started", False), \
             mock.patch.object(cf, "run_due_config_backups", lambda *a, **k: ran.set()):
            cf.start_config_backup_scheduler(self.d, stop)
            self.assertTrue(ran.wait(5))
            stop.set()


class FailureTests(ScheduleCase):
    def test_a_refused_sign_in_is_shown_and_alerted_once(self):
        self.add(1)
        self.answers["192.0.2.1"] = REFUSED
        self.assertEqual(self.run_due()["failed"], 1)
        shown = cf.get_config_schedules(self.d)[0]
        self.assertEqual((shown["lastError"]["error_key"], shown["failCount"]), ("vndErrLogin", 1))
        self.assertEqual([(a[0], a[1], a[2]) for a in self.alerts], [("backup_failed", "syn-1", "Syn 1")])
        self.run_due(1)
        self.assertEqual(len(self.asked), 1, "a wrong password is not tried again and again: that can lock the account")
        self.run_due(24)
        self.assertEqual((len(self.asked), len(self.alerts)), (2, 1))

    def test_no_answer_is_tried_again_soon_and_alerted_when_it_lasts(self):
        self.add(1)
        self.answers["192.0.2.1"] = KeyedError("v60WrFailed", "192.0.2.1 did not answer: SSH, 15 s", {"vendor": "192.0.2.1", "detail": "SSH, 15 s"})
        self.run_due()
        self.assertEqual(self.alerts, [], "it may be restarting")
        self.run_due(0.3)
        self.assertEqual((len(self.asked), len(self.alerts)), (2, 1))
        del self.answers["192.0.2.1"]
        self.assertEqual(self.run_due(2)["ran"], 1)
        row = self.rows()["s1"]
        self.assertEqual((row["lastError"], row["failCount"], row["lastOkTs"]), (None, 0, int(self.now)))

    def test_a_reference_is_looked_up_and_never_sent(self):
        self.add(1, password="${ENV:LANNOC_SYN_SW}")
        with mock.patch.dict("os.environ", {"LANNOC_SYN_SW": "from-env"}):
            self.run_due()
        self.assertEqual(self.asked, [("192.0.2.1", "from-env")])
        self.asked.clear()
        self.run_due(25)
        self.assertEqual(self.asked, [], "the reference itself must not go to the device")
        self.assertEqual(self.rows()["s1"]["lastError"]["error_key"], "v43SecErrUnset")
        with mock.patch.object(lannoc_secret_refs, "resolve_secret_ref", lambda *a: (None, "VAULT", "Vault error: closed")), \
             self.assertRaises(KeyedError):
            lannoc_secret_refs.require_secret("${VAULT:a/b#c}")


class DriftTests(ScheduleCase):
    def test_only_a_real_change_is_one(self):
        self.add(1)
        self.run_due()
        self.answers["192.0.2.1"] = CFG.format(at="2026-12-25 03:00:00", more="").replace("\n", "\r\n")
        self.assertEqual(self.run_due(24)["drifts"], 0)
        self.assertEqual(self.alerts, [], "only the time of the export is new")
        self.answers["192.0.2.1"] = CFG.format(at="2026-12-26 03:00:00", more="/interface vlan add name=guest vlan-id=30\n")
        self.assertEqual(self.run_due(24)["drifts"], 1)
        self.assertEqual((self.alerts[0][0], self.alerts[0][2]), ("config_changed", "Syn 1"))
        self.assertEqual(self.rows()["s1"]["lastChangeTs"], int(self.now))

    def test_without_the_switch_it_is_only_shown(self):
        self.add(1, alertOnDrift=False)
        self.run_due()
        self.answers["192.0.2.1"] = "/other\n"
        self.assertEqual(self.run_due(24)["drifts"], 1)
        self.assertEqual(self.alerts, [])

    def test_the_alert_needs_no_second_switch(self):
        """It was sent as "baseline_drift", whose own switch is off by default."""
        from lannoc_alerts import ALERT_KIND_TO_FLAG
        from lannoc_alert_followup import EVENT_OF_KIND
        self.assertNotIn("config_changed", ALERT_KIND_TO_FLAG)
        self.assertEqual(EVENT_OF_KIND["config_changed"], "drift")


class RestAnswerTests(ScheduleCase):
    def rest(self, body):
        import io
        with mock.patch.object(noc, "open_url", lambda *a, **k: io.BytesIO(body.encode())):
            return noc.backup_device_config(self.d, "syn-1", "192.0.2.1", "routeros_rest", "admin", "syn-pw-1")

    def test_what_the_device_answers(self):
        text = "/system identity set name=syn\n/ip service set www disabled=yes\n"
        for body in (text, json.dumps(text), json.dumps({"ret": text})):
            res = self.rest(body)
            self.assertEqual(store.read_snapshot(self.d, "syn-1", res["file"]), text)
        self.assertEqual(self.asked, [])
        for body in ("[]", "{}", "<!DOCTYPE html><title>Login</title>", '{"error":400,"message":"Bad Request"}'):
            with self.subTest(body=body):
                self.asked.clear()
                self.assertTrue(self.rest(body)["ok"])
                self.assertEqual(len(self.asked), 1, "no configuration in it: SSH is asked")

    def test_errors_have_a_translation(self):
        self.answers["192.0.2.1"] = " \n"
        self.assertEqual(noc.backup_device_config(self.d, "a", "192.0.2.1", "ssh", "admin", "x")["error_key"], "cfgErrEmpty")
        with mock.patch.object(noc.shutil, "which", lambda *_: None):
            self.assertEqual(noc.backup_device_config(self.d, "a", "192.0.2.1", "ssh", "admin", "")["error_key"], "errNoProgram")


class RouteTests(LiveServerCase):
    def test_save_list_run_and_delete(self):
        url, row = "/api/noc/config-schedules", {"nodeId": "syn-r", "label": "Syn R", "ip": "192.0.2.50", "kind": "ssh", "username": "ops",
                                                 "password": "syn-route-pw", "port": 2222, "intervalHours": 12}
        st, res = self.call("POST", url, {"action": "save", "schedule": row})[:2]
        self.assertEqual(st, 200, res)
        sid = res["schedules"][-1]["id"]
        st, res = self.call("GET", url)[:2]
        self.assertEqual((st, len(res["schedules"]), "syn-route-pw" in json.dumps(res)), (200, 1, False))
        with mock.patch.object(noc, "run_with_password", lambda *a: "/x\n"):
            st, res = self.call("POST", url, {"action": "run", "id": sid})[:2]
        self.assertEqual((st, res["ran"], res["schedules"][0]["failCount"]), (200, 1, 0), res)
        st, res = self.call("POST", url, {"action": "save", "schedule": {**row, "ip": "no address"}})[:2]
        self.assertEqual((st, res["error_key"]), (400, "hwErrHost"))
        st, res = self.call("POST", url, {"action": "delete", "id": sid})[:2]
        self.assertEqual((st, res["schedules"]), (200, []))
        st, res = self.call("POST", url, {"action": "nonsense"})[:2]
        self.assertEqual(st, 400, "an unknown action used to wipe the list")


if __name__ == "__main__":
    unittest.main()