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

    def test_no_synonym_collisions(self):
        seen: dict[str, str] = {}
        for canon, aliases in ask._SYNONYMS.items():
            for alias in set(aliases):
                self.assertNotIn(alias, seen, f"Synonym {alias!r} collides between {seen.get(alias)!r} and {canon!r}")
                seen[alias] = canon


if __name__ == "__main__":
    unittest.main()
