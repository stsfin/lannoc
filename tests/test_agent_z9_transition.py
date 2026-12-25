"""Tests for z9-agent-* and lannoc-agent-* dual release asset support in RMM updater & installers."""
from __future__ import annotations

import io
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "rmm"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lannoc_rmm_agent as rmm  # noqa: E402


class _FakeResp:
    def __init__(self, body: bytes):
        self._buf = io.BytesIO(body)

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestAgentZ9Transition(unittest.TestCase):
    def _mock_urlopen(self, url_map: dict[str, bytes]):
        def _fake(req, timeout=12.0):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if url not in url_map:
                raise KeyError(f"Unexpected URL: {url}")
            return _FakeResp(url_map[url])
        return _fake

    def test_fetch_release_prefers_z9_agent_when_present(self):
        h_z9 = "a" * 64
        h_old = "b" * 64
        release_json = {
            "tag_name": "v5.33.0",
            "assets": [
                {"name": "z9-agent-SHA256SUMS.txt", "browser_download_url": "https://example.test/z9-sums"},
                {"name": "lannoc-agent-SHA256SUMS.txt", "browser_download_url": "https://example.test/old-sums"},
                {"name": "z9-agent-linux-x86_64", "browser_download_url": "https://example.test/z9-linux"},
                {"name": "lannoc-agent-linux-x86_64", "browser_download_url": "https://example.test/old-linux"},
                {"name": "z9-agent-windows-x86_64.exe", "browser_download_url": "https://example.test/z9-win"},
            ],
        }
        url_map = {
            "https://api.github.com/repos/stsfin/lannoc/releases/latest": json.dumps(release_json).encode(),
            "https://example.test/z9-sums": f"{h_z9}  z9-agent-linux-x86_64\n{h_z9} *z9-agent-windows-x86_64.exe\n".encode(),
            "https://example.test/old-sums": f"{h_old}  lannoc-agent-linux-x86_64\n".encode(),
        }
        with tempfile.TemporaryDirectory() as td:
            with mock.patch("urllib.request.urlopen", side_effect=self._mock_urlopen(url_map)):
                res = rmm.fetch_github_agent_release(pathlib.Path(td))
            self.assertTrue(res["ok"])
            bins = res["policy"]["binaries"]
            self.assertEqual(bins["linux-x86_64"]["url"], "https://example.test/z9-linux")
            self.assertEqual(bins["linux-x86_64"]["sha256"], h_z9)
            self.assertEqual(bins["windows-x86_64"]["url"], "https://example.test/z9-win")
            self.assertEqual(bins["windows-x86_64"]["sha256"], h_z9)

    def test_fetch_release_falls_back_to_legacy_lannoc_agent(self):
        h_old = "c" * 64
        release_json = {
            "tag_name": "v5.32.0",
            "assets": [
                {"name": "lannoc-agent-SHA256SUMS.txt", "browser_download_url": "https://example.test/old-sums"},
                {"name": "lannoc-agent-linux-x86_64", "browser_download_url": "https://example.test/old-linux"},
                {"name": "lannoc-agent-macos-aarch64", "browser_download_url": "https://example.test/old-mac"},
            ],
        }
        url_map = {
            "https://api.github.com/repos/stsfin/lannoc/releases/latest": json.dumps(release_json).encode(),
            "https://example.test/old-sums": f"{h_old}  lannoc-agent-linux-x86_64\n{h_old}  lannoc-agent-macos-aarch64\n".encode(),
        }
        with tempfile.TemporaryDirectory() as td:
            with mock.patch("urllib.request.urlopen", side_effect=self._mock_urlopen(url_map)):
                res = rmm.fetch_github_agent_release(pathlib.Path(td))
            self.assertTrue(res["ok"])
            bins = res["policy"]["binaries"]
            self.assertEqual(bins["linux-x86_64"]["url"], "https://example.test/old-linux")
            self.assertEqual(bins["linux-x86_64"]["sha256"], h_old)
            self.assertEqual(bins["macos-aarch64"]["url"], "https://example.test/old-mac")
            self.assertEqual(bins["macos-aarch64"]["sha256"], h_old)

    def test_installers_try_z9_agent_then_fallback_to_lannoc_agent(self):
        sh_linux = rmm.generate_linux_installer_sh("http://192.168.50.1:8765", "tok123")
        ps_win = rmm.generate_windows_installer_ps1("http://192.168.50.1:8765", "tok123")
        sh_mac = rmm.generate_macos_installer_sh("http://192.168.50.1:8765", "tok123")

        for script in (sh_linux, sh_mac):
            self.assertIn('BIN="z9-agent-$SUFFIX"', script)
            self.assertIn('BIN="lannoc-agent-$SUFFIX"', script)
            self.assertIn("z9-agent-SHA256SUMS.txt", script)
            self.assertIn("lannoc-agent-SHA256SUMS.txt", script)

        self.assertIn('z9-agent-windows-$WinArch.exe', ps_win)
        self.assertIn('lannoc-agent-windows-$WinArch.exe', ps_win)
        self.assertIn("z9-agent-SHA256SUMS.txt", ps_win)
        self.assertIn("lannoc-agent-SHA256SUMS.txt", ps_win)


if __name__ == "__main__":
    unittest.main()
