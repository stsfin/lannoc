"""Tests for live public CVE feed syncing (CISA KEV + OSV.dev Linux distro security data) and scheduled sync."""
import _paths  # noqa: F401
import json
import unittest
from unittest import mock

import z9_app_vulnerabilities as cve
from live_server import LiveServerCase


class CvePublicFeedsTests(LiveServerCase):
    def test_detect_linux_osv_ecosystem(self):
        self.assertEqual(cve.detect_linux_osv_ecosystem("Ubuntu 24.04.1 LTS"), "Ubuntu:24.04:LTS")
        self.assertEqual(cve.detect_linux_osv_ecosystem("Debian GNU/Linux 12 (bookworm)"), "Debian:12")
        self.assertEqual(cve.detect_linux_osv_ecosystem("Alpine Linux 3.20.3"), "Alpine:v3.20")
        self.assertEqual(cve.detect_linux_osv_ecosystem("Rocky Linux 9.4"), "Rocky Linux:9")
        self.assertEqual(cve.detect_linux_osv_ecosystem("AlmaLinux 8.10"), "AlmaLinux:8")
        self.assertEqual(cve.detect_linux_osv_ecosystem("Windows 11 Pro"), "")

    def test_sync_cisa_kev_and_osv_distro_verdicts_end_to_end(self):
        agents = [
            {
                "agent_id": "win-1",
                "hostname": "syn-win-01",
                "os": "windows",
                "os_version": "Windows 11 Pro",
                "inventory": {
                    "software": [
                        {"name": "7-Zip 24.06 (x64)", "version": "24.06"},
                        {"name": "Docker Desktop", "version": "26.1.0"},
                    ]
                },
            },
            {
                "agent_id": "lin-1",
                "hostname": "syn-ubu-01",
                "os": "linux",
                "os_version": "Ubuntu 24.04.1 LTS",
                "inventory": {
                    "software": [
                        # Backported fix in Ubuntu: upstream version looks < 9.8, but Ubuntu fixed it in 13.4
                        {"name": "openssh-server", "version": "1:9.6p1-3ubuntu13.5", "source": "dpkg"},
                        # Unpatched distro package according to OSV.dev Ubuntu tracker
                        {"name": "libexpat1", "version": "2.6.1-2build1", "source": "dpkg"},
                    ]
                },
            },
        ]

        def fake_fetch(url, payload=None, timeout=20):
            if "known_exploited_vulnerabilities" in url:
                return {
                    "vulnerabilities": [
                        {
                            "cveID": "CVE-2025-0411",
                            "vendorProject": "7-Zip",
                            "product": "7-Zip",
                            "vulnerabilityName": "7-Zip MotW Bypass",
                            "dateAdded": "2025-02-01",
                            "knownRansomwareCampaignUse": "Unknown",
                        }
                    ]
                }
            if url.endswith("/v1/querybatch"):
                results = []
                for q in payload["queries"]:
                    pkg = q["package"]["name"]
                    ver = q["version"]
                    if pkg == "openssh-server" and ver == "1:9.6p1-3ubuntu13.5":
                        results.append({})  # Ubuntu backport fixed it
                    elif pkg == "libexpat1" and ver == "2.6.1-2build1":
                        results.append({"vulns": [{"id": "UBUNTU-CVE-2024-45490"}]})
                    else:
                        results.append({})
                return {"results": results}
            if url.endswith("/v1/vulns/UBUNTU-CVE-2024-45490"):
                return {
                    "id": "UBUNTU-CVE-2024-45490",
                    "aliases": ["CVE-2024-45490"],
                    "summary": "Expat XML_ParseBuffer negative length integer overflow",
                    "database_specific": {"severity": "CRITICAL"},
                    "affected": [
                        {
                            "package": {"name": "libexpat1", "ecosystem": "Ubuntu:24.04:LTS"},
                            "ranges": [{"events": [{"introduced": "0"}, {"fixed": "2.6.1-2ubuntu0.1"}]}],
                        }
                    ],
                }
            raise RuntimeError(f"Unexpected URL {url}")

        sync_res = cve.sync_public_cve_feeds(self.d, agents=agents, fetch_json_fn=fake_fetch)
        self.assertTrue(sync_res["ok"])
        self.assertEqual(sync_res["kev_count"], 1)
        self.assertEqual(sync_res["distro_checked_packages"], 2)

        rep = cve.scan_fleet_cves(self.d, agents=agents)
        by_key = {(f["agent_id"], f["cve"]): f for f in rep["findings"]}

        # Windows: 7-Zip CVE-2025-0411 tagged KEV, plus expanded catalog Docker CVE-2024-41110
        self.assertTrue(by_key[("win-1", "CVE-2025-0411")]["kev"])
        self.assertIn(("win-1", "CVE-2024-41110"), by_key)

        # Linux Ubuntu: openssh-server confirmed clean by distro tracker (no false positive!)
        self.assertNotIn(("lin-1", "CVE-2024-6387"), by_key)

        # Linux Ubuntu: libexpat1 confirmed vulnerable by distro tracker (unsure=False, counted in totals)
        exp = by_key[("lin-1", "CVE-2024-45490")]
        self.assertFalse(exp["unsure"])
        self.assertTrue(exp["distro_verified"])
        self.assertEqual(exp["fixed_version"], "2.6.1-2ubuntu0.1")
        self.assertGreaterEqual(rep["severity_counts"]["critical"], 2)

        # 1-click patch works for a distro-verified package by software name
        sent = []
        pr = cve.patch_vulnerable_app(
            self.d,
            "lin-1",
            "CVE-2024-99999",
            agents=agents,
            package_name="libexpat1",
            dispatch_fn=lambda dd, aid, scr, **kw: (sent.append(scr), {"ok": True, "command": {"cmd_id": "c1"}})[1],
        )
        self.assertTrue(pr["ok"])
        self.assertIn("libexpat1", sent[-1])

    def test_offline_sync_fails_gracefully_without_wiping_cache(self):
        # Seed cache first
        cve.sync_public_cve_feeds(
            self.d,
            agents=[],
            fetch_json_fn=lambda url, **kw: {"vulnerabilities": [{"cveID": "CVE-2025-0411"}]},
        )

        def fail_fetch(url, **kw):
            raise OSError("network unreachable")

        res = cve.sync_public_cve_feeds(self.d, agents=[], fetch_json_fn=fail_fetch)
        self.assertFalse(res["ok"])
        self.assertEqual(res["kev_count"], 1)  # previous KEV cache preserved
        self.assertTrue(res["errors"])

    def test_http_routes_feed_config_and_sync(self):
        # Signed-in save & read back
        st, raw, _ = self.raw(
            "POST",
            "/api/v86/cve/feed-config",
            {"auto_sync_enabled": False, "auto_sync_hours": 72},
        )
        self.assertEqual(st, 200, raw)
        d = json.loads(raw)
        self.assertEqual(d["config"], {"auto_sync_enabled": False, "auto_sync_hours": 72})

        # Scheduled sync respects auto_sync_enabled=False
        self.assertIsNone(cve.sync_cve_feeds_if_due(self.d, fetch_json_fn=lambda *a, **kw: {}))

        # POST /api/v86/cve/sync over live HTTP (mocked network)
        with mock.patch.object(cve, "_http_fetch_json", return_value={"vulnerabilities": [{"cveID": "CVE-2024-7971"}]}):
            st, raw, _ = self.raw("POST", "/api/v86/cve/sync", {})
        self.assertEqual(st, 200, raw)
        d = json.loads(raw)
        self.assertTrue(d["ok"])
        self.assertEqual(d["sync"]["kev_count"], 1)
        self.assertEqual(d["feed_meta"]["kev_count"], 1)


if __name__ == "__main__":
    unittest.main()
