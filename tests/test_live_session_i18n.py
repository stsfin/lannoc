"""Tests for localized Remote Desktop consent and Live Support Chat strings sent to endpoints."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import json
import re
import unittest

import lannoc_rmm_remote_desktop as rd


class TestLiveSessionI18n(unittest.TestCase):
    def test_resolve_rd_ui_strings_across_languages_and_fallback(self) -> None:
        fi = rd.resolve_rd_ui_strings("fi", "Syn Admin", "Server check")
        self.assertEqual(fi["lang"], "fi")
        self.assertIn("Etäyhteys", fi["consent_title"])
        self.assertIn("Syn Admin", fi["consent_body"])
        self.assertIn("Server check", fi["consent_body"])
        self.assertEqual(fi["allow_btn"], "Salli")
        self.assertEqual(fi["deny_btn"], "Estä")
        self.assertIn("Tukikeskustelu", fi["chat_title"])

        ja = rd.resolve_rd_ui_strings("ja-JP", "Admin", "Check")
        self.assertEqual(ja["lang"], "ja")
        self.assertEqual(ja["allow_btn"], "許可")

        sr = rd.resolve_rd_ui_strings("sr", "Admin", "Check")
        self.assertEqual(sr["allow_btn"], "Dozvoli")

        # what a browser sends without a language of the page
        for header, lang in (("fi,en;q=0.9", "fi"), ("de-DE,de;q=0.9,en;q=0.8", "de"), ("no", "nb"), ("", "en"), ("*", "en"), ("/etc/x", "en")):
            self.assertEqual(rd.resolve_rd_ui_strings(header, "Admin", "Check")["lang"], lang, header)

        fb = rd.resolve_rd_ui_strings("zz", "Admin", "Check")
        self.assertEqual(fb["allow_btn"], "Allow")

    def test_relay_scripts_embed_utf8_ui_strings_for_windows_and_macos(self) -> None:
        ui = rd.resolve_rd_ui_strings("fi", "Syn Admin", "Päivitys")
        win_scr = rd._build_windows_rd_relay_script("rd_1234", "Syn Admin", "Päivitys", True, ui_strings=ui)
        m_w = re.search(r"\$env:Z9_RD_UI_B64 = '([A-Za-z0-9+/=]+)'", win_scr)
        self.assertIsNotNone(m_w)
        decoded_w = json.loads(base64.b64decode(m_w.group(1)).decode("utf-8"))
        self.assertEqual(decoded_w["allow_btn"], "Salli")
        self.assertIn("Päivitys", decoded_w["consent_body"])

        mac_scr = rd._build_macos_rd_relay_script("rd_1234", "Syn Admin", "Päivitys", True, ui_strings=ui)
        m_m = re.search(r"export Z9_RD_UI_B64='?([A-Za-z0-9+/=]+)'?", mac_scr)
        self.assertIsNotNone(m_m)
        self.assertIn('/usr/bin/env Z9_RD_UI_B64="$Z9_RD_UI_B64" "$BIN"', mac_scr, "sudo drops the variables it is not told to keep")
        decoded_m = json.loads(base64.b64decode(m_m.group(1)).decode("utf-8"))
        self.assertEqual(decoded_m["chat_send"], "Lähetä")


if __name__ == "__main__":
    unittest.main()
