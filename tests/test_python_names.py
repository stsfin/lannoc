"""Every name that a Python file uses is defined or imported in it. GitHub checks the same with pyflakes; this needs nothing installed."""
import builtins
import symtable
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KNOWN = {*dir(builtins), "__file__", "__path__", "WindowsError"}


def unknown_names(source: str, name: str) -> set[str]:
    top = symtable.symtable(source, name, "exec")
    used, made, todo = set(), {s.get_name() for s in top.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()}, [top]
    while todo:
        table = todo.pop()
        todo += table.get_children()
        for s in table.get_symbols():
            if s.is_global() or table is top:
                used |= {s.get_name()} if s.is_referenced() else set()
                made |= {s.get_name()} if s.is_declared_global() and s.is_assigned() else set()
    return used - made - KNOWN


class TestPythonNames(unittest.TestCase):
    def test_no_unknown_names(self):
        bad = {}
        for path in [ROOT / "serve_map.py", *ROOT.glob("modules/*/*.py"), *ROOT.glob("packaging/windows/*.py"), *ROOT.glob("tests/*.py")]:
            source = path.read_text("utf-8")
            if "import *" not in source and (names := unknown_names(source, path.name)):
                bad[path.name] = sorted(names)
        self.assertEqual(bad, {})

    def test_it_finds_one(self):
        self.assertEqual(unknown_names("import os\ndef f(a):\n    try:\n        return os.sep + a\n    except Missing:\n        return b\n", "x"), {"Missing", "b"})


if __name__ == "__main__":
    unittest.main()
