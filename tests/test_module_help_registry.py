"""Tests for per-module context help registry (window.LanMapHelp) and Private CA help topic."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestModuleHelpRegistry(unittest.TestCase):
    def test_help_registry_api_and_queue_draining(self) -> None:
        code = (ROOT / "modules" / "core" / "lannoc-help.js").read_text(encoding="utf-8")
        for sym in ("window.LanMapHelp", "registerTopic:", "registerSettingsTopic:", "window.__LanMapHelpQueue", "MODULE_HELP_DETECTORS"):
            self.assertIn(sym, code)

    def test_private_ca_topic_registered_with_crl_and_key_backup_guidance(self) -> None:
        ext = (ROOT / "modules" / "security" / "lannoc-private-ca.js").read_text(encoding="utf-8")
        self.assertIn('registerTopic("private_ca"', ext)
        self.assertIn("v90HelpTPrivateCa", ext)
        self.assertIn("v90HelpPrivateCa1", ext)
        self.assertIn("v90HelpPrivateCa2", ext)
        self.assertIn("/api/v62/ca/crl.pem", ext)
        self.assertIn("root.key.pem", ext)

    def test_feature_modules_register_their_own_help_topics(self) -> None:
        central = (ROOT / "modules" / "core" / "lannoc-help.js").read_text(encoding="utf-8").split("const SETTINGS_TOPICS")[0]
        owned = [
            ("modules/rmm/lannoc-policy-folders.js", ("rmm_policies",)),
            ("modules/rmm/lannoc-psa-billing.js", ("rmm_psa",)),
            ("modules/rmm/lannoc-customer-portals.js", ("rmm_portal",)),
            ("modules/rmm/lannoc-custom-fields.js", ("rmm_fields",)),
            ("modules/integrations/lannoc-m365-edr.js", ("rmm_integrations",)),
            ("modules/rmm/lannoc-rmm-noc-pro.js", ("rmm_nocpro",)),
            ("modules/rmm/lannoc-fleet-maintenance.js", ("rmm_maint",)),
            ("modules/rmm/lannoc-patch-rings.js", ("rmm_rings",)),
            ("modules/security/lannoc-tls-radar.js", ("rmm_tls",)),
            ("modules/rmm/lannoc-container-fleet.js", ("rmm_containers",)),
            ("modules/automation/lannoc-wan-speedtest-tab.js", ("rmm_wan",)),
            ("modules/rmm/lannoc-rmm.js", ("rmm", "rmmep", "rmmprobe", "rmmdeploy", "rmmgroups", "rmmcustomers", "rmmalerts", "rmmrbac", "rmmapps", "rmmdeep", "rd", "term", "files")),
            ("modules/rmm/lannoc-endpoint-merge.js", ("rmmmerge",)),
            ("modules/rmm/lannoc-session-log.js", ("rmmsessions",)),
            ("modules/rmm/lannoc-ops-window.js", ("msp",)),
            ("modules/automation/lannoc-flow-builder.js", ("flows",)),
            ("modules/automation/lannoc-ssh-keys.js", ("vault",)),
            ("modules/automation/lannoc-remote-console.js", ("console",)),
            ("modules/automation/lannoc-ansible.js", ("ansible", "selfheal")),
            ("modules/automation/lannoc-noc-suite.js", ("nocsuite",)),
            ("modules/core/lannoc-guest-links.js", ("guest",)),
            ("modules/automation/lannoc-wake-schedules.js", ("wol",)),
            ("modules/map/lannoc-rack-designer.js", ("rack",)),
            ("modules/map/lannoc-services.js", ("services",)),
            ("modules/map/lannoc-campus-view.js", ("campus",)),
            ("modules/map/lannoc-print-studio.js", ("studio",)),
            ("modules/map/lannoc-guest-wifi.js", ("guestwifi",)),
            ("modules/map/lannoc-wallboard.js", ("wallboard",)),
            ("modules/iot/lannoc-hub-state.js", ("zigbee",)),
        ]
        for rel, keys in owned:
            code = (ROOT / rel).read_text(encoding="utf-8")
            for k in keys:
                self.assertIn(f'"{k}"', code, f"{rel} should register help topic {k}")
                self.assertNotIn(f"\n    {k}: [", central, f"{k} should not remain hardcoded in lannoc-help.js")


if __name__ == "__main__":
    unittest.main()
