"""Phase 30 Wave 1 comprehensive synthetic verification tests (30.1, 30.2, 30.3, 30.5)."""

from __future__ import annotations

import _paths  # noqa: F401
import base64
import hashlib
import json
import tempfile
import time
import unittest
from pathlib import Path

import lannoc_comstore
import lannoc_config_rules
import lannoc_patch_approval
import lannoc_ed25519 as ed
import lannoc_noc_pro as npro
import lannoc_cve_laps as p30
import lannoc_rmm_agent as rmm
import lannoc_stepup_policy as rfeat


class Phase30Wave1Tests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # ── 30.1 ComStore Real Dispatch ──────────────────────────────────────────
    def test_301_comstore_real_dispatch_win_and_linux(self) -> None:
        dispatched: list[dict] = []

        def fake_dispatch(dd, aid, script, shell="powershell", script_name="", timeout_sec=60, actor="admin"):
            dispatched.append({"aid": aid, "shell": shell, "script": script, "name": script_name})
            return {"ok": True, "command": {"cmd_id": f"cmd-{len(dispatched)}"}}

        agents = [
            {"agent_id": "ag-win", "os": "windows", "online": True},
            {"agent_id": "ag-lin", "os": "linux", "online": True},
        ]
        rec = lannoc_comstore.record_comstore_deployment(
            self.data_dir,
            "app-7zip",
            ["ag-win", "ag-lin"],
            actor="tester",
            dispatch_fn=fake_dispatch,
            agents_lookup_fn=lambda: agents,
        )
        self.assertEqual(rec["status"], "dispatched")
        self.assertEqual(rec["dispatched_count"], 2)
        self.assertEqual(len(dispatched), 2)
        self.assertIn("$wg install --id '7zip.7zip'", dispatched[0]["script"])
        self.assertEqual(dispatched[0]["shell"], "powershell")
        self.assertIn("apt-get install -y 'p7zip-full'", dispatched[1]["script"])
        self.assertEqual(dispatched[1]["shell"], "bash")

    # ── 30.1 WebAuthn / YubiKey Step-Up Verification ─────────────────────────
    # Full registration and signature checks live in test_webauthn_step_up.py.
    def test_301_webauthn_stepup_refuses_unverifiable_assertions(self) -> None:
        # Registration without a verifiable attestation is refused
        reg = rfeat.register_passkey(self.data_dir, "YubiKey 5C", "", "", "cred-yk-001", rp_id="z9.local")
        self.assertFalse(reg["ok"])
        self.assertFalse(rfeat.issue_webauthn_stepup_challenge(self.data_dir, rp_id="z9.local")["ok"])

        ch = rfeat.create_webauthn_challenge("get")["challenge"]
        b64u = lambda b: base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")
        cd = json.dumps({"type": "webauthn.get", "challenge": ch, "origin": "https://z9.local"}).encode("utf-8")
        ad = hashlib.sha256(b"z9.local").digest() + bytes([0x05]) + (1).to_bytes(4, "big")
        forged = rfeat.verify_webauthn_stepup_assertion(
            self.data_dir,
            {"credential_id": "cred-yk-001", "clientDataJSON": b64u(cd), "authenticatorData": b64u(ad), "signature": b64u(b"\x30" * 64)},
            expected_rp_id="z9.local",
        )
        self.assertFalse(forged["ok"])

    # ── 30.1 Scheduled Config Compliance & Auto Patch Approval ───────────────
    def test_301_scheduled_compliance_and_patch_approval(self) -> None:
        bdir = self.data_dir / "config_backups"
        bdir.mkdir(parents=True, exist_ok=True)
        (bdir / "core-sw1.cfg").write_text("hostname core-sw1\ntelnet server enable\n", encoding="utf-8")

        comp = lannoc_config_rules.run_scheduled_config_compliance(self.data_dir, now_epoch=time.time() + 100000)
        self.assertTrue(comp["ok"])
        self.assertEqual(comp["checked"], 1)
        self.assertEqual(comp["drift_count"], 1)

        # Auto patch approval installs only the approved updates, then deduplicates
        installed = []

        def fake_install(dd, aid, update_ids=None, actor="admin"):
            installed.append((aid, list(update_ids or [])))
            return {"ok": True, "command": {"cmd_id": f"pc-{len(installed)}"}}

        agents = [{
            "agent_id": "ag-1",
            "os": "windows",
            "online": True,
            "blocked_updates": ["KB5000003"],
            "telemetry": {"available_updates": [
                {"id": "KB5044285", "kb": "KB5044285", "severity": "security", "age_days": 5},
                {"id": "KB5000002", "kb": "KB5000002", "severity": "optional", "age_days": 5},
                {"id": "KB5000003", "kb": "KB5000003", "severity": "security", "age_days": 5},
            ]},
        }]
        r1 = lannoc_patch_approval.run_auto_patch_approval(self.data_dir, agents=agents, install_fn=fake_install)
        self.assertEqual(r1["dispatched_endpoints"], 1)
        self.assertEqual(installed, [("ag-1", ["KB5044285"])])
        # Re-run immediately should deduplicate (0 new dispatches)
        r2 = lannoc_patch_approval.run_auto_patch_approval(self.data_dir, agents=agents, install_fn=fake_install)
        self.assertEqual(r2["dispatched_endpoints"], 0)

        # User-created rule must win over built-in Auto-Approve Security fallback
        lannoc_patch_approval.upsert_patch_policy(self.data_dir, {
            "id": "pol-user-hold-sec",
            "name": "Manual review for Security",
            "categories": ["security"],
            "action": "manual",
            "delay_days": 0,
            "enabled": True,
        })
        dec_user = lannoc_patch_approval.evaluate_patch_item(self.data_dir, {"kb": "KB9999999", "category": "security", "os": "windows", "age_days": 10})
        self.assertEqual(dec_user["decision"], "manual")
        self.assertEqual(dec_user["policy_id"], "pol-user-hold-sec")
        # Reordering built-in above user rule makes built-in win (first match wins)
        lannoc_patch_approval.reorder_patch_policies(self.data_dir, ["pol-security-auto", "pol-user-hold-sec"])
        dec_reord = lannoc_patch_approval.evaluate_patch_item(self.data_dir, {"kb": "KB9999999", "category": "security", "os": "windows", "age_days": 10})
        self.assertEqual(dec_reord["decision"], "approve")
        self.assertEqual(dec_reord["policy_id"], "pol-security-auto")
        # After a manual reorder, a newly added user rule still lands above the built-in rules,
        # and editing a rule keeps its place.
        lannoc_patch_approval.upsert_patch_policy(self.data_dir, {"id": "pol-user-new", "name": "Decline drivers", "categories": ["driver"], "action": "decline", "enabled": True})
        ids = [p["id"] for p in lannoc_patch_approval.get_patch_enterprise_state(self.data_dir)["policies"]]
        self.assertLess(ids.index("pol-user-new"), ids.index("pol-feature-hold"))
        self.assertLess(ids.index("pol-security-auto"), ids.index("pol-user-hold-sec"))
        lannoc_patch_approval.upsert_patch_policy(self.data_dir, {"id": "pol-user-hold-sec", "name": "Manual review for Security (edited)", "categories": ["security"], "action": "manual", "enabled": True})
        ids2 = [p["id"] for p in lannoc_patch_approval.get_patch_enterprise_state(self.data_dir)["policies"]]
        self.assertEqual(ids.index("pol-user-hold-sec"), ids2.index("pol-user-hold-sec"))

    # ── 30.1 Custom SNMP OID / TCP Polling ───────────────────────────────────
    def test_301_custom_probes_snmp_decoder_and_poll(self) -> None:
        # Construct valid BER SNMPv2c GetResponse with Gauge32 = 97
        vb = npro._ber_tlv(0x30, npro._encode_oid("1.3.6.1.2.1.33.1.2.4.0") + npro._ber_tlv(0x42, bytes([97])))
        pdu = npro._ber_tlv(
            0xA2,
            npro._ber_tlv(0x02, b"\x01") + npro._ber_tlv(0x02, b"\x00") + npro._ber_tlv(0x02, b"\x00") + npro._ber_tlv(0x30, vb),
        )
        pkt = npro._ber_tlv(0x30, npro._ber_tlv(0x02, b"\x01") + npro._ber_tlv(0x04, b"public") + pdu)
        self.assertEqual(npro._decode_snmp_numeric_response(pkt), 97.0)

        sv = npro.save_custom_probe(self.data_dir, {
            "name": "UPS Load", "host": "192.168.50.10", "kind": "snmp_oid",
            "oid": "1.3.6.1.2.1.33.1.4.4.1.5.1", "warn_threshold": 80, "crit_threshold": 95, "sustained_min": 5,
        })
        self.assertTrue(sv["ok"])
        t0 = 1_700_000_000.0
        p1 = npro.poll_all_custom_probes(self.data_dir, snmp_fn=lambda h, c, o: 97.0, now_epoch=t0)
        self.assertEqual(p1["updated"], 1)
        self.assertEqual(p1["probes"][0]["state"], "pending_breach")
        p2 = npro.poll_all_custom_probes(self.data_dir, snmp_fn=lambda h, c, o: 97.0, now_epoch=t0 + 360)
        self.assertEqual(p2["probes"][0]["state"], "critical")

    # ── 30.2 Asymmetric Ed25519 RMM Command Signing ──────────────────────────
    def test_302_ed25519_rfc8032_and_rmm_command_signing(self) -> None:
        # RFC 8032 Test Vector 1
        sk1 = "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"
        pk1 = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
        sig1 = "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
        self.assertEqual(ed.ed25519_public_key(bytes.fromhex(sk1)).hex(), pk1)
        self.assertEqual(ed.ed25519_sign_hex(sk1, b""), sig1)
        self.assertTrue(ed.ed25519_verify_hex(pk1, b"", sig1))

        # Public info must NEVER leak private_hex
        pub_info = ed.get_ed25519_public_info(self.data_dir)
        self.assertTrue(pub_info["ok"])
        self.assertEqual(len(pub_info["public_key"]), 64)
        self.assertNotIn("private_hex", pub_info)

        # Enroll agent & dispatch command -> verify ed25519_sig on delivered envelope
        tok = rmm.create_enrollment_token(self.data_dir, label="ed-test", allow_remote_exec=True)["token"]
        reg = rmm.register_rmm_agent(self.data_dir, {"enroll_token": tok, "hostname": "ed-host", "os": "windows", "arch": "x86_64", "allow_remote_exec": True})
        self.assertTrue(reg["ok"])
        self.assertEqual(reg["ed25519_pubkey"], pub_info["public_key"])

        aid = reg["agent_id"]
        rmm.dispatch_signed_command(self.data_dir, aid, "Write-Output 'hi'", shell="powershell")
        tel = rmm.ingest_agent_telemetry(self.data_dir, aid, {"cpu_pct": 10})
        self.assertEqual(tel["ed25519_pubkey"], pub_info["public_key"])
        self.assertGreaterEqual(len(tel["commands"]), 1)
        env = next(c for c in tel["commands"] if "Write-Output 'hi'" in c["payload"]["script"])
        self.assertEqual(env["alg"], "Ed25519+HMAC-SHA256")
        canonical = json.dumps(env["payload"], sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        self.assertTrue(ed.ed25519_verify_hex(pub_info["public_key"], canonical, env["ed25519_sig"]))
        # Tampered payload must fail Ed25519 verification
        self.assertFalse(ed.ed25519_verify_hex(pub_info["public_key"], canonical + b" ", env["ed25519_sig"]))

    # ── 30.3 Automated CVE Scanner & 1-Click Patch ───────────────────────────
    def test_303_cve_scanner_and_patch_dispatch(self) -> None:
        agents = [
            {
                "agent_id": "ag-win1",
                "hostname": "WKSTN-01",
                "os": "windows",
                "inventory": {
                    "software": [
                        {"name": "7-Zip 23.01 (x64)", "version": "23.01"},
                        {"name": "Google Chrome", "version": "120.0.6099.109"},
                        {"name": "VLC media player", "version": "3.0.21"},  # already fixed!
                    ]
                },
            },
            {
                "agent_id": "ag-lin1",
                "hostname": "SRV-LIN-01",
                "os": "linux",
                "inventory": {"software": [{"name": "openssh-server", "version": "1:9.6p1-3ubuntu13"}]},
            },
        ]
        rep = p30.scan_fleet_cves(self.data_dir, agents=agents)
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["affected_endpoints"], 1)  # a distribution package may already hold the fix
        cves = {f["cve"] for f in rep["findings"]}
        self.assertIn("CVE-2024-11477", cves)
        self.assertIn("CVE-2024-7971", cves)
        self.assertIn("CVE-2024-6387", cves)
        self.assertNotIn("CVE-2024-46461", cves)  # VLC 3.0.21 is patched!

        sent = []
        res = p30.patch_vulnerable_app(
            self.data_dir,
            "ag-win1",
            "CVE-2024-11477",
            actor="secops",
            agents=agents,
            dispatch_fn=lambda dd, aid, scr, **kw: (sent.append((aid, scr)), {"ok": True, "command": {"cmd_id": "p1"}})[1],
        )
        self.assertTrue(res["ok"])
        self.assertIn("'7zip.7zip'", sent[0][1])
        self.assertIn("upgrade --id $id --exact", sent[0][1])

    # ── 30.5 Zero-Trust Built-In LAPS ────────────────────────────────────────
    def test_305_laps_rotate_encrypt_redaction_reveal_and_audit(self) -> None:
        agents = [{"agent_id": "ag-w1", "hostname": "FINANCE-PC", "os": "windows", "online": True}]
        dispatched = []
        statuses: dict[str, str] = {}
        orig_status = p30._laps_command_status
        p30._laps_command_status = lambda dd, cid: statuses.get(cid, "queued")
        self.addCleanup(setattr, p30, "_laps_command_status", orig_status)

        def disp(cid):
            def _d(dd, aid, scr, **kw):
                dispatched.append((scr, kw))
                return {"ok": True, "command": {"cmd_id": cid}}
            return _d

        rot = p30.rotate_laps_password(self.data_dir, "ag-w1", actor="admin", agents=agents, dispatch_fn=disp("l1"))
        self.assertTrue(rot["ok"])
        self.assertTrue(rot["pending"])
        self.assertIn("Set-LocalUser -Name 'Administrator'", dispatched[0][0])
        # The password is named as a secret so command lists and history show "********" instead
        pw1 = dispatched[0][1]["secret_values"][0]
        self.assertIn(pw1, dispatched[0][0])

        # List endpoint must NEVER expose plaintext password or ciphertext
        st = p30.get_laps_state(self.data_dir)
        self.assertEqual(len(st["endpoints"]), 1)
        ep = st["endpoints"][0]
        self.assertTrue(ep["has_escrow"])
        self.assertTrue(ep["pending"])
        self.assertNotIn("password", ep)
        self.assertNotIn("ciphertext", ep)

        # Before the endpoint confirms, reveal gives the new password but flags it as unconfirmed
        rev0 = p30.reveal_laps_password(self.data_dir, "ag-w1", actor="admin", reason="check")
        self.assertEqual(rev0["password"], pw1)
        self.assertTrue(rev0["unconfirmed"])

        # The endpoint ran it: the password is promoted into the escrow
        statuses["l1"] = "completed"
        rev = p30.reveal_laps_password(self.data_dir, "ag-w1", actor="admin", reason="Break-glass recovery")
        self.assertTrue(rev["ok"])
        self.assertEqual(rev["password"], pw1)
        self.assertFalse(rev["unconfirmed"])
        self.assertGreaterEqual(len(pw1), 20)

        # A second rotation that fails on the endpoint keeps the first password escrowed
        p30.rotate_laps_password(self.data_dir, "ag-w1", actor="admin", agents=agents, dispatch_fn=disp("l2"))
        pw2 = dispatched[1][1]["secret_values"][0]
        mid = p30.reveal_laps_password(self.data_dir, "ag-w1", actor="admin", reason="mid-rotation")
        self.assertEqual((mid["password"], mid["pending_password"]), (pw1, pw2))
        statuses["l2"] = "failed"
        after = p30.reveal_laps_password(self.data_dir, "ag-w1", actor="admin", reason="after failure")
        self.assertEqual(after["password"], pw1)
        self.assertEqual(after["pending_password"], "")
        self.assertEqual(p30.get_laps_state(self.data_dir)["endpoints"][0]["last_error"], "rotation_failed")

        # Ensure plaintext password does NOT appear on disk in escrow file or audit chain!
        escrow_raw = (self.data_dir / "laps_escrow_v30.json").read_text(encoding="utf-8")
        self.assertNotIn(pw1, escrow_raw)
        self.assertNotIn(pw2, escrow_raw)
        audit_raw = (self.data_dir / "compliance_audit_chain.jsonl").read_text(encoding="utf-8")
        self.assertIn("laps.reveal", audit_raw)
        self.assertNotIn(pw1, audit_raw)

        # Auto-rotation triggers once expired
        due = p30.rotate_due_laps_passwords(
            self.data_dir,
            agents=agents,
            dispatch_fn=disp("l3"),
            now_epoch=time.time() + 40 * 86400,
        )
        self.assertEqual(due["rotated"], 1)
        # ...and not again while that rotation still waits for the endpoint
        again = p30.rotate_due_laps_passwords(
            self.data_dir, agents=agents, dispatch_fn=disp("l4"), now_epoch=time.time() + 80 * 86400,
        )
        self.assertEqual(again["rotated"], 0)

    # ── 30.2 server key file is never silently replaced ──────────────────────
    def test_302_unreadable_ed25519_key_file_is_not_replaced(self) -> None:
        kp = ed.get_or_create_ed25519_keypair(self.data_dir)
        self.assertEqual(ed.get_or_create_ed25519_keypair(self.data_dir)["public_hex"], kp["public_hex"])
        key_file = self.data_dir / "rmm_ed25519_key.json"
        key_file.write_text("{broken", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            ed.get_or_create_ed25519_keypair(self.data_dir)
        self.assertEqual(key_file.read_text(encoding="utf-8"), "{broken")


if __name__ == "__main__":
    unittest.main()
