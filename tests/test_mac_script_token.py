"""Shell scripts for Macs never hand the agent's token to curl as an argument, where every user of the Mac could read it.
The check with a real Mac and its curl is in .github/workflows/rust-check.yml."""
import _paths  # noqa: F401
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import z9_rmm_filevault
import z9_rmm_inventory
import z9_rmm_script_sdk as sdk
import z9_rmm_updates

ROOT = Path(__file__).resolve().parents[1]
BASH = r"C:\Program Files\Git\bin\bash.exe" if sys.platform == "win32" else shutil.which("bash")
TOKEN = "syn-token-7f3a"
# Stands in for curl: writes down its arguments, what it reads as its settings, and what it would send.
CURL = 'curl() { printf "%s\\n" "$@" > args; cat <&3 > settings; cat > sent; }\n'


class MacTokenTests(unittest.TestCase):
    def run_script(self, script):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "x.sh").write_text(script, encoding="utf-8", newline="\n")
            p = subprocess.run([BASH, "x.sh"], cwd=tmp, capture_output=True, text=True, timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)
            return [Path(tmp, n).read_text(encoding="utf-8") for n in ("args", "settings", "sent")]

    def check(self, args, settings, sent, body):
        self.assertNotIn(TOKEN, args)
        self.assertIn("/dev/fd/3", args.splitlines())
        self.assertEqual(settings.strip(), f'header = "Authorization: Bearer {TOKEN}"')
        self.assertEqual(sent, body)

    @unittest.skipUnless(BASH and Path(BASH).is_file(), "needs bash")
    def test_the_scans_and_the_script_helpers_hide_it(self):
        report = sdk._MAC_CFG_SH[sdk._MAC_CFG_SH.index("z9_report()"):]
        self.check(*self.run_script(f"{CURL}TOKEN={TOKEN}\nSERVER=https://z9.example.com\n{report}printf '{{\"a\":1}}' | z9_report\n"), '{"a":1}')
        i = sdk._SH_SDK_MAC.index("_lm_js()")
        helpers = f"_LM_TOK={TOKEN}\n_LM_SRV=https://z9.example.com/\n" + sdk._SH_SDK_MAC[i:]
        self.check(*self.run_script(f"{CURL}{helpers}rmm_log 'two words %s'\n"), '{"action":"log","message":"two words %s"}')
        self.check(*self.run_script(f"{CURL}{helpers}printf '{{}}' | _z9_cb\n"), "{}")

    def test_no_script_puts_a_token_in_an_argument(self):
        scripts = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "agent-rust" / "scripts").glob("*.sh")}
        scripts.update(filevault=z9_rmm_filevault._pickup_script(), inventory=z9_rmm_inventory._MACOS_INVENTORY_SH, updates=z9_rmm_updates._MACOS_SCAN_UPDATES_SCRIPT)
        for name, text in scripts.items():
            with self.subTest(name):
                if name == "macos-support-app.sh":  # builds an app on GitHub's Mac: it asks no server and has no token
                    self.assertIsNone(re.search(r"curl|token|https?://(?!www\.apple\.com/DTDs/)", text, re.I))
                    continue
                self.assertIn("/dev/fd/3", text)
                self.assertIsNone(re.search(r"-H\s+.Authorization", text))


if __name__ == "__main__":
    unittest.main()
