"""Synthetic tests for browser-side 2FA (TOTP) QR code setup."""
from __future__ import annotations

import _paths  # noqa: F401
import unittest
from pathlib import Path

import lannoc_totp

ROOT = Path(__file__).resolve().parents[1]


class TotpQrTests(unittest.TestCase):
    def test_otpauth_uris_fit_browser_qr_version_9_capacity(self) -> None:
        for user in ("admin", "j.doe", "administrator@corp.example.com"):
            sec = lannoc_totp.generate_totp_secret()
            uri = lannoc_totp.build_otpauth_uri(user, sec)
            self.assertTrue(uri.startswith("otpauth://totp/"))
            # Version 9-L holds 232 data codewords -> 230 payload bytes
            self.assertLessEqual(len(uri.encode("utf-8")), 230, f"URI too long for QR V9-L: {uri}")

    def test_browser_qr_encoder_and_totp_card_wiring(self) -> None:
        infra_js = (ROOT / "modules" / "map" / "lannoc-infra.js").read_text(encoding="utf-8")
        biz_js = (ROOT / "modules" / "core" / "lannoc-business.js").read_text(encoding="utf-8")
        self.assertIn("verBits: 0x07c94", infra_js)
        self.assertIn("verBits: 0x085bc", infra_js)
        self.assertIn("verBits: 0x09a99", infra_js)
        self.assertIn("qrSvg: generateQrSvg", infra_js)
        self.assertIn('id="v37-totp-qr"', biz_js)
        self.assertIn("window.LanMapCore.qrSvg(res.otpauthUri", biz_js)
        # Never send the TOTP secret to any external QR API
        self.assertNotIn("api.qrserver.com", biz_js)
        self.assertNotIn("chart.googleapis.com", biz_js)


if __name__ == "__main__":
    unittest.main()
