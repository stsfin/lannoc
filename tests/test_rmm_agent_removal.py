"""The clean-up scripts that remove an agent from Linux and macOS, and the installer of the Python agent."""
import re
import unittest
from pathlib import Path

import _paths  # noqa: F401
from _rust_src import find_rust_file_containing
import z9_rmm_agent as R

ROOT = Path(__file__).resolve().parent.parent
PY_AGENT = (ROOT / "modules/rmm/lannoc-rmm-agent.py").read_text(encoding="utf-8")
NATIVE = find_rust_file_containing("const UNIX_SELF_UNINSTALL_SH: &str =", ROOT)


def _python_agent_script() -> str:
    body = re.search(r"^UNINSTALL_SH = \((.*?)^\)", PY_AGENT, re.S | re.M)[1]
    return "".join(re.findall(r'^    "(.*)"$', body, re.M))


class AgentRemovalTests(unittest.TestCase):
    def test_the_script_does_not_stop_itself(self) -> None:
        """pkill -f looks at whole command lines, and the script stands in its own."""
        for script in (_python_agent_script(), R._LINUX_UNINSTALL_SCRIPT, NATIVE, R.generate_linux_python_installer_sh("http://192.0.2.1", "t")):
            found = re.findall(r"""pkill -f (['"])(.*?)\1""", script)
            self.assertTrue(found)
            for _, pattern in found:
                self.assertRegex("python3 /usr/local/bin/lannoc-agent.py run --config x", pattern)
                self.assertNotRegex(script, pattern)

    def test_the_files_go_before_the_service_stops(self) -> None:
        for script in (_python_agent_script(), R._LINUX_UNINSTALL_SCRIPT):
            self.assertLess(script.rindex("rm -rf /etc/lannoc-"), script.index("pkill -f"))
            self.assertLess(script.index("pkill -f"), script.rindex("systemctl stop"))
            self.assertNotIn("disable --now", script)

    def test_native_agent_and_server_use_the_same_script(self) -> None:
        native = re.search(r'const UNIX_SELF_UNINSTALL_SH: &str = r#"(.*?)"#;', NATIVE, re.S)[1]
        self.assertEqual(native.replace("\r\n", "\n"), R._LINUX_UNINSTALL_SCRIPT)

    def test_without_cron_the_agent_still_starts(self) -> None:
        tail = R.generate_linux_python_installer_sh("http://192.0.2.1", "t").rsplit("\nelse\n", 2)[1]
        self.assertLess(tail.index("nohup $RUN"), tail.index("crontab -"))
        self.assertIn("if (crontab", tail)


if __name__ == "__main__":
    unittest.main()
