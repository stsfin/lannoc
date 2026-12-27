"""Plugins: loading, errors, switching off, and the old module names a plugin may still use."""
import _paths  # noqa: F401
import sys
import tempfile
import unittest
from pathlib import Path

import z9_common
import z9_plugins as pl

OLD = """import lannoc_common
from lannoc_common import read_json
import lannoc_common as again

def poll(ctx):
    return {"module": lannoc_common.__name__, "same": again is lannoc_common, "read": read_json.__name__}
"""


class PluginTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        (self.d / "plugins").mkdir()
        self.addCleanup(self.forget)

    def forget(self) -> None:
        pl._loaded_plugins.clear()
        pl._plugin_modules.clear()
        sys.modules.pop("lannoc_common", None)
        if pl._old_names in sys.meta_path:
            sys.meta_path.remove(pl._old_names)

    def write(self, name: str, text: str) -> None:
        (self.d / "plugins" / name).write_text(text, encoding="utf-8")

    def load(self) -> dict:
        return {p["id"]: p for p in pl.reload_plugins(self.d)["plugins"]}

    def test_an_old_module_name_leads_to_the_module_of_today(self) -> None:
        spec = z9_common.__spec__
        self.write("old.py", OLD)
        self.assertEqual(self.load()["old"]["error"], "")
        self.assertEqual(pl.run_plugin_action(self.d, "old")["result"], {"module": "z9_common", "same": True, "read": "read_json"})
        self.assertIs(sys.modules["lannoc_common"], z9_common)
        self.assertIs(z9_common.__spec__, spec)

    def test_a_name_that_never_was_stays_an_error_and_stops_nobody(self) -> None:
        self.write("bad.py", "import lannoc_never_was\n")
        self.write("good.py", "def poll(ctx):\n    return 1\n")
        got = self.load()
        self.assertIn("lannoc_never_was", got["bad"]["error"])
        self.assertTrue(got["good"]["loaded"])

    def test_without_plugins_an_old_name_is_not_known(self) -> None:
        self.load()
        with self.assertRaises(ImportError):
            __import__("lannoc_common")

    def test_a_plugin_that_is_switched_off_does_not_run(self) -> None:
        self.write("one.py", "def poll(ctx):\n    return 1\n")
        self.load()
        pl.toggle_plugin(self.d, "one", False)
        self.assertFalse(pl.run_plugin_action(self.d, "one")["ok"])
        pl.toggle_plugin(self.d, "one", True)
        self.assertEqual(pl.run_plugin_action(self.d, "one")["result"], 1)


if __name__ == "__main__":
    unittest.main()
