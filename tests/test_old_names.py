"""No new name may start with the old lannoc or lanmap (docs/RENAME-PLAN.md), and the script that renames them."""
import _paths  # noqa: F401
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import rename_names as rn


class OldNamesTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git") and (ROOT / ".git").exists(), "needs the Git checkout")
    def test_no_new_old_name(self) -> None:
        known = {n for n in rn.LIST_PATH.read_text(encoding="utf-8").splitlines() if n and not n.startswith("#")}
        new = {n: f for n, f in rn.old_names().items() if n not in known and rn.reason(n) not in rn.STILL_GROWING}
        self.assertEqual(new, {}, "Name new things z9_... or z9-... If an old name has to stay, run: py -3 scripts/rename_names.py --list")

    def test_only_whole_names_of_the_list_change(self) -> None:
        names = {"lannoc_modules", "test_lannoc_modules"}
        text = ("import lannoc_modules as m\nmock.patch('lannoc_modules.x')\nlannoc_modules.py lannoc_modules.json lannoc_modules_extra "
                "my_lannoc_modules lannoc_other test_lannoc_modules lannoc-agent.service")
        self.assertEqual(rn.change("python", text, names),
                         "import z9_modules as m\nmock.patch('z9_modules.x')\nz9_modules.py lannoc_modules.json lannoc_modules_extra "
                         "my_lannoc_modules lannoc_other test_z9_modules lannoc-agent.service")

    def test_page_files_and_their_patterns(self) -> None:
        text = "/modules/core/lannoc-core.js 'lannoc-i18n-' + l + '.js' lannoc-core lannoc-other.js lannoc-agent.py glob('lannoc-*.*')"
        self.assertEqual(rn.change("page", text, {"lannoc-core.js"}),
                         "/modules/core/z9-core.js 'z9-i18n-' + l + '.js' lannoc-core lannoc-other.js lannoc-agent.py glob('z9-*.*')")

    def test_names_built_from_parts(self) -> None:
        self.assertEqual(rn.change("python", 'glob("lannoc_rmm_*.py") f"lannoc_dns_{n}.py" lannoc_*.deb', set()), 'glob("z9_rmm_*.py") f"z9_dns_{n}.py" lannoc_*.deb')
        self.assertEqual(rn.change("page", 'glob("lannoc-rmm-*.js") lannoc-*.rpm', set()), 'glob("z9-rmm-*.js") lannoc-*.rpm')

    def test_history_keeps_its_words_but_its_links_follow(self) -> None:
        self.assertEqual(rn.change("python", "`lannoc_modules.py` in [the file](../modules/core/lannoc_modules.py)", {"lannoc_modules"}, history=True),
                         "`lannoc_modules.py` in [the file](../modules/core/z9_modules.py)")

    def test_the_agents_keep_their_files(self) -> None:
        for path in rn.AGENT_FILES:
            self.assertTrue((ROOT / path).is_file(), path)
            self.assertFalse(any(p.fullmatch(path) for p in rn.FILES.values()), path)


if __name__ == "__main__":
    unittest.main()
