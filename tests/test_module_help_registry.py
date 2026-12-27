"""Tests for per-module context help registry (window.LanMapHelp) and Private CA help topic."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestModuleHelpRegistry(unittest.TestCase):
    def test_help_registry_api_and_queue_draining(self) -> None:
        code = (ROOT / "modules" / "core" / "z9-help.js").read_text(encoding="utf-8")
        for sym in ("window.LanMapHelp", "registerTopic:", "registerSettingsTopic:", "window.__LanMapHelpQueue", "MODULE_HELP_DETECTORS"):
            self.assertIn(sym, code)

    def test_private_ca_topic_registered_with_crl_and_key_backup_guidance(self) -> None:
        ext = (ROOT / "modules" / "security" / "z9-private-ca.js").read_text(encoding="utf-8")
        self.assertIn('registerTopic("private_ca"', ext)
        self.assertIn("v90HelpTPrivateCa", ext)
        self.assertIn("v90HelpPrivateCa1", ext)
        self.assertIn("v90HelpPrivateCa2", ext)
        self.assertIn("/api/v62/ca/crl.pem", ext)
        self.assertIn("root.key.pem", ext)

    def test_feature_modules_register_their_own_help_topics(self) -> None:
        central = (ROOT / "modules" / "core" / "z9-help.js").read_text(encoding="utf-8").split("const SETTINGS_TOPICS")[0]
        owned = [
            ("modules/rmm/z9-policy-folders.js", ("rmm_policies",)),
            ("modules/rmm/z9-psa-billing.js", ("rmm_psa",)),
            ("modules/rmm/z9-customer-portals.js", ("rmm_portal",)),
            ("modules/rmm/z9-custom-fields.js", ("rmm_fields",)),
            ("modules/integrations/z9-m365-edr.js", ("rmm_integrations",)),
            ("modules/rmm/z9-rmm-noc-pro.js", ("rmm_nocpro",)),
            ("modules/rmm/z9-fleet-maintenance.js", ("rmm_maint",)),
            ("modules/rmm/z9-patch-rings.js", ("rmm_rings",)),
            ("modules/security/z9-tls-radar.js", ("rmm_tls",)),
            ("modules/rmm/z9-container-fleet.js", ("rmm_containers",)),
            ("modules/automation/z9-wan-speedtest-tab.js", ("rmm_wan",)),
            ("modules/rmm/z9-rmm.js", ("rmm", "rmmep", "rmmprobe", "rmmdeploy", "rmmgroups", "rmmcustomers", "rmmalerts", "rmmrbac", "rmmapps", "rmmdeep", "rd", "term", "files")),
            ("modules/rmm/z9-endpoint-merge.js", ("rmmmerge",)),
            ("modules/rmm/z9-session-log.js", ("rmmsessions",)),
            ("modules/rmm/z9-ops-window.js", ("msp",)),
            ("modules/automation/z9-flow-builder.js", ("flows",)),
            ("modules/automation/z9-ssh-keys.js", ("vault",)),
            ("modules/automation/z9-remote-console.js", ("console",)),
            ("modules/automation/z9-ansible.js", ("ansible", "selfheal")),
            ("modules/automation/z9-noc-suite.js", ("nocsuite",)),
            ("modules/core/z9-guest-links.js", ("guest",)),
            ("modules/automation/z9-wake-schedules.js", ("wol",)),
            ("modules/map/z9-rack-designer.js", ("rack",)),
            ("modules/map/z9-services.js", ("services",)),
            ("modules/map/z9-campus-view.js", ("campus",)),
            ("modules/map/z9-print-studio.js", ("studio",)),
            ("modules/map/z9-guest-wifi.js", ("guestwifi",)),
            ("modules/map/z9-wallboard.js", ("wallboard",)),
            ("modules/iot/z9-hub-state.js", ("zigbee",)),
        ]
        for rel, keys in owned:
            code = (ROOT / rel).read_text(encoding="utf-8")
            for k in keys:
                self.assertIn(f'"{k}"', code, f"{rel} should register help topic {k}")
                self.assertNotIn(f"\n    {k}: [", central, f"{k} should not remain hardcoded in z9-help.js")


if __name__ == "__main__":
    unittest.main()
