"""The AI cards without and with a model (made-up answers): incident report, summary, explainer, the switches in Settings, the
import matcher and the map query. Nothing leaves the machine."""
import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_ai_reports
import lannoc_import_match
import lannoc_local_ai
import lannoc_map_query
import lannoc_executive_report as advisor
from lannoc_common import KeyedError

TOPO = {"nodes": [
    {"id": "sw", "label": "Core-SW1", "ips": ["10.95.0.2"], "mac": "02:00:00:00:00:01", "category": "switch", "online": True, "vlan": "20"},
    {"id": "ups", "label": "Rack UPS", "ips": ["10.95.0.3"], "category": "ups", "online": False},
    {"id": "nas", "label": "NAS", "ips": ["10.95.0.4", "10.95.0.5"], "category": "nas", "online": True},
    {"id": "cam", "label": "Porch camera", "category": "iot"},
], "links": [{"from": "sw", "to": "nas"}]}
NO_AI = mock.patch.object(lannoc_ai_reports, "_call_local_llm", return_value=("", "fallback_disabled"))
NO_AI_MAP = mock.patch.object(lannoc_map_query, "_call_local_llm", return_value=("", "fallback_disabled"))


class TempDir(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_ai_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)


class ReportTests(TempDir):
    def test_report_without_ai_states_only_what_is_known(self):
        events = [{"ts": "2030-01-01T10:00:00Z", "field": "status", "from": "online", "to": "offline"}]
        with NO_AI:
            r = lannoc_ai_reports.draft_ai_incident_report({}, TOPO, self.d, {"device": "core-sw1", "durationMin": 30}, events=events)
        text = r["markdown"].lower()
        for made_up in ("restored", "operational", "t+5", "automated recovery", "verified"):
            self.assertNotIn(made_up, text)
        self.assertIn("2030-01-01t10:00:00z: status online -> offline", text)
        self.assertIn("nas (10.95.0.4)", text)
        self.assertIn("[to fill in]", text)
        self.assertEqual((r["device"], r["ip"]), ("Core-SW1", "10.95.0.2"))

    def test_model_is_given_facts_and_told_not_to_invent(self):
        with mock.patch.object(lannoc_ai_reports, "_call_local_llm", return_value=("Syn text", "syn-model")) as ask:
            r = lannoc_ai_reports.draft_ai_incident_report({}, TOPO, self.d, {"device": "10.95.0.5", "notes": "Fan failed"})
        self.assertEqual((r["markdown"], r["source"], r["device"]), ("Syn text", "syn-model", "NAS"))
        self.assertIn("Do not make up", ask.call_args.args[1])
        self.assertIn("Fan failed", ask.call_args.args[2])

    def test_report_needs_a_device_and_a_sane_duration(self):
        with self.assertRaises(KeyedError):
            lannoc_ai_reports.draft_ai_incident_report({}, TOPO, self.d, {})
        with self.assertRaises(ValueError):
            lannoc_ai_reports.draft_ai_incident_report({}, TOPO, self.d, {"device": "sw", "durationMin": "many"})

    def test_summary_counts_unchecked_devices_apart(self):
        with NO_AI:
            r = lannoc_ai_reports.generate_ai_exec_summary({}, TOPO, self.d)
        self.assertEqual({k: r["counts"][k] for k in ("total", "online", "offline", "unknown", "offlineNames")},
                         {"total": 4, "online": 2, "offline": 1, "unknown": 1, "offlineNames": ["Rack UPS"]})

    def test_explainer_without_a_model_says_so(self):
        with NO_AI, self.assertRaises(KeyedError) as e:
            lannoc_ai_reports.ai_explain_diff_or_cve({}, "- old\n+ new")
        self.assertEqual(e.exception.key, "aiErrOff")
        with mock.patch.object(lannoc_ai_reports, "_call_local_llm", return_value=("Syn", "m")):
            self.assertEqual(lannoc_ai_reports.ai_explain_diff_or_cve({}, "+ new")["explanation"], "Syn")

    def test_report_switch(self):
        on = {"aiConfigured": True, "includeInExecReports": True, "enableFlowTriage": True, "model": "syn"}
        said = {"ok": True, "source": "syn", "narrative": "All <b>calm</b>", "counts": {}}
        with mock.patch.object(lannoc_ai_reports, "generate_ai_exec_summary", return_value=said) as ask:
            with mock.patch.object(lannoc_local_ai, "get_v51_ai_options", return_value={**on, "includeInExecReports": False}):
                self.assertEqual(advisor._ai_card({}, TOPO, self.d), "")
            ask.assert_not_called()
            with mock.patch.object(lannoc_local_ai, "get_v51_ai_options", return_value=on):
                html = advisor._ai_card({}, TOPO, self.d)
                advisor._ai_card({}, TOPO, self.d)
        self.assertIn("All &lt;b&gt;calm", html)
        self.assertEqual(ask.call_count, 1, "a report opened twice does not ask the model twice")


class ImportTests(unittest.TestCase):
    def match(self, text):
        return lannoc_import_match.ai_fuzzy_match_import({}, TOPO, text)

    def test_separators_and_mac_formats(self):
        for sep in ",;\t|":
            r = self.match(f"Host{sep}MAC\nzzzz{sep}02-00-00-00-00-01")
            self.assertEqual((r["columnMap"], r["matches"][0]["matchedNodeId"], r["matches"][0]["matchedBy"]), ({"Host": "name", "MAC": "mac"}, "sw", "mac"))

    def test_columns_are_matched_by_words(self):
        r = self.match("Name,Description,Snmp,Primary IP,SerialNo\nx,Shipping desk,v2,10.95.0.5/24,S1")
        self.assertEqual(r["columnMap"], {"Name": "name", "Primary IP": "ip", "SerialNo": "serial"})
        self.assertEqual((r["matches"][0]["matchedNodeId"], r["matches"][0]["matchedBy"]), ("nas", "ip"))

    def test_similar_name_no_match_and_long_lists(self):
        r = self.match("Host\nCore-SW\nQqqq")
        self.assertEqual([m["matchedNodeId"] for m in r["matches"]], ["sw", ""])
        r = self.match("Host\n" + "\n".join(f"h{i}" for i in range(60)))
        self.assertEqual((r["rowCount"], r["total"]), (50, 60))

    def test_json_and_bad_input(self):
        self.assertEqual(self.match('[{"hostname": "NAS"}]')["matches"][0]["matchedNodeId"], "nas")
        for bad in ("", "[1, 2]", "{oops", "Host"):
            with self.assertRaises(KeyedError, msg=bad):
                self.match(bad)


class MapQueryTests(unittest.TestCase):
    def test_queries(self):
        with NO_AI_MAP:
            for q, want in (("Show offline devices", {"ups"}), ("find all ups", {"ups"}), ("Find all switches", {"sw"}), ("10.95.0.5", {"nas"}),
                            ("Highlight VLAN 20", {"sw"}), ("show online devices", {"sw", "nas"}), ("offline switch", set()), ("näytä kytkimet", {"sw"}),
                            ("camera", {"cam"}), ("zzzz", set())):
                r = lannoc_map_query.ai_nl_map_query({}, TOPO, q)
                self.assertEqual(set(r["matchedIds"]), want, q)
                self.assertEqual((r["count"], r["total"]), (len(want), 4), q)
            r = lannoc_map_query.ai_nl_map_query({}, TOPO, "porch switch")
        self.assertEqual((set(r["matchedIds"]), r["partly"]), ({"sw", "cam"}, True))


if __name__ == "__main__":
    unittest.main()
