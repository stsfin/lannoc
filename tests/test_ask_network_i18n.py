"""Tests for multilingual Ask My Network keyword search (Finnish, German, French, Spanish, Japanese, English)."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "map", "rmm"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lannoc_ask_network as ask  # noqa: E402


class TestAskMyNetworkMultilingual(unittest.TestCase):
    def test_finnish_german_french_spanish_and_japanese_queries(self):
        topo = {
            "nodes": [
                {"id": "sw1", "label": "Core Switch", "category": "switch", "online": False},
                {"id": "sw2", "label": "Office Switch", "category": "switch", "online": True},
                {"id": "rt1", "label": "Main Router", "category": "router", "online": True},
                {"id": "pr1", "label": "HP Printer", "category": "printer", "online": False},
            ]
        }
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            # Finnish: "näytä kytkimet poissa" -> offline switches
            r_fi = ask.ask_my_network(dd, topo, "näytä kytkimet poissa")
            self.assertEqual([n["id"] for n in r_fi["matched_nodes"]], ["sw1"])
            self.assertEqual(r_fi["parser_mode"], "heuristic_multilingual")

            # German: "zeige alle Drucker ausgefallen" -> offline printers
            r_de = ask.ask_my_network(dd, topo, "zeige alle Drucker ausgefallen")
            self.assertEqual([n["id"] for n in r_de["matched_nodes"]], ["pr1"])

            # French: "affiche routeurs en ligne" -> online routers
            r_fr = ask.ask_my_network(dd, topo, "affiche routeurs en ligne")
            self.assertEqual([n["id"] for n in r_fr["matched_nodes"]], ["rt1"])

            # Spanish: "muestra dispositivos sin conexión" -> offline devices
            r_es = ask.ask_my_network(dd, topo, "muestra dispositivos sin conexión")
            self.assertEqual({n["id"] for n in r_es["matched_nodes"]}, {"sw1", "pr1"})

            # Japanese: "スイッチ オフライン" -> offline switches
            r_ja = ask.ask_my_network(dd, topo, "スイッチ オフライン")
            self.assertEqual([n["id"] for n in r_ja["matched_nodes"]], ["sw1"])

    def test_the_words_that_each_page_names_are_understood(self):
        import json
        import re
        from unittest import mock
        nodes = [{"id": f"{kind}{i}", "label": f"x{i}", "category": kind, "online": bool(i)}
                 for kind in ("switch", "router", "server", "printer") for i in (0, 1)]
        agents = {"agents": {"plain": {"hostname": "pc1"}, "safe": {"hostname": "pc2"}}}
        state = {"plain": {"online": True, "pending_updates": 9, "bitlocker_active": False, "av_active": False},
                 "safe": {"online": True, "pending_updates": 2, "bitlocker_active": True, "av_active": True}}
        packs = sorted((ROOT / "lang").glob("lannoc-i18n-*.js"))
        self.assertEqual(len(packs), 31)
        with mock.patch.object(ask, "_load_agents", return_value=agents), \
                mock.patch.object(ask, "last_check_in", side_effect=lambda a: state["plain" if a["hostname"] == "pc1" else "safe"]):
            def found(q):
                r = ask.ask_my_network(ROOT, {"nodes": nodes}, q)
                return [n["id"] for n in r["matched_nodes"]] + [x["agent_id"] for x in r["matched_agents"]]
            for pack in packs:
                text = json.loads('"' + re.search(r'v60AskLangNotice"?: "(.*?)",?$', pack.read_text(encoding="utf-8"), re.M)[1] + '"')
                named = text.split(":", 1)[1].split(", ")
                off, kinds, (bitlocker, antivirus) = named[0].strip(), named[1:5], named[8:10]
                updates = re.match(r">5 (?:mises à jour|[^\s、]+)", named[10])[0]
                with self.subTest(pack=pack.name):
                    self.assertEqual(found(off), ["switch0", "router0", "server0", "printer0"])
                    for word, kind in zip(kinds, ("switch", "router", "server", "printer")):
                        self.assertEqual(found(f"{off} {word}"), [f"{kind}0"], word)
                    for q in (bitlocker, antivirus, updates):
                        self.assertEqual(found(q), ["plain"], q)
            for q, want in {"av off": ["plain"], "av on": ["safe"], "bitlocker on av off": [], "bitlocker on av on": ["safe"], "bitlocker on pois päältä": ["plain"],
                            "BitLocker är av": ["plain"], "Virenschutz ist aus": ["plain"], "オフラインのスイッチ": ["switch0"], "スイッチ、オフライン": ["switch0"], "nicht erreichbar": ["switch0", "router0", "server0", "printer0"],
                            "> 5 critical patches": ["plain"], "> 1 updates": ["plain", "safe"]}.items():
                self.assertEqual(found(q), want, q)

    def test_a_device_named_with_the_word_itself_is_found(self):
        topo = {"nodes": [{"id": "a", "label": "Kytkin 2", "category": "iot", "online": True}, {"id": "b", "label": "Core", "category": "switch", "online": True}]}
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual([n["id"] for n in ask.ask_my_network(pathlib.Path(td), topo, "kytkin")["matched_nodes"]], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
