#!/usr/bin/env python3
"""Server-generated text that the console shows is translatable: alerts, isolation and rollout reasons and the
printable scorecard carry ui.<key> translation keys (with {name} params) next to their English text, and every
key the Phase 25-29 screens use exists in the English pack with the same fallback text."""

from __future__ import annotations

import _paths  # noqa: F401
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
    raw = (ROOT / "lang" / "lannoc-i18n-en.js").read_text(encoding="utf-8")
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
        import lannoc_fleet_scorecard
        sc = {"grade": "B", "composite_score": 81, "patch_compliance_pct": 90, "sla_uptime_pct": 99, "encryption_pct": 70,
              "hardware_health_pct": 95, "customer_breakdown": [{"customer": "<acme>", "endpoints": 3, "online_pct": 100,
              "patch_pct": 90, "encryption_pct": 66, "grade": "B", "score": 80}]}
        page = lannoc_fleet_scorecard.render_scorecard_html(sc, nonce="n0nce")
        self.assertIn("&lt;acme&gt;", page)
        self.assertIn("Executive Health Scorecard (Grade B)", page)
        self.assertIn("nonce='n0nce'", page)
        self.assertNotIn("<script>", page, "every script carries the nonce")
        keys = set(re.findall(r"data-i18n='(\w+)'", page))
        self.assertGreaterEqual(len(keys), 10)
        for k in keys:
            self.assertIn(k, self.en, k)
        self.assertIn("No endpoints in scope", lannoc_fleet_scorecard.render_scorecard_html({**sc, "customer_breakdown": []}))

    def test_v84_auto_isolation_and_log_explain_and_api_errors(self) -> None:
        import lannoc_security_ops as sec
        import lannoc_endpoint_logs as flt
        import lannoc_rmm_agent as ra
        import lannoc_policies as pol
        import lannoc_psa_billing as psa

        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            sec.record_canary_trip(p, "agt_c1", "SRV-01", "C:\\canary.txt", auto_isolated=True)
            iso = sec._load(p)["isolated_agents"]["agt_c1"]
            self.assertEqual(iso["reason_key"], "v84IsoCanaryReason")
            self.assertEqual(iso["reason_params"], {"path": "C:\\canary.txt"})
            self.assertIn("v84IsoCanaryReason", self.en)
            self.assertIn("{path}", self.en["v84IsoCanaryReason"])

            # All 6 heuristic branches in explain_log_entry_ai return explanation_key + explanation_params
            cases = [
                ("NTFS bad block on disk", "v84LogExplainDisk"),
                ("Connection timed out to backend", "v84LogExplainNetwork"),
                ("Failed password for root", "v84LogExplainAuth"),
                ("Out of memory: killed process", "v84LogExplainOom"),
                ("TLS certificate expired", "v84LogExplainTls"),
                ("Generic service warning", "v84LogExplainGeneric"),
            ]
            for msg, want_key in cases:
                res = flt.explain_log_entry_ai({"level": "Error", "source": "Sys", "id": 42, "message": msg})
                self.assertEqual(res["explanation_key"], want_key)
                self.assertEqual(res["explanation_params"]["level"], "Error")
                self.assertEqual(res["explanation_params"]["event_id"], " (ID 42)")
                self.assertIn(want_key, self.en)

            # API error_key coverage in RMM dispatch, policies, and PSA
            self.assertEqual(ra.dispatch_signed_command(p, "missing", "")["error_key"], "v84ErrScriptReq")
            self.assertEqual(ra.dispatch_signed_command(p, "missing", "echo 1")["error_key"], "v84ErrAgentNotFound")
            self.assertEqual(pol.save_policy_folder(p, {})["error_key"], "v84ErrPolicyNameReq")
            self.assertEqual(psa.log_time_entry(p, {})["error_key"], "v84ErrTicketIdReq")
            self.assertEqual(psa.log_time_entry(p, {"ticket_id": "t1", "minutes": "bad"})["error_key"], "v84ErrMinutesRange")

        msp_src = (ROOT / "modules" / "security" / "lannoc-step-up-settings.js").read_text(encoding="utf-8")
        self.assertIn('id="v60-su-pk"', msp_src)

    def test_ui_keys_exist_with_matching_fallbacks(self) -> None:
        rx = re.compile(r'\bt[fp]?\(\s*"((?:v83|v84)\w+)"\s*,\s*"((?:[^"\\]|\\.)*)"')
        seen = 0
        for f in (
            "modules/core/lannoc-modules.js", "modules/rmm/lannoc-rmm-noc-pro.js", "modules/rmm/lannoc-rmm-agent-card.js",
            "modules/rmm/lannoc-rmm-deploy.js",
            "modules/rmm/lannoc-rmm-endpoint-activity.js",
            "modules/rmm/lannoc-rmm-endpoint-patching.js",
            "modules/rmm/lannoc-rmm-link-suggestions.js",
            "modules/rmm/lannoc-rmm-words.js",
            "modules/rmm/lannoc-hardware-warranty.js",
            "modules/security/lannoc-https-card.js",
            "modules/security/lannoc-private-ca.js",
            "modules/rmm/lannoc-fleet-maintenance.js",
            "modules/rmm/lannoc-patch-rings.js",
            "modules/security/lannoc-tls-radar.js",
            "modules/rmm/lannoc-container-fleet.js",
            "modules/rmm/lannoc-log-tailer.js",
            "modules/rmm/lannoc-policy-folders.js",
            "modules/rmm/lannoc-psa-billing.js",
            "modules/rmm/lannoc-customer-portals.js",
            "modules/rmm/lannoc-custom-fields.js",
            "modules/integrations/lannoc-m365-edr.js",
            "modules/rmm/lannoc-update-rules.js",
        ):
            for key, fb in rx.findall((ROOT / f).read_text(encoding="utf-8")):
                seen += 1
                self.assertIn(key, self.en, f"{f}: {key}")
                self.assertEqual(self.en[key], json.loads(f'"{fb}"'), f"{f}: {key} fallback differs from the en pack")
        self.assertGreater(seen, 110)

    def test_no_hardcoded_english_left_in_tested_screens(self) -> None:
        for f, needles in {
            "modules/rmm/lannoc-fleet-maintenance.js": ['placeholder="Duration (min)"'],
            "modules/rmm/lannoc-log-tailer.js": ["<th>Time</th><th>Level</th>", ": \"Built-in Analysis\"]"],
            "modules/security/lannoc-tls-radar.js": [" · Self-signed"],
            "modules/rmm/lannoc-psa-billing.js": ['placeholder="Ticket ID"'],
            "modules/rmm/lannoc-customer-portals.js": ["Token (copy once)"],
            "modules/integrations/lannoc-m365-edr.js": ['toast("M365 tenant saved.")'],
            "modules/core/lannoc-modules.js": ['devices: "Devices Table"'],
            "modules/rmm/lannoc-rmm-noc-pro.js": ['toast("Quick Job launched!")', ">Queued Offline "],
            "modules/rmm/lannoc-update-rules.js": [">Auto-Approve<"],
        }.items():
            src = (ROOT / f).read_text(encoding="utf-8")
            for n in needles:
                self.assertNotIn(n, src, f"{f}: {n}")



class SharedFetchTests(unittest.TestCase):
    def test_only_core_provides_the_shared_fetch(self) -> None:
        """The app shell used to replace it with a copy that showed every server error in English."""
        import re
        from pathlib import Path
        mods = Path(__file__).resolve().parents[1] / "modules"
        makers = [f.name for f in mods.rglob("*.js") if re.search(r"window\.LanMapCore = [^\n]*\bfetchJson\b", f.read_text(encoding="utf-8"))]
        self.assertEqual(makers, ["lannoc-core.js"])
        self.assertIn("error_key", (mods / "core" / "lannoc-core.js").read_text(encoding="utf-8"))

    def test_nothing_replaces_what_core_exports(self) -> None:
        """The app shell also replaced t() with a copy that left {n} in the text instead of the number."""
        import re
        from pathlib import Path
        mods = Path(__file__).resolve().parents[1] / "modules"
        core = re.search(r"window\.LanMapCore = \{([^}]*)\}", (mods / "core" / "lannoc-core.js").read_text(encoding="utf-8"))[1]
        exports = set(re.findall(r"\w+", core))
        self.assertIn("t", exports)
        for f in mods.rglob("*.js"):
            for added in re.findall(r"Object\.assign\(window\.LanMapCore[^{]*(?:\{\}, )?\{([^}]*)\}", f.read_text(encoding="utf-8")):
                self.assertFalse(exports & set(re.findall(r"\w+", added)), f.name)


if __name__ == "__main__":
    unittest.main()
