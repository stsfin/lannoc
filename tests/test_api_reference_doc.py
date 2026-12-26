"""Guard test ensuring docs/manual/api-reference.md documents every /api/... route with a description."""
from __future__ import annotations

import _paths  # noqa: F401
import re
import sys
import unittest
from pathlib import Path

import route_inventory as ri

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import generate_api_reference as generator  # noqa: E402

API_DOC = ROOT / "docs" / "manual" / "api-reference.md"
_ROW_RE = re.compile(r"^\|\s*`(GET|POST|PUT|DELETE|PATCH)`\s*\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|\s*([^|]+)\|\s*(.+)\|$")


class TestApiReferenceDoc(unittest.TestCase):
    def test_every_api_route_is_documented_with_description(self) -> None:
        self.assertTrue(API_DOC.is_file(), "docs/manual/api-reference.md is missing; run py -3 scripts/generate_api_reference.py")
        documented: dict[str, str] = {}
        for line in API_DOC.read_text(encoding="utf-8").splitlines():
            m = _ROW_RE.match(line.strip())
            if m:
                method, path, _mod, _auth, desc = m.groups()
                documented[f"{method} {path}"] = desc.strip()

        live_api = {r for r in ri.all_routes() if r.split(" ", 1)[1].startswith("/api/")}
        missing = sorted(live_api - set(documented.keys()))
        self.assertEqual(
            missing,
            [],
            f"Undocumented /api/... routes (run py -3 scripts/generate_api_reference.py): {missing[:10]}",
        )
        self.assertEqual(API_DOC.read_text(encoding="utf-8"), generator.build_api_reference_markdown(),
                         "The page is out of date: run py -3 scripts/generate_api_reference.py")
        empty_desc = sorted(k for k, v in documented.items() if not v)
        self.assertEqual(empty_desc, [], f"Routes with empty descriptions: {empty_desc[:10]}")


if __name__ == "__main__":
    unittest.main()
