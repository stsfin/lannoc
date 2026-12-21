"""Safety net for moving code between files (docs/MODULE-SPLIT-PLAN.md, step 0).

- Routes: every route the server answered when the snapshot was taken is still answered,
  whether by the legacy if-chain in serve_map.py or by a feature's ROUTES table.
- Assets: every script and stylesheet the web pages load exists and is served.
- Imports: every import of a project module resolves, including imports inside functions,
  which normal test runs never execute.
"""
import _paths  # noqa: F401

import ast
import importlib
import re
import sys
import unittest
from pathlib import Path

import route_inventory

ROOT = Path(__file__).resolve().parent.parent
PAGES = ("network-map.html", "mobile.html", "setup.html")
# Served by serve_map.py from user data, never a file in the repository.
GENERATED_ASSETS = {"topology-data.js"}

# Optional third-party packages, imported only when the matching feature is used.
OPTIONAL_PACKAGES = {"paramiko", "pymssql", "pyodbc"}

# Lazy imports that were already broken when this test was written (2026-12-21). Each fails quietly
# inside a try/except today. Remove a line when it is fixed; the test fails if a listed one starts working
# or a new one breaks.
KNOWN_BROKEN_IMPORTS = {
    ("modules/automation/lannoc_automation.py", "lannoc_visibility", "resolve_secret"),
    ("modules/map/lannoc_visibility.py", "lannoc_visibility", "resolve_secret"),
    ("modules/rmm/lannoc_msp.py", "lannoc_visibility", "resolve_secret"),
    ("modules/map/lannoc_telemetry.py", "lannoc_visibility", "add_change_request"),
    ("modules/map/lannoc_visibility.py", "lannoc_visibility", "query_ollama_copilot"),
    ("modules/map/lannoc_visibility.py", "lannoc_automation", "run_remote_console"),
}


class TestRouteInventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.snapshot = route_inventory.read_snapshot()
        cls.legacy = route_inventory.legacy_routes()
        cls.routed = route_inventory.router_routes()

    def test_no_route_lost(self) -> None:
        lost = sorted(self.snapshot - (self.legacy | self.routed))
        self.assertEqual(lost, [], "These routes are no longer answered. If that is on purpose, run "
                                   "`py -3 tests/route_inventory.py --update`.")

    def test_no_unrecorded_route(self) -> None:
        new = sorted((self.legacy | self.routed) - self.snapshot)
        self.assertEqual(new, [], "New routes: record them with `py -3 tests/route_inventory.py --update`.")

    def test_moved_routes_left_the_legacy_chain(self) -> None:
        both = sorted(self.legacy & self.routed)
        self.assertEqual(both, [], "These routes are in a ROUTES table and still in serve_map.py's if-chain; "
                                   "delete the old block.")


class TestAssetInventory(unittest.TestCase):
    def test_page_scripts_and_styles_exist_and_are_served(self) -> None:
        import serve_map
        problems = []
        for page in PAGES:
            html = (ROOT / page).read_text(encoding="utf-8")
            refs = re.findall(r'<script[^>]+src="([^"]+)"', html) + re.findall(r'<link[^>]+href="([^"]+\.css)[^"]*"', html)
            for ref in refs:
                if ref.startswith(("http:", "https:", "//", "data:")) or "'" in ref or "+" in ref:
                    continue  # external, or built in JavaScript at runtime
                rel = ref.split("?")[0].lstrip("/")
                if rel in GENERATED_ASSETS:
                    continue
                if not (ROOT / rel).is_file():
                    problems.append(f"{page}: {ref} does not exist")
                elif rel not in serve_map.STATIC_ASSET_ALLOWLIST:
                    problems.append(f"{page}: {ref} is not in STATIC_ASSET_ALLOWLIST")
        self.assertEqual(problems, [])


class TestImportInventory(unittest.TestCase):
    def _imports(self):
        files = [ROOT / "serve_map.py"] + sorted((ROOT / "modules").rglob("*.py"))
        project = {p.stem for p in files}
        for f in files:
            rel = f.relative_to(ROOT).as_posix()
            for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(n, ast.Import):
                    for a in n.names:
                        yield rel, n.lineno, a.name, None, project
                elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
                    yield rel, n.lineno, n.module, [a.name for a in n.names], project

    def test_project_imports_resolve(self) -> None:
        broken, unknown = set(), []
        std = set(sys.stdlib_module_names) | {"__future__"}
        for rel, line, mod, names, project in self._imports():
            top = mod.split(".")[0]
            if top in std or top in OPTIONAL_PACKAGES:
                continue
            if top not in project:
                unknown.append(f"{rel}:{line} imports {mod}, which is neither a project module nor a known optional package")
                continue
            try:
                m = importlib.import_module(mod)
            except Exception as exc:  # noqa: BLE001
                broken.add((rel, mod, f"<module: {type(exc).__name__}>"))
                continue
            for name in names or ():
                if name != "*" and not hasattr(m, name):
                    broken.add((rel, mod, name))
        self.assertEqual(unknown, [])
        self.assertEqual(sorted(broken - KNOWN_BROKEN_IMPORTS), [], "New broken imports (file, module, name)")
        self.assertEqual(sorted(KNOWN_BROKEN_IMPORTS - broken), [], "Fixed: remove these from KNOWN_BROKEN_IMPORTS")


if __name__ == "__main__":
    unittest.main()
