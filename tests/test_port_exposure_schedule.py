"""Tests for scheduled port-exposure drift checks and new-port alerting."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import time
import threading
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "security", "rmm", "automation", "map"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lannoc_port_exposure as pe  # noqa: E402


class TestPortExposureSchedule(unittest.TestCase):
    def test_config_round_trip_and_bounds(self):
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            cfg = pe.save_port_exposure_config(dd, {"schedule_hours": 6, "alert_on_drift": True})
            self.assertEqual(cfg["schedule_hours"], 6)
            self.assertTrue(cfg["alert_on_drift"])

            cfg2 = pe.save_port_exposure_config(dd, {"schedule_hours": 500, "alert_on_drift": False})
            self.assertEqual(cfg2["schedule_hours"], 168)
            self.assertFalse(cfg2["alert_on_drift"])

    def test_scheduled_drift_fires_alert_once_per_24h_and_respects_interval(self):
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            pe.save_port_exposure_config(dd, {"schedule_hours": 6, "alert_on_drift": True})
            topo = {"nodes": [{"id": "n1", "label": "App Server", "ips": ["192.168.50.10"]}]}
            alerts: list[tuple] = []

            def _notify(kind, node_id, label, detail):
                alerts.append((kind, node_id, label, detail))
                return True

            # 1) First scheduled run establishes baseline [443] -> no drift, no alert
            r1 = pe.maybe_run_scheduled_port_exposure(
                dd, lambda: topo, notify_fn=_notify, scanner_fn=lambda ip, ports: [443]
            )
            self.assertIsNotNone(r1)
            self.assertEqual(r1["drift_count"], 0)
            self.assertFalse(r1["alerted"])
            self.assertEqual(alerts, [])

            # 2) 1h later (< 6h schedule): skipped
            r2 = pe.maybe_run_scheduled_port_exposure(
                dd, lambda: topo, notify_fn=_notify, now_epoch=time.time() + 3600, scanner_fn=lambda ip, ports: [443, 3389]
            )
            self.assertIsNone(r2)

            # 3) 7h later (>= 6h schedule) with newly open port 3389 -> drift + alert!
            r3 = pe.maybe_run_scheduled_port_exposure(
                dd, lambda: topo, notify_fn=_notify, now_epoch=time.time() + 7 * 3600, scanner_fn=lambda ip, ports: [443, 3389]
            )
            self.assertIsNotNone(r3)
            self.assertEqual(r3["drift_count"], 1)
            self.assertTrue(r3["alerted"])
            self.assertEqual(len(alerts), 1)
            self.assertEqual(alerts[0][0], "port_exposure_drift")
            self.assertIn("3389", alerts[0][3])

            # 4) Another 7h later with same drift -> deduplicated within 24h (no spam)
            r4 = pe.maybe_run_scheduled_port_exposure(
                dd, lambda: topo, notify_fn=_notify, now_epoch=time.time() + 14 * 3600, scanner_fn=lambda ip, ports: [443, 3389]
            )
            self.assertIsNotNone(r4)
            self.assertEqual(r4["drift_count"], 1)
            self.assertFalse(r4["alerted"])
            self.assertEqual(len(alerts), 1)

    def test_only_a_new_port_alerts_again(self):
        with tempfile.TemporaryDirectory() as td:
            dd, sent, works = pathlib.Path(td), [], [True]

            def notify(*a):
                self.assertTrue(pe._LOCK.acquire(timeout=1), "the lock was held while the alert went out")
                pe._LOCK.release()
                sent.append(a[3])
                return works[0]

            def run(**ports):
                rows = [{"ip": f"192.0.2.{n[1:]}", "label": n} for n in ("h1", "h2")]
                return pe.run_port_exposure_audit(dd, rows, scanner_fn=lambda ip, _: ports["h" + ip[-1]], notify_fn=notify)["alerted"]
            run(h1=[22], h2=[22])
            self.assertTrue(run(h1=[22, 23], h2=[22, 445]))
            for h1, h2 in (([22, 23], [22]), ([22, 23], [22, 445]), ([22], [22, 445])):
                self.assertFalse(run(h1=h1, h2=h2), "one that is closed or off for a while is not news")
            works[0] = False
            self.assertFalse(run(h1=[22, 23, 3389], h2=[22]))
            works[0] = True
            self.assertTrue(run(h1=[22, 23, 3389], h2=[22]), "an alert that nobody got is sent again")
            self.assertEqual(len(sent), 3)
            self.assertIn("3389", sent[-1])

    def test_accepted_ports_are_gone_from_the_last_check(self):
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            for ports in ([22], [22, 23]):
                pe.run_port_exposure_audit(dd, [{"ip": "192.0.2.1"}], scanner_fn=lambda ip, _, p=ports: p)
            self.assertEqual(pe.get_port_exposure_config(dd)["drift_count"], 1)
            pe.accept_port_exposure(dd, ["192.0.2.1"], "syn")
            cfg = pe.get_port_exposure_config(dd)
            self.assertEqual((cfg["drift_count"], cfg["results"][0]["unexpected_ports"]), (0, []))

    def test_a_failed_check_is_not_repeated_every_minute(self):
        stop, tries = threading.Event(), []
        mine, other = pathlib.Path("mine"), pathlib.Path("other")
        with mock.patch.object(pe, "maybe_run_scheduled_port_exposure", side_effect=lambda data_dir, *a, **k: tries.append(data_dir) or 1 / 0):
            # The scheduler of a server that another test started may still run in this process, so only its own tries count.
            threads = [pe.start_port_exposure_scheduler(d, stop, dict, poll_seconds=0.01) for d in (mine, other)]
            time.sleep(0.3)
            stop.set()
            for th in threads:
                th.join(5)
        self.assertEqual((tries.count(mine), tries.count(other)), (1, 1))


if __name__ == "__main__":
    unittest.main()
