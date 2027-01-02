"""Live HTTP tests verifying all module switches close their API routes (403 moduleDisabled) when off."""
from __future__ import annotations

import _paths  # noqa: F401
import re
import unittest
from pathlib import Path

import z9_modules as mods
import serve_map as sm
from live_server import LiveServerCase


class TestModuleSwitchesCloseApi(LiveServerCase):
    def test_all_module_keys_are_enforced_in_router(self) -> None:
        self.assertEqual(sm.ENFORCED_MODULE_SWITCHES, frozenset(mods.MODULE_KEYS))

    def test_turning_switches_off_returns_403_and_on_restores_200(self) -> None:
        samples = [
            ("dns_zones", "/api/v87/dns/state"),
            ("portal", "/api/v60/portals"),
            ("services_view", "/api/v57/status-pages"),
            ("rmm", "/api/v56/rmm-agent/list"),
            ("psa_billing", "/api/v56/psa/summary"),
            ("flows", "/api/v41/flows"),
            ("passwords", "/api/passwords/folders"),
        ]
        # Turn all sampled switches off
        st_off, _ = self.call("POST", "/api/v56/modules/save", {
            "profile": "custom",
            "modules": {k: False for k, _ in samples},
        })
        self.assertEqual(st_off, 200)
        for mod_key, path in samples:
            st, body = self.call("GET", path)
            self.assertEqual(st, 403, f"Expected 403 for {mod_key} ({path}), got {st}: {body}")
            self.assertEqual(body.get("error_key"), "moduleDisabled")
            self.assertEqual(body.get("module"), mod_key)

        # Turn them all back on
        st_on, _ = self.call("POST", "/api/v56/modules/save", {
            "profile": "enterprise_msp",
        })
        self.assertEqual(st_on, 200)
        for mod_key, path in samples:
            st, body = self.call("GET", path)
            self.assertEqual(st, 200, f"Expected 200 after re-enabling {mod_key} ({path}), got {st}: {body}")

    def test_shared_features_stay_open_with_everything_off(self) -> None:
        """Used by cards outside the module: a confirmation is also needed for restores, the ticket list is on /mobile."""
        self.call("POST", "/api/v56/modules/save", {"modules": {k: False for k in mods.MODULE_KEYS}})
        try:
            for path in ("/api/v60/stepup/policy", "/api/v56/rmm-agent/step-up/methods", "/api/v53/warroom/plug-links", "/api/v48/ticketing/config",
                         "/api/v48/itglue/config", "/api/v49/cmdb/config", "/api/v57/tickets", "/api/v45/shutdown-seqs", "/api/v45/cable-book",
                         "/api/v61/green-energy/schedules", "/api/v56/maintenance-windows"):
                self.assertEqual(self.call("GET", path)[0], 200, path)
        finally:
            self.call("POST", "/api/v56/modules/save", {"profile": "enterprise_msp"})

    def test_smb_profile_keeps_the_war_room(self) -> None:
        self.call("POST", "/api/v56/modules/save", {"profile": "smb_it"})
        try:
            self.assertEqual(self.call("GET", "/api/v53/warroom")[0], 200)
        finally:
            self.call("POST", "/api/v56/modules/save", {"profile": "enterprise_msp"})

    def test_every_card_that_hides_exists(self) -> None:
        root = Path(__file__).resolve().parent.parent
        listed = re.search(r"const MODULE_CARDS = \{(.*?)\n  \};", (root / "modules/core/z9-modules.js").read_text(encoding="utf-8"), re.S)[1]
        self.assertLessEqual(set(re.findall(r"^    (\w+):", listed, re.M)), set(mods.MODULE_KEYS))
        pages = "".join(p.read_text(encoding="utf-8") for p in [root / "network-map.html", *(root / "modules").rglob("*.js")] if p.name != "z9-modules.js")
        for card in re.findall(r'"([\w-]+)"', listed):
            self.assertIn(f'"{card}"', pages)


if __name__ == "__main__":
    unittest.main()
