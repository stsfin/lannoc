"""Syslog and SNMP trap rules: a message comes in over UDP on 127.0.0.1, and a ticket or a flow comes out."""
import _paths  # noqa: F401
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

import lannoc_flow_blocks
import lannoc_flow_engine as auto
import lannoc_tickets
import lannoc_snmp_trap_receiver as snmp
import lannoc_syslog_rules as rules
import lannoc_syslog_traps as traps
from lannoc_common import KeyedError

TOPO = {"nodes": [{"id": "sw", "label": "Synthetic switch", "ip": "127.0.0.1"}]}


def flow(fid, nodes, edges=()):
    return {"id": fid, "name": fid, "enabled": True, "nodes": nodes, "edges": [{"from": a, "to": b, "branch": "ok"} for a, b in edges]}


class RuleCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_rules_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        for store in (rules._LAST, rules._RUNS, rules._HITS, snmp._TRAP_FLOW_LAST):
            store.clear()

        self.addCleanup(self.wait_for_rules)  # before the folder goes: cleanups run last first

    def wait_for_rules(self):
        for th in threading.enumerate():
            if th.name.startswith("syslog-rule-"):
                th.join(10)

    def apply(self, saved, message, source="192.0.2.1"):
        return rules.apply_syslog_rules(self.d, saved, TOPO, {"source": source, "message": message, "severity": "err", "label": ""}, background=False)

    def tickets(self):
        return lannoc_tickets.list_tickets(self.d)["tickets"]


class SavedRuleTests(RuleCase):
    def test_bad_patterns_and_unknown_flows_are_refused(self):
        s = {}
        for pat in ("", "(", "x" * 161):
            with self.assertRaises(KeyedError) as cm:
                rules.save_syslog_rule(s, {"pattern": pat})
            self.assertEqual(cm.exception.refusal()["error_key"], "errRegex")
        with self.assertRaises(ValueError):
            rules.save_syslog_rule(s, {"pattern": "x", "action": "flow", "flowId": "gone"})
        self.assertEqual(s, {})

    def test_save_change_and_delete(self):
        s = {}
        r = rules.save_syslog_rule(s, {"name": "Links", "pattern": "UPDOWN"})[0]
        rules.save_syslog_rule(s, {**r, "enabled": False})
        self.assertEqual([(x["id"], x["enabled"]) for x in s["v50SyslogRules"]], [(r["id"], False)])
        self.assertEqual(self.apply(s, "LINK-3-UPDOWN"), [], "a rule that is off does nothing")
        self.assertEqual(rules.save_syslog_rule(s, {"deleteId": r["id"]}), [])

    def test_a_ticket_once_while_it_is_open(self):
        s = {}
        rid = rules.save_syslog_rule(s, {"name": "Links", "pattern": "updown"})[0]["id"]
        self.assertEqual(self.apply(s, "all well"), [])
        self.assertEqual(self.apply(s, "%LINK-3-UPDOWN: port 4"), [rid])
        self.assertEqual(self.apply(s, "%LINK-3-UPDOWN: port 4"), [], "the same sender within a minute")
        rules._LAST.clear()
        self.assertEqual(self.apply(s, "%LINK-3-UPDOWN: port 4"), [rid])
        t = self.tickets()
        self.assertEqual(len(t), 1)
        self.assertEqual((t[0]["priority"], "port 4" in t[0]["description"]), ("high", True))
        self.assertEqual(rules._HITS[rid]["count"], 3)

    def test_made_up_senders_cannot_start_a_rule_without_end(self):
        s = {"v41Flows": [flow("f", [{"id": "t", "type": "trigger_webhook", "cfg": {}}])]}
        rules.save_syslog_rule(s, {"pattern": "x", "action": "flow", "flowId": "f"})
        self.assertEqual(sum(len(self.apply(s, "x", f"192.0.2.{i}")) for i in range(1, 60)), 20)

    def test_a_flow_gets_the_message(self):
        s = {"v41Flows": [flow("f", [{"id": "n", "type": "notify_audio", "cfg": {"message": "{{node.ip}}: {{syslog.message}}"}}])]}
        rules.save_syslog_rule(s, {"pattern": "fan", "action": "flow", "flowId": "f"})
        self.addCleanup(lannoc_flow_blocks._FLOW_SOUNDS.clear)
        self.apply(s, "Fan 2 stopped")
        self.assertEqual(lannoc_flow_blocks.recent_flow_sounds()[0]["label"], "192.0.2.1: Fan 2 stopped")


class ReceiverTests(RuleCase):
    def test_a_udp_message_is_kept_and_opens_a_ticket(self):
        s = {}
        rules.save_syslog_rule(s, {"name": "Links", "pattern": "UPDOWN"})
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as a, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as b:
            a.bind(("127.0.0.1", 0)), b.bind(("127.0.0.1", 0))
            ports = a.getsockname()[1], b.getsockname()[1]
        self.addCleanup(traps.stop_syslog_trap_listeners)
        st = traps.start_syslog_trap_listeners(self.d, lambda: TOPO, *ports, settings_loader=lambda: s)
        self.assertTrue(st["running"], st)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as out:
            out.sendto(b"<187>LINK-3-UPDOWN: port 7 down", ("127.0.0.1", ports[0]))
        end = time.monotonic() + 8
        while not self.tickets() and time.monotonic() < end:
            time.sleep(0.05)
        self.assertEqual([t["title"] for t in self.tickets()], ["Links: Synthetic switch"])
        self.assertEqual(traps.get_syslog_trap_state(self.d)["events"][0]["severity"], "err")

    def test_it_starts_again_after_a_restart_only_if_it_was_on(self):
        self.assertFalse(traps.autostart_syslog_trap_listeners(self.d, dict, dict)["running"])
        self.assertFalse(traps._SYSLOG_STATE["running"])

    def test_a_trap_starts_the_trigger_it_matches_and_a_broken_flow_does_not_stop_the_next(self):
        trig = {"type": "trigger_snmp_trap"}
        good = flow("good", [{"id": "no", **trig, "cfg": {"oidPrefix": "1.9"}}, {"id": "yes", **trig, "cfg": {"oidPrefix": "1.3"}},
                             {"id": "a", "type": "notify_audio", "cfg": {"message": "wrong"}}, {"id": "b", "type": "notify_audio", "cfg": {"message": "{{node.label}}"}}],
                    [("no", "a"), ("yes", "b")])
        bad = flow("bad", [{"id": "t", **trig, "cfg": "not settings"}])
        s = {"v41Flows": [bad, good]}
        rules.save_syslog_rule(s, {"name": "Traps", "pattern": "linkDown"})
        lannoc_flow_blocks._FLOW_SOUNDS.clear()  # other test files run in the same process
        self.addCleanup(lannoc_flow_blocks._FLOW_SOUNDS.clear)
        ev = snmp.record_snmp_trap(self.d, "127.0.0.1", "1.3.6.1.6.3.1.1.5.3", "linkDown", saved=s, topology=TOPO)["trap"]
        self.assertEqual([x["flow_id"] for x in ev["triggered_flows"]], ["good"])
        self.assertTrue(ev["flow_error"])
        self.assertEqual([x["label"] for x in lannoc_flow_blocks.recent_flow_sounds()], ["Synthetic switch"])
        self.assertEqual(len(ev["rules"]), 1)


if __name__ == "__main__":
    unittest.main()
