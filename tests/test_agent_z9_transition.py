"""Tests for z9-agent-* and lannoc-agent-* dual release asset support in RMM updater & installers."""
from __future__ import annotations

import hashlib
import io
import json
import pathlib
import shutil
import subprocess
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

    def test_a_program_without_a_checksum_is_not_preferred(self):
        """The programs of a release arrive one by one; the checksums may still be those of the old names."""
        old, new = "lannoc-agent-linux-x86_64", "z9-agent-linux-x86_64"
        for assets, sums, want in (((old, new), (old,), old), ((old, new), (old, new), new), ((new,), (), new), ((), (), old)):
            with self.subTest(assets=assets, sums=sums):
                got = rmm._resolve_release_binaries("a/b", "v1", {x: f"https://example.test/{x}" for x in assets}, {x: "a" * 64 for x in sums})
                self.assertTrue(got["linux-x86_64"]["url"].endswith("/" + want))

    # What the release holds -> what is installed. The program is the text of its own name.
    OLD, NEW = "lannoc-agent-{}", "z9-agent-{}"

    def _releases(self, suffix):
        old, new = self.OLD.format(suffix), self.NEW.format(suffix)
        line = {n: f"{hashlib.sha256(n.encode()).hexdigest()}  {n}\n" for n in (old, new)}
        bad = "0" * 64 + f"  {new}\n"
        sums_old, sums_new = "lannoc-agent-SHA256SUMS.txt", "z9-agent-SHA256SUMS.txt"
        return (("old names", {old: old, sums_old: line[old]}, old),
                ("both", {old: old, new: new, sums_old: line[old], sums_new: line[new]}, new),
                ("new names", {new: new, sums_new: line[new]}, new),
                ("new names in the old list", {new: new, sums_old: line[old] + line[new]}, new),
                ("wrong checksum", {new: new, sums_new: bad}, None),
                ("no checksum", {new: new, sums_old: line[old]}, None),
                ("nothing", {}, None))

    @unittest.skipUnless(all(shutil.which(x) for x in ("sh", "awk", "sha256sum", "cat", "cp")), "needs a Unix shell")
    def test_the_download_on_linux_and_mac(self):
        for name, files, want in self._releases("linux-x86_64"):
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                rel, out = pathlib.Path(tmp) / "release", pathlib.Path(tmp) / "program"
                rel.mkdir()
                for n, text in files.items():
                    (rel / n).write_bytes(text.encode())
                # curl -fsSL URL [-o FILE]
                curl = f'curl() {{ f="{rel.as_posix()}/${{2##*/}}"; [ -f "$f" ] || return 22; if [ "${{3:-}}" = -o ]; then cp "$f" "$4"; else cat "$f"; fi; }}'
                script = "\n".join(("set -eu", curl, "SUFFIX=linux-x86_64", rmm._download_agent_sh(out.as_posix()),
                                    rmm._check_download_sh(out.as_posix(), "sha256sum"), "echo INSTALLED"))
                res = subprocess.run(["sh", "-c", script], capture_output=True, text=True, timeout=30)
                self.assertEqual("INSTALLED" in res.stdout, want is not None, res)
                if want:
                    self.assertEqual(out.read_text(encoding="utf-8"), want)

    @unittest.skipUnless(shutil.which("powershell"), "needs Windows PowerShell")
    def test_the_download_on_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, tries = pathlib.Path(tmp), self._releases("windows-x86_64.exe")
            script = ["$ErrorActionPreference = 'Stop'", "$WinArch = 'x86_64'",
                      "function Invoke-WebRequest { param([switch]$UseBasicParsing, $Uri, $OutFile) Copy-Item -LiteralPath (Join-Path $Rel ($Uri -split '/')[-1]) -Destination $OutFile }"]
            for i, (_, files, _) in enumerate(tries):
                rel = root / str(i)
                (rel / "work").mkdir(parents=True)
                for n, text in files.items():
                    (rel / n).write_bytes(text.encode())
                script += [f"$Rel = '{rel}'; $Work = '{rel / 'work'}'; $NewExe = Join-Path $Work 'new.exe'", "try {", rmm._download_agent_ps("$Work"),
                           f"Write-Host ('RESULT {i} ' + [IO.File]::ReadAllText($NewExe)) }} catch {{ Write-Host 'RESULT {i} refused' }}"]
            (root / "t.ps1").write_text("\n".join(script), encoding="utf-8-sig")
            res = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(root / "t.ps1")], capture_output=True, text=True, timeout=120)
            got = [x.split(" ", 2)[2] for x in res.stdout.splitlines() if x.startswith("RESULT")]
            self.assertEqual(got, [want or "refused" for _, _, want in tries], res)
            self.assertFalse(list(root.glob("*/work/lannoc-agent-sums.txt")))

    def test_the_tech_companion_takes_both_names_and_is_checked(self):
        import lannoc_rmm_enroll_routes as routes
        for route in (routes._route_companion_ps1, routes._route_companion_sh):
            req = mock.Mock(headers={"Host": "z9.example.test"})
            route(req)
            text = req.send_bytes.call_args.args[2].decode("utf-8")
            for part in ("z9-agent-", "lannoc-agent-", "SHA-256 mismatch"):
                self.assertIn(part, text, route.__name__)


if __name__ == "__main__":
    unittest.main()
