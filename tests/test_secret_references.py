"""Secret references (${ENV:...}, ${VAULT:...}, ${BW:...}, ${OP:...}) in integration settings.

The helpers of several modules used to import a resolve_secret
that never existed, so a reference was sent to the integration as the literal password.
"""
import _paths  # noqa: F401

import io
import os
import unittest
from contextlib import redirect_stdout
from unittest import mock

import lannoc_secret_refs
import lannoc_ai_chat
import lannoc_cmdb
import lannoc_local_ai
from lannoc_common import secret_hint

HELPERS = {
    "lannoc_secret_refs.resolve_secret": lambda v: lannoc_secret_refs.resolve_secret(v),
    "lannoc_cmdb._resolve_secret_cfg": lambda v: lannoc_cmdb._resolve_secret_cfg(v),
}


class SecretReferenceTests(unittest.TestCase):
    def setUp(self):
        self.settings = {"v43Secrets": {"envEnabled": True, "envPrefix": "LANNOC_"}}
        lannoc_secret_refs.set_settings_reader(lambda: self.settings)
        self.addCleanup(lannoc_secret_refs.set_settings_reader, None)
        env = mock.patch.dict(os.environ, {"LANNOC_TEST_TOKEN": "tok-from-env-123", "OTHER_TEST_TOKEN": "not-allowed"})
        env.start()
        self.addCleanup(env.stop)

    def test_env_reference_resolves_in_every_helper(self):
        for name, fn in HELPERS.items():
            with self.subTest(name):
                self.assertEqual(fn("${ENV:LANNOC_TEST_TOKEN}"), "tok-from-env-123")

    def test_plain_values_pass_through(self):
        for name, fn in HELPERS.items():
            with self.subTest(name):
                self.assertEqual(fn("plain-api-key"), "plain-api-key")
                self.assertEqual(fn("  spaced  "), "spaced")
                self.assertEqual(fn(""), "")
                self.assertEqual(fn("$ENV:LANNOC_TEST_TOKEN"), "$ENV:LANNOC_TEST_TOKEN")  # not a ${...} reference

    def test_unresolvable_reference_is_kept_and_logged_without_values(self):
        cases = {
            "${ENV:LANNOC_MISSING}": "no environment variable LANNOC_MISSING",
            "${ENV:OTHER_TEST_TOKEN}": "must start with LANNOC_",  # the prefix rule from Settings holds
            "${VAULT:lan/router#password}": "not turned on",
        }
        for ref, reason in cases.items():
            with self.subTest(ref):
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(lannoc_secret_refs.resolve_secret(ref), ref)
                self.assertIn(reason, out.getvalue())
                self.assertNotIn("not-allowed", out.getvalue())

    def test_settings_are_read_each_time(self):
        self.assertEqual(lannoc_secret_refs.resolve_secret("${ENV:LANNOC_TEST_TOKEN}"), "tok-from-env-123")
        self.settings = {"v43Secrets": {"envEnabled": False}}  # turned off in Settings
        with redirect_stdout(io.StringIO()):
            self.assertEqual(lannoc_secret_refs.resolve_secret("${ENV:LANNOC_TEST_TOKEN}"), "${ENV:LANNOC_TEST_TOKEN}")

    def test_no_reader_falls_back_to_defaults(self):
        lannoc_secret_refs.set_settings_reader(None)
        self.assertEqual(lannoc_secret_refs.resolve_secret("${ENV:LANNOC_TEST_TOKEN}"), "tok-from-env-123")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(lannoc_secret_refs.resolve_secret("${ENV:OTHER_TEST_TOKEN}"), "${ENV:OTHER_TEST_TOKEN}")

    def test_a_failing_reader_does_not_break_resolution(self):
        def broken():
            raise OSError("settings file unreadable")
        lannoc_secret_refs.set_settings_reader(broken)
        self.assertEqual(lannoc_secret_refs.resolve_secret("${ENV:LANNOC_TEST_TOKEN}"), "tok-from-env-123")

    def test_ai_copilot_sends_the_resolved_key(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory(prefix="z9_ai_secret_") as tmp:
            data = Path(tmp)
            seen = []

            def fake_ai(url, key, timeout, body=None):
                seen.append(lannoc_secret_refs.require_secret(key))
                return {"choices": [{"message": {"content": "ok"}}]}

            with mock.patch("lannoc_local_ai._ask", fake_ai):
                lannoc_local_ai.save_ai_config(data, {"enabled": True, "provider": "openai", "apiKey": "${ENV:LANNOC_TEST_TOKEN}"})
                self.assertTrue(lannoc_ai_chat.chat_ai_copilot(data, None, None, "hi")["ok"])
                lannoc_local_ai.save_ai_config(data, {"apiKey": "${ENV:OTHER_TEST_TOKEN}"})
                with self.assertRaises(ValueError):  # refused by the prefix rule: nothing is sent
                    lannoc_ai_chat.chat_ai_copilot(data, None, None, "hi")
            self.assertEqual(seen, ["tok-from-env-123"])

    def test_a_saved_secret_shows_its_last_four_characters(self):
        self.assertEqual([secret_hint(v) for v in ("", None, "short1", "a-long-token-1234", "${ENV:LANNOC_X}")],
                         ["", "", "••••••", "••••••••1234", "${ENV:LANNOC_X}"])

    def test_references_are_shown_not_masked(self):
        for ref in ("${ENV:LANNOC_X}", "${VAULT:lan/ai#key}", "${OP:op://v/i/f}"):
            self.assertEqual(lannoc_local_ai._mask_secret(ref), ref)
        self.assertEqual(lannoc_local_ai._mask_secret("sk-plainsecretvalue"), "sk-••••lue")

    def test_serve_map_installs_a_reader(self):
        import serve_map  # noqa: F401  (importing installs it)
        self.addCleanup(lannoc_secret_refs.set_settings_reader, None)
        self.assertIsNotNone(lannoc_secret_refs._settings_reader)
        self.assertIsInstance(lannoc_secret_refs._settings_reader(), dict)


if __name__ == "__main__":
    unittest.main()
