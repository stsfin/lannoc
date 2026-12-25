"""NetBrain: types for unknown devices from the rules, the sidecar and the local AI, and what looks wrong. Synthetic devices only."""
import _paths  # noqa: F401
import json
import unittest
from unittest import mock

import lannoc_probe_netbrain as p
from lannoc_common import NumberError


def analyse(nodes, saved=None, answer=None, **cfg):
    body = mock.MagicMock()
    body.__enter__.return_value.read.return_value = json.dumps(answer).encode()
    how = {"return_value": body} if answer is not None else {"side_effect": OSError("refused")}
    with mock.patch("urllib.request.urlopen", **how), mock.patch("lannoc_local_ai.open_url", **how):
        return p.run_netbrain_analysis({**(saved or {}), "v52NetBrain": cfg}, {"nodes": nodes})


def types(res):
    return {s["nodeId"]: s["suggestedCategory"] for s in res["suggestions"]}


class NetBrainTests(unittest.TestCase):
    def test_a_type_the_user_chose_stays(self):
        rand = {"macInfo": {"isRand": True}}
        self.assertEqual(types(analyse([{"id": "tv", "category": "media", **rand}, {"id": "phone", "category": "unknown", **rand}])), {"phone": "pc"})

    def test_words_count_only_as_words(self):
        res = types(analyse([
            {"id": "box", "label": "Things box", "vendor": "TP-Link"}, {"id": "sw", "label": "GS1920-24", "vendor": "Zyxel"},
            {"id": "tv", "label": "LG webOS"}, {"id": "algae", "label": "Algae tank"}, {"id": "ports", "ports": [{"port": 554}, "8554", None]}]))
        self.assertEqual(res, {"box": "ap", "sw": "switch", "tv": "media", "ports": "iot"})

    def test_what_looks_wrong(self):
        res = analyse([{"id": "off", "category": "pc", "online": False, "pingMs": 400}, {"id": "nas", "category": "server", "online": False, "critical": True},
                       {"id": "slow", "category": "pc", "online": True, "pingMs": 180}, {"id": "sw", "category": "switch", "swos": {"tempC": 80}}])
        self.assertEqual([(a["nodeId"], a["kind"], a["severity"], a["note"]["key"]) for a in res["anomalies"]],
                         [("nas", "availability", "crit", "nbOffline"), ("slow", "latency", "crit", "nbSlow"), ("sw", "thermal", "crit", "nbHeat")])

    def test_only_usable_answers_of_the_local_ai(self):
        ai = {"ai": {"enabled": True, "baseUrl": "http://127.0.0.1:1", "model": "syn-model"}}
        answer = {"message": {"content": json.dumps({"suggestions": [
            {"nodeId": "a", "suggestedCategory": "iot", "confidence": 52}, {"nodeId": "b", "suggestedCategory": "pc", "confidence": 90},
            {"nodeId": "c", "suggestedCategory": "server", "confidence": "high"}, {"nodeId": "d", "suggestedCategory": "Media", "confidence": 88, "reasons": ["plays"]},
            {"nodeId": "gone", "suggestedCategory": "iot", "confidence": 99}, {"nodeId": "e", "suggestedCategory": "toaster", "confidence": 99}, 7]})}}
        nodes = [{"id": x} for x in "acde"] + [{"id": "b", "category": "pc"}]
        res = analyse(nodes, ai, answer, minConfidence=80)
        self.assertEqual((types(res), res["engineNote"]["key"], res["suggestions"][0]["reasons"][0]["text"]), ({"d": "media"}, "nbEngineAi", "plays"))
        silent = analyse([{"id": "a", "vendor": "Espressif"}], ai)
        self.assertEqual((types(silent), silent["engineNote"]["key"], silent["engine"]), ({"a": "iot"}, "nbEngineSilent", "Built-in rules (syn-model does not answer)"))

    def test_sidecar(self):
        answer = {"ok": True, "engine": "sidecar-rules", "suggestions": [{"nodeId": "a", "suggestedCategory": "toaster", "confidence": 99}, {"nodeId": "b", "suggestedCategory": "ap", "confidence": 90}],
                  "anomalies": [{"nodeId": "b", "label": "b", "kind": "latency", "severity": "odd", "detail": "slow"}]}
        res = analyse([{"id": "a"}, {"id": "b"}], None, answer, sidecarUrl="http://127.0.0.1:1")
        self.assertEqual((types(res), res["engine"], res["anomalies"][0]["severity"]), ({"b": "ap"}, "sidecar-rules", "warn"))

    def test_least_confidence_is_a_number(self):
        with self.assertRaises(NumberError):
            p.save_netbrain_config({}, {"minConfidence": "abc"})
        self.assertEqual(p.get_netbrain_config({"v52NetBrain": {"minConfidence": "abc"}})["minConfidence"], 60)


if __name__ == "__main__":
    unittest.main()
