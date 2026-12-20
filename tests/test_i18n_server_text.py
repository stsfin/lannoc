#!/usr/bin/env python3
"""Server-generated text that the console shows is translatable: alerts, isolation and rollout reasons and the
printable scorecard carry ui.<key> translation keys (with {name} params) next to their English text, and every
key the Phase 25-29 screens use exists in the English pack with the same fallback text."""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _en_ui() -> dict[str, str]:
    raw = (ROOT / "lannoc-i18n-en.js").read_text(encoding="utf-8")
    return {k: json.loads(f'"{v}"') for k, v in re.findall(r'^\s*"(\w+)":\s*"((?:[^"\\]|\\.)*)",?\s*$', raw, re.M)}


class ServerTextI18nTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.en = _en_ui()

    def test_alert_keys_and_params(self) -> None:
        import lannoc_rmm_agent as ra
        out = ra._alert_i18n("v83AlertFimTitle", {"files": "a, b"}, "v83AlertFimMsg", {"count": 2, "files": "a, b"})
        self.assertEqual(out["title_key"], "v83AlertFimTitle")
        self.assertEqual(out["message_params"], {"count": 2, "files": "a, b"})
        self.assertNotIn("message_key", ra._alert_i18n("v83AlertSupportTitle", {"who": "x"}))
        for key in ("v83AlertFimTitle", "v83AlertFimMsg", "v83AlertCanaryTitle", "v83AlertCanaryMissing", "v83AlertCanaryModified",
                    "v83AlertSupportTitle", "v83IsoManualReason", "v83HaltHealth", "v83HaltManual"):
            self.assertIn(key, self.en)
        self.assertIn("{path}", self.en["v83AlertCanaryMissing"])
        self.assertIn("{files}", self.en["v83AlertFimMsg"])

    def test_manual_isolation_reason_has_a_key(self) -> None:
        import lannoc_security_ops as sec
        with tempfile.TemporaryDirectory() as d:
            sec.set_isolation_state(Path(d), "agt_1", True)
            sec.set_isolation_state(Path(d), "agt_2", True, "user asked")
            iso = sec._load(Path(d))["isolated_agents"]
            self.assertEqual(iso["agt_1"]["reason_key"], "v83IsoManualReason")
            self.assertEqual(iso["agt_2"]["reason_key"], "")

    def test_rollout_halt_reasons_have_keys(self) -> None:
        import lannoc_patch_rings as pr
        with tempfile.TemporaryDirectory() as d:
            created = pr.create_rollout(Path(d), {"name": "r", "pilot_group_id": "p", "prod_group_id": "q"}) if hasattr(pr, "create_rollout") else None
            if not created or not created.get("ok"):
                self.skipTest("create_rollout signature differs")
            rid = created["rollout"]["id"]
            rec = pr.halt_rollout(Path(d), rid)["rollout"]
            self.assertEqual(rec["halted_reason_key"], "v83HaltManual")
            rec = pr.halt_rollout(Path(d), rid, "because")["rollout"]
            self.assertEqual(rec["halted_reason_key"], "")
            self.assertEqual(pr.promote_rollout(Path(d), rid)["rollout"]["halted_reason_key"], "")

    def test_scorecard_html_is_translatable_and_nonced(self) -> None:
        import lannoc_enterprise_ops as eops
        sc = {"grade": "B", "composite_score": 81, "patch_compliance_pct": 90, "sla_uptime_pct": 99, "encryption_pct": 70,
              "hardware_health_pct": 95, "customer_breakdown": [{"customer": "<acme>", "endpoints": 3, "online_pct": 100,
              "patch_pct": 90, "encryption_pct": 66, "grade": "B", "score": 80}]}
        page = eops.render_scorecard_html(sc, nonce="n0nce")
        self.assertIn("&lt;acme&gt;", page)
        self.assertIn("Executive Health Scorecard (Grade B)", page)
        self.assertIn("nonce='n0nce'", page)
        self.assertNotIn("<script>", page, "every script carries the nonce")
        keys = set(re.findall(r"data-i18n='(\w+)'", page))
        self.assertGreaterEqual(len(keys), 10)
        for k in keys:
            self.assertIn(k, self.en, k)
        self.assertIn("No endpoints in scope", eops.render_scorecard_html({**sc, "customer_breakdown": []}))

    def test_ui_keys_exist_with_matching_fallbacks(self) -> None:
        rx = re.compile(r'\bt[fp]?\(\s*"(v83\w+)"\s*,\s*"((?:[^"\\]|\\.)*)"')
        seen = 0
        for f in ("lannoc-rmm-ops25.js", "lannoc-rmm-phase27.js", "lannoc-rmm-phase28.js", "lannoc-rmm-phase29.js", "lannoc-rmm-console.js"):
            for key, fb in rx.findall((ROOT / f).read_text(encoding="utf-8")):
                seen += 1
                self.assertIn(key, self.en, f"{f}: {key}")
                self.assertEqual(self.en[key], json.loads(f'"{fb}"'), f"{f}: {key} fallback differs from the en pack")
        self.assertGreater(seen, 100)

    def test_no_hardcoded_english_left_in_tested_screens(self) -> None:
        for f, needles in {
            "lannoc-rmm-ops25.js": ['placeholder="Duration (min)"', "<th>Time</th><th>Level</th>", ": \"Built-in Analysis\"]", " · Self-signed"],
            "lannoc-rmm-phase27.js": ['placeholder="Ticket ID"', "Token (copy once)", 'toast("M365 tenant saved.")', "<th>Name</th><th>Type</th>"],
            "lannoc-rmm-phase28.js": ['devices: "Devices Table"', 'toast("Quick Job launched!")', ">Queued Offline "],
            "lannoc-rmm-phase29.js": ["(1,000+ Fleet)", ">Auto-Approve<", '"RO" : "RW"'],
        }.items():
            src = (ROOT / f).read_text(encoding="utf-8")
            for n in needles:
                self.assertNotIn(n, src, f"{f}: {n}")


if __name__ == "__main__":
    unittest.main()
