"""Which installed programs the CVE scan reports (made-up inventories)."""
import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path

import lannoc_app_vulnerabilities
import lannoc_laps


class CveMatchingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_cve_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def scan(self, os_name, *software):
        rows = [{"name": n, "version": v, **({"source": s[0]} if s else {})} for n, v, *s in software]
        return lannoc_app_vulnerabilities.scan_fleet_cves(self.d, agents=[{"agent_id": "a", "hostname": "pc", "os": os_name, "inventory": {"software": rows}}])

    def found(self, os_name, *software):
        return {f["cve"] for f in self.scan(os_name, *software)["findings"]}

    def test_programs_with_a_similar_name_are_left_alone(self):
        self.assertEqual(self.found("windows", ("Logitech Options", "8.10"), ("Chrome Remote Desktop Host", "120.0"),
                                    ("Python Launcher", "3.11.0"), ("GitHub Desktop", "2.0"), ("Mozilla Maintenance Service", "100.0"),
                                    ("Tailscale", "1.50.0")), set())

    def test_old_versions_are_found_however_the_name_is_written(self):
        for name, ver, want in (("Git", "2.43.0", "CVE-2024-32002"), ("Python 3.11.9 (64-bit)", "3.11.9150.0", "CVE-2024-6232"),
                                ("Mozilla Firefox (x64 en-US)", "130.0", "CVE-2024-9680"), ("PuTTY release 0.80 (64-bit)", "0.80.0.0", "CVE-2024-31497"),
                                ("7-Zip 24.08 (x64)", "24.08", "CVE-2025-0411"), ("OpenSSL 3.0.13 Light (64-bit)", "3.0.13", "CVE-2024-5535")):
            with self.subTest(name):
                self.assertEqual(self.found("windows", (name, ver)), {want})

    def test_patched_older_release_lines_are_not_reported(self):
        self.assertEqual(self.found("windows", ("Git", "2.43.4"), ("Python 3.11.10 (64-bit)", "3.11.10150.0"), ("Node.js", "18.20.4"),
                                    ("Mozilla Firefox ESR (x64 en-US)", "115.16.1"), ("OpenSSL 3.1.7 Light (64-bit)", "3.1.7")), set())

    def test_the_fixed_version_is_the_one_of_the_same_line(self):
        f = self.scan("windows", ("Git", "2.43.0"))["findings"][0]
        self.assertEqual((f["installed_version"], f["fixed_version"]), ("2.43.0", "2.43.4"))

    def test_homebrew_names(self):
        self.assertEqual(self.found("macos", ("python@3.12", "3.12.7"), ("openssl@3", "3.3.2")), set())
        self.assertEqual(self.found("darwin", ("python@3.12", "3.12.3")), {"CVE-2024-6232"})

    def test_distribution_packages_are_listed_but_not_counted(self):
        rep = self.scan("linux", ("openssh-server", "1:9.6p1-3ubuntu13.5"), ("vlc", "3.0.18", "flatpak"))
        self.assertEqual({f["cve"]: f["unsure"] for f in rep["findings"]}, {"CVE-2024-6387": True, "CVE-2024-46461": False})
        self.assertEqual((rep["total_findings"], rep["affected_endpoints"], rep["severity_counts"]["high"]), (1, 1, 1))

    def test_an_old_saved_report_is_made_again(self):
        (self.d / "cve_scan_v30.json").write_text('{"findings": [{"cve": "CVE-2024-38077"}]}', encoding="utf-8")
        self.assertEqual(lannoc_app_vulnerabilities.get_cve_scan_report(self.d)["findings"], [])

    def test_patch_uses_what_the_system_account_can_run(self):
        sent = []
        for os_name, soft, want in (("windows", ("Git", "2.40.0"), "winget"), ("macos", ("git", "2.40.0"), "upgrade")):
            ags = [{"agent_id": "a", "hostname": "pc", "os": os_name, "inventory": {"software": [{"name": soft[0], "version": soft[1]}]}}]
            r = lannoc_app_vulnerabilities.patch_vulnerable_app(self.d, "a", "CVE-2024-32002", agents=ags,
                                         dispatch_fn=lambda dd, aid, scr, **kw: (sent.append(scr), {"ok": True, "command": {"cmd_id": "c"}})[1])
            self.assertTrue(r["ok"], r)
            self.assertIn(want, sent[-1])
        import lannoc_rmm_agent as rmm
        self.assertIn(rmm.WINGET_RESOLVE_PS, sent[0])

    def test_administrator_account_names_in_other_languages(self):
        pol = lannoc_laps.save_laps_policy(self.d, {"win_account": "Järjestelmänvalvoja'; Remove-Item x", "linux_account": "root; id"})
        text = str(pol)
        self.assertIn("Järjestelmänvalvoja Remove-Item x", text)
        self.assertIn("rootid", text)


if __name__ == "__main__":
    unittest.main()
