"""The map must not be painted anew at every frame of the screen: an endless animation on its lines or devices does that."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ON_THE_MAP = re.compile(r"\.(link-line|link-group|node-group|node-card|flow-anim|room-zone)|#(links|nodes|zones)-layer")


class MapMotion(unittest.TestCase):
    def test_no_endless_animation_on_the_map(self):
        files = [ROOT / "network-map.html", *(ROOT / "modules").glob("*/*.css"), *(ROOT / "modules" / "map").glob("*.js")]
        found = []
        for path in files:
            for block in path.read_text("utf-8").split("}"):
                before, _, body = block.rpartition("{")
                if "infinite" not in body or not re.search(r"animation:[^;]*\binfinite\b", body):
                    continue
                selector = before.rpartition("{")[2].strip()[-200:]
                if ON_THE_MAP.search(selector):
                    found.append(f"{path.name}: {selector}")
        self.assertEqual(found, [])

    def test_moving_lines_share_one_timer(self):
        look = (ROOT / "modules" / "map" / "lannoc-map-look.js").read_text("utf-8")
        self.assertEqual(look.count("setInterval("), 1)
        self.assertIn("document.hidden", look)


if __name__ == "__main__":
    unittest.main()
