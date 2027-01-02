"""Safety net for moving the page's code between files (docs/MODULE-SPLIT-PLAN.md, step 5).

- Nothing lost: every card, window, button, server address and saved setting of the snapshot is still on the page.
- Names: every name that a script uses is declared where it is used, or comes from the browser.
- Calls between files: what a file calls on `window` exists in another one.
"""
import _paths  # noqa: F401

import re
import unittest

import js_names
import page_inventory

# Calls that lead nowhere and were there when this test was written (2026-12-25). Each has a fallback or does nothing.
# Remove a line when its file is split; the test fails if a listed one is gone or a new one appears.
KNOWN_DEAD_CALLS = {
    "Z9_LOGIN_REQUIRED",         # not dead: serve_map.py writes it into /topology-data.js
    "Z9Auth",                    # z9-core.js
    "Z9Merge.refreshSettingsMergeList",  # network-map.html
    "__z9Topology",              # z9-wifi-rings.js
}


class TestPageInventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.files = page_inventory.page_files()
        cls.now = page_inventory.inventory(cls.files)

    def test_nothing_is_lost(self) -> None:
        lost = sorted(page_inventory.read_snapshot() - set(self.now))
        self.assertEqual(lost, [], "The page no longer has these. If that is on purpose, run "
                                   "`py -3 tests/page_inventory.py --update`.")

    def test_every_name_is_declared(self) -> None:
        known = {n.split(" ", 1)[1] for n in self.now if n.startswith("window ")}
        problems = []
        for path, text in self.files.items():
            if not path.endswith(".css"):
                code = js_names.scripts(text) if path.endswith(".html") else text
                problems += [f"{path}:{line} {name}" for name, line in js_names.undefined(code, known)]
        self.assertEqual(problems, [], "Nothing declares these names, so the line fails when it runs.")

    def test_no_id_has_lost_its_beginning(self) -> None:
        wrong = [f"{path}: {m}" for path, text in self.files.items() for m in re.findall(r'''\bid=["']-[\w-]*''', text)]
        self.assertEqual(wrong, [], "Nothing finds an element with such an id, so the code after it does not run.")

    def test_calls_between_files_lead_somewhere(self) -> None:
        dead = page_inventory.dead_calls(self.files)
        self.assertEqual(sorted(dead - KNOWN_DEAD_CALLS), [], "No file of the page has these.")
        self.assertEqual(sorted(KNOWN_DEAD_CALLS - dead), [], "Gone: remove these from KNOWN_DEAD_CALLS")


class TestTheTools(unittest.TestCase):
    def names(self, code: str) -> list:
        return [n for n, _ in js_names.undefined(code)]

    def test_a_missing_name_is_found(self) -> None:
        self.assertEqual(js_names.undefined("const a = 1;\nshow(a, b);"), [("show", 2), ("b", 2)])
        self.assertEqual(self.names("function f() { const x = 1; return x; } const g = () => x;"), ["x"])
        self.assertEqual(self.names("for (const n of [1]) { alert(n); } alert(n);"), ["n"])
        self.assertEqual(self.names("const s = `a ${lost(`b ${gone}`)} c`;"), ["lost", "gone"])
        self.assertEqual(self.names("[1].map((q) => q + 1, q);"), ["q"])

    def test_what_is_declared_is_left_alone(self) -> None:
        for code in ("const { a, b: c, ...d } = {}; alert(a, c, d);",
                     "const f = async ({ x = 1 }, [y]) => x + y; f();",
                     "try { f(); } catch (e) { alert(e); } function f() {}",
                     "const o = { name: 1, run(p) { return p; }, get size() { return 2; } }; alert(o.lost, o?.gone);",
                     "for (let i = 0, n = 3; i < n; i++) if (i) alert(i, n);",
                     "const r = /[/\"`]lost/g, q = 4 / 2 / 1; alert(r, q); // lost",
                     "let a, b = 2; a = b ? a : b; alert(typeof lost, a);",
                     "class A { constructor(v) { this.v = v; } go() { return new A(this.v); } } new A();"):
            self.assertEqual(self.names(code), [], code)

    def test_an_odd_bracket_is_found(self) -> None:
        for code, line in (("f({ a: 1 );", 1), ("function f() {\n  g();\n}\n}", 4), ("if (a) {\n  f();", 1), ("f([1);", 1)):
            self.assertEqual([(n[:9], at) for n, at in js_names.undefined(code)], [("(a bracke", line)], code)

    def test_functions_are_compared_without_their_indentation(self) -> None:
        body = "function f(a) {{\n{0}  if (a) {{\n{0}    g();\n{0}  }}\n{0}}}"
        deep, flat = "    " + body.format("    "), body.format("")
        self.assertEqual(page_inventory.functions(deep), page_inventory.functions(flat))
        self.assertEqual(page_inventory.functions(flat)[0], ("f", flat))
        self.assertNotEqual(page_inventory.functions(flat.replace("g()", "h()")), page_inventory.functions(flat))

    def test_a_dead_call_is_found(self) -> None:
        files = {"a.js": "window.Z9A = { open, close: shut };", "b.js": "window.Z9A?.open(); window.Z9A.close(); window.Z9A?.gone?.(); window.Z9B?.x();"}
        self.assertEqual(page_inventory.dead_calls(files), {"Z9A.gone", "Z9B"})
        files["c.js"] = "  window.Z9A.gone = gone;"
        self.assertEqual(page_inventory.dead_calls(files), {"Z9B"})


    def test_rmm_files_take_only_what_another_file_offers(self):
        """`const { a, b } = window.X;` at the top of a file: X exists, and has a and b."""
        texts = {p.name: p.read_text(encoding="utf-8") for p in (page_inventory.ROOT / "modules" / "rmm").glob("z9-rmm-*.js")}
        offers = {}
        for text in texts.values():
            for name, keys in re.findall(r"^  window\.(\w+) = \{ ([\w, :]+) \};", text, re.M):
                offers[name] = {k.split(":")[0].strip() for k in keys.split(",")}
        seen = 0
        for file, text in texts.items():
            for keys, name in re.findall(r"^  const \{ ([\w, ]+) \} = window\.([^;]*);", text, re.M):
                self.assertRegex(name, r"^\w+$", file)
                if name.startswith("Z9Rmm"):
                    seen += 1
                    self.assertLessEqual({k.strip() for k in keys.split(",")}, offers.get(name, set()), f"{file} takes from {name}")
        self.assertGreater(seen, 40)

if __name__ == "__main__":
    unittest.main()
