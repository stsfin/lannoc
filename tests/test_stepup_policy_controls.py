"""Tests for configurable Step-Up methods with anti-lockout guard."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import lannoc_stepup_policy as sp  # noqa: E402


class StepUpPolicyControlsTests(unittest.TestCase):
    def test_methods_and_anti_lockout_guard(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            p0 = sp.get_stepup_policy(d)["policy"]
            self.assertTrue(p0["allow_pin"] and p0["allow_sso"] and p0["allow_passkey"])

            # Disabling all methods must be refused
            bad = sp.save_stepup_policy(d, {"allow_pin": False, "allow_sso": False, "allow_passkey": False})
            self.assertFalse(bad["ok"])

            # Disabling the only configured method must be refused
            bad2 = sp.save_stepup_policy(
                d, {"allow_pin": False, "allow_sso": True, "allow_passkey": False},
                available_methods={"pin": True, "sso": False, "passkey": False},
            )
            self.assertFalse(bad2["ok"])

            # Valid update is stored
            ok = sp.save_stepup_policy(
                d,
                {"allow_pin": True, "allow_sso": False},
                available_methods={"pin": True, "sso": True, "passkey": False},
            )
            self.assertTrue(ok["ok"])
            self.assertFalse(ok["policy"]["allow_sso"])


if __name__ == "__main__":
    unittest.main()
