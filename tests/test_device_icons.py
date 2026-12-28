"""The icon of a device: a line icon of the shared set, unless somebody chose an emoji or a picture for it."""
import re
import unittest

from _paths import ROOT


def _read(rel: str) -> str:
    return (ROOT / "modules" / rel).read_text(encoding="utf-8")


class DeviceIconTests(unittest.TestCase):
    def setUp(self) -> None:
        self.code = _read("map/z9-device-icons.js")
        table = self.code.split("const LINE_ICON = {")[1].split("};")[0]
        self.line_icon = dict(re.findall(r'"([^"]+)": "(\w+)"', table))

    def test_every_category_and_every_smart_home_type_has_a_line_icon(self) -> None:
        categories = set(re.findall(r'\bicon: "([^"]+)"', self.code.split("const CAT_STYLE = {")[1].split("\n  };")[0]))
        self.assertGreater(len(categories), 10)
        for rel in ("iot/z9-dirigera.js", "iot/z9-hue.js"):
            table = _read(rel).split("DEVICE_TYPE_ICON = {")[1].split("}")[0]
            types = set(re.findall(r': "([^"]+)"', table))
            self.assertGreater(len(types), 4, rel)
            categories |= types
        self.assertEqual(sorted(categories - set(self.line_icon)), [])

    def test_the_line_icons_are_in_the_shared_set(self) -> None:
        shared = set(re.findall(r"^    (\w+): '<", _read("core/z9-icons.js"), re.M))
        self.assertEqual(sorted(set(self.line_icon.values()) - shared), [])

    def test_every_icon_that_a_script_asks_for_is_there(self) -> None:
        """An unknown name draws the info icon, and LanMapIcons.svg(), which does not exist, drew none."""
        shared = set(re.findall(r"^    (\w+): '<", _read("core/z9-icons.js"), re.M))
        wrong = []
        for path in (ROOT / "modules").glob("*/z9-*.js"):
            text = path.read_text(encoding="utf-8")
            wrong += [(path.name, n) for n in re.findall(r'\b(?:ico|svgIcon)\("(\w+)"', text) if n not in shared]
            wrong += [(path.name, "LanMapIcons.svg")] * bool(re.search(r"LanMapIcons\??\.svg\b", text))
        self.assertEqual(wrong, [])


if __name__ == "__main__":
    unittest.main()
