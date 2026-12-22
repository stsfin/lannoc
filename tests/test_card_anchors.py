"""Cards are drawn when a tab opens or when another script says it is done. A name that nothing uses means a card nobody ever sees."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CardAnchorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scripts = "\n".join(f.read_text(encoding="utf-8") for f in (ROOT / "modules").rglob("*.js"))
        self.page = (ROOT / "network-map.html").read_text(encoding="utf-8")

    def test_every_tab_a_card_waits_for_exists(self) -> None:
        tabs = set(re.findall(r'onTabOpen\("([\w-]+)"', self.scripts))
        self.assertIn("tab-audit", tabs)
        self.assertEqual([x for x in tabs if f'id="{x}"' not in self.page], [])

    def test_every_event_listened_to_is_sent(self) -> None:
        both = self.scripts + self.page
        heard = set(re.findall(r'addEventListener\("(lanmap:[\w-]+)"', both))
        sent = set(re.findall(r'Event\(["\'`](lanmap:[\w-]+)', both))
        self.assertIn("lanmap:msp-rendered", heard)
        self.assertEqual(sorted(heard - sent), [])

    def test_the_mesh_button_has_its_menu(self) -> None:
        self.assertIn('getElementById("btn-vpn-sync")', (ROOT / "modules/integrations/lannoc-mesh-overlay.js").read_text(encoding="utf-8"))
        self.assertIn('id="btn-vpn-sync"', self.page)


if __name__ == "__main__":
    unittest.main()
