"""Live HTTP tests verifying all module switches close their API routes (403 moduleDisabled) when off."""
from __future__ import annotations

import _paths  # noqa: F401
import unittest

import lannoc_modules as mods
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
            ("rmm", "/api/v60/stepup/policy"),
            ("psa_billing", "/api/v53/warroom/plug-links"),
            ("flows", "/api/v41/flows"),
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


if __name__ == "__main__":
    unittest.main()
