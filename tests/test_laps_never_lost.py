"""No password that LAPS has set on an endpoint may be lost: late or missing answers, other accounts, backups. Made-up data."""
from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402,F401

import lannoc_backup_offsite as offsite  # noqa: E402
import lannoc_app_vulnerabilities  # noqa: E402
import lannoc_laps  # noqa: E402
from lannoc_common import KeyedError  # noqa: E402
from msp_fleet_case import TECH_A, FleetCase  # noqa: E402

AS_TECH = {"X-LanMap-Rmm-Group": TECH_A}

PC = {"agent_id": "syn-pc", "hostname": "SYN-PC", "os": "windows", "online": True}


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_laps_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.status: dict[str, str] = {}
        self.sent: list[str] = []
        p = mock.patch.object(lannoc_laps, "_laps_command_status", lambda _d, cid: self.status.get(cid, "queued"))
        p.start()
        self.addCleanup(p.stop)

    def dispatch(self, _d, _aid, _script, **kw):
        self.sent.append(kw["secret_values"][0])
        return {"ok": True, "command": {"cmd_id": f"c{len(self.sent)}"}}

    def rotate(self, status: str = "", account: str = "") -> str:
        """Rotates, answers with this status, and returns the password that was sent."""
        res = lannoc_laps.rotate_laps_password(self.d, "syn-pc", account_override=account, agents=[PC], dispatch_fn=self.dispatch)
        self.assertTrue(res["ok"], res)
        if status:
            self.status[f"c{len(self.sent)}"] = status
            lannoc_laps.get_laps_state(self.d)
        return self.sent[-1]

    def reveal(self) -> dict:
        return lannoc_laps.reveal_laps_password(self.d, "syn-pc")

    def store(self) -> dict:
        return json.loads((self.d / "laps_escrow_v30.json").read_text(encoding="utf-8"))


class KeptPasswordTests(_Base):
    def test_without_an_answer_both_passwords_stay(self) -> None:
        first, second = self.rotate("completed"), self.rotate("timed_out")
        res = self.reveal()
        self.assertEqual((res["password"], res["unconfirmed"], [o["password"] for o in res["older"]]), (first, False, [second]))
        self.status["c2"] = "completed"  # the answer came after all
        res = self.reveal()
        self.assertEqual((res["password"], res["older"]), (second, []))

    def test_the_first_rotation_without_an_answer(self) -> None:
        only = self.rotate("timed_out")
        self.assertTrue(lannoc_laps.get_laps_state(self.d)["endpoints"][0]["has_escrow"])
        self.assertEqual([o["password"] for o in self.reveal()["older"]], [only])

    def test_a_late_answer_does_not_bring_back_an_older_password(self) -> None:
        self.rotate("timed_out")
        time.sleep(0.01)
        newest = self.rotate("completed")
        self.status["c1"] = "completed"
        self.assertEqual(self.reveal()["password"], newest)

    def test_a_cancelled_rotation_does_not_wait_for_ever(self) -> None:
        first = self.rotate("completed")
        self.rotate("cancelled")
        res = self.reveal()
        self.assertEqual((res["password"], res["pending_password"], res["older"]), (first, "", []))

    def test_no_second_rotation_while_one_waits(self) -> None:
        self.rotate()
        res = lannoc_laps.rotate_laps_password(self.d, "syn-pc", agents=[PC], dispatch_fn=self.dispatch)
        self.assertEqual((res["ok"], res["error_key"], len(self.sent)), (False, "v86LapsPending", 1))

    def test_the_password_of_the_account_used_before_stays(self) -> None:
        old = self.rotate("completed", "Administrator")
        new = self.rotate("completed", "Järjestelmänvalvoja")
        res = self.reveal()
        self.assertEqual((res["account"], res["password"]), ("Järjestelmänvalvoja", new))
        self.assertEqual([(o["account"], o["password"]) for o in res["older"]], [("Administrator", old)])

    def test_saved_before_it_is_sent(self) -> None:
        def look(_d, _aid, _script, **kw):
            pend = self.store()["escrow"]["syn-pc"]["pending"]
            self.assertEqual(lannoc_laps._laps_decrypt(lannoc_laps._laps_master_key(self.d), pend["ciphertext"]), kw["secret_values"][0])
            return {"ok": False, "error": "refused"}
        self.assertFalse(lannoc_laps.rotate_laps_password(self.d, "syn-pc", agents=[PC], dispatch_fn=look)["ok"])
        self.assertEqual(self.store()["escrow"], {})

    def test_nothing_is_sent_with_a_damaged_or_missing_key(self) -> None:
        self.rotate("completed")
        for damage in (lambda p: p.write_text("short", encoding="ascii"), lambda p: p.unlink()):
            damage(self.d / "laps_master.key")
            for call in (self.rotate, self.reveal):
                with self.assertRaises(KeyedError) as no:
                    call()
                self.assertEqual(no.exception.key, "fileErrDamaged")
        self.assertEqual(len(self.sent), 1)

    def test_a_failed_automatic_rotation_waits_a_day(self) -> None:
        self.rotate("completed")
        due = time.time() + 40 * 86400
        with mock.patch.object(time, "time", lambda: due):
            self.assertEqual(lannoc_laps.rotate_due_laps_passwords(self.d, agents=[PC], dispatch_fn=self.dispatch)["rotated"], 1)
            self.status["c2"] = "failed"
            self.assertEqual(lannoc_laps.rotate_due_laps_passwords(self.d, agents=[PC], dispatch_fn=self.dispatch)["rotated"], 0)
        later = due + 86401
        self.assertEqual(lannoc_laps.rotate_due_laps_passwords(self.d, agents=[PC], dispatch_fn=self.dispatch, now_epoch=later)["rotated"], 1)


class BackupTests(_Base):
    def bundle(self, passphrase: str = "syn-pass") -> tuple[dict, str]:
        _, blob = offsite.build_snapshot_archive(self.d, {"nodes": [], "links": []}, passphrase)
        b = offsite.open_snapshot_archive(blob, passphrase)
        return b["files"]["laps_escrow_v30.json"], str((b.get("secret_keys") or {}).get("laps_master.key") or "")

    def test_on_a_new_server(self) -> None:
        pw = self.rotate("completed")
        saved, key = self.bundle()
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(lannoc_laps.restore_laps_escrow(Path(other), saved, key), 1)
            self.assertEqual(lannoc_laps.reveal_laps_password(Path(other), "syn-pc")["password"], pw)
            self.assertNotEqual((Path(other) / "laps_master.key").read_text(), key)
            self.assertNotIn(pw, (Path(other) / "laps_escrow_v30.json").read_text(encoding="utf-8"))

    def test_an_older_backup_does_not_replace_the_current_password(self) -> None:
        old = self.rotate("completed")
        saved, key = self.bundle()
        now = self.rotate("completed")
        for _ in range(2):
            lannoc_laps.restore_laps_escrow(self.d, saved, key)
        res = self.reveal()
        self.assertEqual((res["password"], [o["password"] for o in res["older"]]), (now, [old]))

    def test_a_backup_without_a_passphrase_has_no_key(self) -> None:
        pw = self.rotate("completed")
        saved, key = self.bundle("")
        self.assertEqual(key, "")
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(lannoc_laps.restore_laps_escrow(Path(other), saved, ""), 0)
        (self.d / "laps_escrow_v30.json").unlink()  # the same server still has its key
        self.assertEqual(lannoc_laps.restore_laps_escrow(self.d, saved, ""), 1)
        self.assertEqual(self.reveal()["password"], pw)


class VulnerabilityReportTests(_Base):
    def test_only_endpoints_with_a_list_count(self) -> None:
        with_list = {**PC, "inventory": {"software": [{"name": "7-Zip", "version": "23.01"}]}}
        res = lannoc_app_vulnerabilities.scan_fleet_cves(self.d, agents=[with_list, {**PC, "agent_id": "syn-silent"}])
        self.assertEqual((res["endpoints_scanned"], res["affected_endpoints"]), (1, 1))

    def test_an_old_report_is_made_anew(self) -> None:
        lannoc_app_vulnerabilities.scan_fleet_cves(self.d, agents=[])
        with mock.patch.object(lannoc_app_vulnerabilities, "scan_fleet_cves", return_value={"new": True}):
            self.assertNotIn("new", lannoc_app_vulnerabilities.get_cve_scan_report(self.d))
            with mock.patch.object(time, "time", lambda now=time.time(): now + 86401):
                self.assertEqual(lannoc_app_vulnerabilities.get_cve_scan_report(self.d), {"new": True})


class LimitedRoleTests(FleetCase):
    def test_microsoft_365_of_other_customers(self) -> None:
        save = "/api/v56/integrations/m365/save"
        for cid in ("syn-a", "syn-b"):
            self.assertEqual(self.call("POST", save, {"customer_id": cid, "tenant_id": "syn"})[0], 200)
        self.assertEqual(self.call("POST", save, {"customer_id": "syn-b", "tenant_id": "x"}, headers=AS_TECH)[0], 403)
        self.assertEqual(self.call("POST", save, {"customer_id": "syn-a", "tenant_id": "x"}, headers=AS_TECH)[0], 200)
        self.assertEqual(self.call("POST", "/api/v56/integrations/edr/save", {"vendor": "huntress"}, headers=AS_TECH)[0], 403)
        rows = self.call("GET", "/api/v56/integrations/summary", headers=AS_TECH)[1]["m365_tenants"]
        self.assertEqual([r["customer_id"] for r in rows], ["syn-a"])

    def test_a_portal_token_that_does_not_exist(self) -> None:
        st, res = self.call("POST", "/api/v56/portal/tokens/revoke", {"id": "pt_none"})
        self.assertEqual((st, res["error_key"]), (400, "v84ErrInvalidPortalTok"))


if __name__ == "__main__":
    unittest.main()
