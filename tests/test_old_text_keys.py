"""Data saved before a text got its new name still shows and still works (modules/core/z9_old_text_keys.py)."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import z9_i18n_overrides as overrides
import z9_old_text_keys as old
import z9_page_text
import z9_rmm_alerts

ROOT = Path(__file__).resolve().parent.parent


class OldTextKeyTests(unittest.TestCase):
    def setUp(self) -> None:
        patch = mock.patch.dict(old.NEW_KEYS, {"v83SynTitle": "synTitle", "v90SynMsg": "synMsg"}, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def test_answers_name_saved_texts_as_today(self) -> None:
        saved = {"title_key": "v83SynTitle", "title": "v83SynTitle", "error_key": "v99NotKnown", "rows": [{"message_key": "v90SynMsg", "key": "v90SynMsg"}]}
        self.assertEqual(json.loads(old.new_keys_in(json.dumps(saved).encode())), {
            "title_key": "synTitle", "title": "v83SynTitle", "error_key": "v99NotKnown", "rows": [{"message_key": "synMsg", "key": "v90SynMsg"}]})

    def test_replaced_texts_move_along(self) -> None:
        cur = {"i18nOverrides": {"fi": {"v83SynTitle": "Vanha", "ui.v90SynMsg": "Viesti", "navMap": "Kartta"}}}
        self.assertEqual(overrides.get_overrides(cur), {"fi": {"synTitle": "Vanha", "ui.synMsg": "Viesti", "navMap": "Kartta"}})
        overrides.apply_overrides(cur, {"lang": "fi", "merge": True, "overrides": {"synTitle": "Uusi"}})
        self.assertEqual(cur["i18nOverrides"]["fi"]["synTitle"], "Uusi")
        self.assertNotIn("v83SynTitle", cur["i18nOverrides"]["fi"])
        overrides.apply_overrides(cur, {"lang": "sv", "overrides": {"v83SynTitle": "Från en äldre fil"}})
        self.assertEqual(cur["i18nOverrides"]["sv"], {"synTitle": "Från en äldre fil"})
        overrides.apply_overrides(cur, {"all_overrides": {"de": {"v83SynTitle": "Alt", "synTitle": "Neu"}}})
        self.assertEqual(cur["i18nOverrides"], {"de": {"synTitle": "Neu"}})

    def test_the_server_finds_the_text_of_a_saved_key(self) -> None:
        with mock.patch.object(z9_page_text, "load_ui_pack", return_value={"synTitle": "Otsikko"}):
            self.assertEqual(z9_page_text.ui_text("fi", "v83SynTitle", "Title"), "Otsikko")

    def test_an_alert_from_before_the_update_goes_away(self) -> None:
        agent = {"agent_id": "syn-1", "alerts": [{"title": "A", "title_key": "v83SynTitle"}, {"title": "B", "title_key": "other"}]}
        with tempfile.TemporaryDirectory() as d:
            z9_rmm_alerts.drop_alerts(Path(d), agent, "synTitle")
        self.assertEqual([a["title"] for a in agent["alerts"]], ["B"])


class OldTextKeyListTests(unittest.TestCase):
    def test_every_new_name_is_in_the_packs_and_no_old_one(self) -> None:
        texts = z9_page_text.load_ui_pack("en")
        pack = (ROOT / "lang" / "z9-i18n-en.js").read_text(encoding="utf-8")
        self.assertEqual([n for n in old.NEW_KEYS.values() if n not in texts and f"{n}:" not in pack], [])
        self.assertEqual(sorted(set(old.NEW_KEYS) & set(texts)), [])
        self.assertEqual(len(set(old.NEW_KEYS.values())), len(old.NEW_KEYS), "two old names lead to the same text")

    def test_no_text_is_named_after_a_version(self) -> None:
        names = set(re.findall(r'^\s*"?([A-Za-z_]\w*)"?\s*:\s*"', (ROOT / "lang" / "z9-i18n-en.js").read_text(encoding="utf-8"), re.M))
        self.assertEqual(sorted(n for n in names if re.match(r"[vp]\d+[A-Z]", n)), [], "Name a text after its feature, such as dnsCtlZoneText.")


if __name__ == "__main__":
    unittest.main()
