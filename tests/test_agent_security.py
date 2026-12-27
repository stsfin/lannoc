"""Batch 2 security tests: Python agents' ReplayGuard & TLS pin parity, plus refused-command reason delivery."""
from __future__ import annotations

import _paths  # noqa: F401
import hashlib
import hmac
import importlib.util
import json
import time
import unittest
from pathlib import Path

import z9_rmm_agent as R
from live_server import LiveServerCase

ROOT = Path(__file__).resolve().parent.parent


def _load_py_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _der_el(tag: int, body: bytes) -> bytes:
    n = len(body)
    if n < 0x80:
        hdr = bytes([tag, n])
    elif n < 0x100:
        hdr = bytes([tag, 0x81, n])
    else:
        hdr = bytes([tag, 0x82, (n >> 8) & 0xFF, n & 0xFF])
    return hdr + body


def _synthetic_cert(with_version: bool) -> tuple[bytes, bytes]:
    spki_el = _der_el(0x30, b"synthetic-public-key-info-bytes")
    tbs = b""
    if with_version:
        tbs += _der_el(0xA0, b"\x02\x01\x02")
    tbs += _der_el(0x02, b"\x01")
    tbs += _der_el(0x30, b"\x05\x00")
    tbs += _der_el(0x30, b"iss")
    tbs += _der_el(0x30, b"val")
    tbs += _der_el(0x30, b"sub")
    tbs += spki_el
    cert_body = _der_el(0x30, tbs) + _der_el(0x30, b"\x05\x00") + _der_el(0x03, b"\x00\x01")
    return _der_el(0x30, cert_body), spki_el


def _sign_hmac(key: str, payload: dict) -> str:
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hmac.new(key.encode("utf-8"), canon, hashlib.sha256).hexdigest()


class PythonAgentSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rmm_py = _load_py_module("z9_rmm_agent_mod", "modules/rmm/lannoc-rmm-agent.py")
        cls.probe_py = _load_py_module("z9_probe_agent_mod", "modules/rmm/lannoc-agent.py")

    def test_replay_guard_command_update_uninstall_cases(self) -> None:
        guard = self.rmm_py.ReplayGuard()
        key = "synthetic-signing-key"
        now = int(time.time())

        def make_env(payload: dict, sig: str | None = None) -> dict:
            return {"payload": payload, "signature": _sign_hmac(key, payload) if sig is None else sig}

        # Valid command -> accepted, replay with same nonce -> rejected
        cmd_p = {"agent_id": "ag_1", "cmd_id": "c1", "issued_at": now, "expires_at": now + 45, "nonce": "n1", "script": "echo ok"}
        cmd_env = make_env(cmd_p)
        self.assertEqual(guard.verify(key, "ag_1", cmd_env, "command")["cmd_id"], "c1")
        with self.assertRaisesRegex(ValueError, "nonce"):
            guard.verify(key, "ag_1", cmd_env, "command")

        # Wrong signature
        with self.assertRaisesRegex(ValueError, "signature"):
            guard.verify(key, "ag_1", make_env({**cmd_p, "nonce": "n2"}, sig="00" * 32), "command")

        # Tampered command after signing
        tampered = dict(cmd_env, payload={**cmd_p, "nonce": "n3", "script": "id"})
        with self.assertRaisesRegex(ValueError, "signature"):
            guard.verify(key, "ag_1", tampered, "command")

        # Expired command
        exp_p = {**cmd_p, "nonce": "n4", "issued_at": now - 60, "expires_at": now - 5}
        with self.assertRaisesRegex(ValueError, "expired"):
            guard.verify(key, "ag_1", make_env(exp_p), "command")

        # Excessive TTL (> 65s)
        ttl_p = {**cmd_p, "nonce": "n5", "issued_at": now, "expires_at": now + 120}
        with self.assertRaisesRegex(ValueError, "TTL"):
            guard.verify(key, "ag_1", make_env(ttl_p), "command")

        # Empty nonce
        empty_p = {**cmd_p, "nonce": ""}
        with self.assertRaisesRegex(ValueError, "nonce"):
            guard.verify(key, "ag_1", make_env(empty_p), "command")

        # Wrong agent_id
        other_p = {**cmd_p, "agent_id": "ag_other", "nonce": "n6"}
        with self.assertRaisesRegex(ValueError, "agent_id"):
            guard.verify(key, "ag_1", make_env(other_p), "command")

        # Update valid then replay rejected
        upd_p = {"agent_id": "ag_1", "version": "5.39.1", "download_url": "https://192.0.2.1/a", "sha256": "a" * 64, "issued_at": now, "expires_at": now + 40, "nonce": "u1"}
        upd_env = make_env(upd_p)
        self.assertEqual(guard.verify(key, "ag_1", upd_env, "update")["version"], "5.39.1")
        with self.assertRaisesRegex(ValueError, "nonce"):
            guard.verify(key, "ag_1", upd_env, "update")

        # Uninstall: wrong action rejected, valid accepted, replay rejected
        bad_un = {"action": "reboot", "agent_id": "ag_1", "issued_at": now, "expires_at": now + 40, "nonce": "un0"}
        with self.assertRaisesRegex(ValueError, "action"):
            guard.verify(key, "ag_1", make_env(bad_un), "uninstall")

        good_un = {"action": "uninstall", "agent_id": "ag_1", "issued_at": now, "expires_at": now + 40, "nonce": "un1"}
        good_un_env = make_env(good_un)
        self.assertEqual(guard.verify(key, "ag_1", good_un_env, "uninstall")["action"], "uninstall")
        with self.assertRaisesRegex(ValueError, "nonce"):
            guard.verify(key, "ag_1", good_un_env, "uninstall")

    def test_both_python_agents_verify_cert_and_spki_pins(self) -> None:
        for with_v3 in (True, False):
            cert, spki_el = _synthetic_cert(with_v3)
            cert_pin = hashlib.sha256(cert).hexdigest()
            spki_pin = hashlib.sha256(spki_el).hexdigest()
            bad_pin = "00" * 32

            # RMM Python agent _pin_ok
            self.assertTrue(self.rmm_py._pin_ok(cert, cert_pin))
            self.assertTrue(self.rmm_py._pin_ok(cert, spki_pin))
            self.assertFalse(self.rmm_py._pin_ok(cert, bad_pin))
            self.assertFalse(self.rmm_py._pin_ok(b"bad-der", spki_pin))

            # Network probe agent _spki_sha256_hex
            self.assertEqual(self.probe_py._spki_sha256_hex(cert), spki_pin)
            self.assertEqual(self.probe_py._spki_sha256_hex(b"bad-der"), "")


class RefusedCommandDeliveryTests(LiveServerCase):
    def test_refused_command_reason_reaches_server_and_operator(self) -> None:
        """When an agent refuses a command (-2 + stderr reason), the server records it and returns it to the operator."""
        tok = R.create_enrollment_token(self.d, allow_remote_exec=True)["enroll_token"]
        reg = R.register_rmm_agent(
            self.d,
            {"enroll_token": tok, "hostname": "sec-node.example.invalid", "os": "linux", "allow_remote_exec": True},
        )
        self.assertTrue(reg["ok"], reg)
        aid = reg["agent_id"]
        dispatched = R.dispatch_signed_command(self.d, aid, "echo hi", shell="bash", script_name="Test Refusal")
        self.assertTrue(dispatched["ok"], dispatched)
        cmd_id = dispatched.get("cmd_id") or (dispatched.get("command") or {}).get("cmd_id")
        self.assertTrue(cmd_id, dispatched)

        reason = "Zero-Trust verification rejected: Invalid Ed25519 command signature"
        st, res = self.call(
            "POST",
            "/api/v56/rmm-agent/command-result",
            {"cmd_id": cmd_id, "exit_code": -2, "stdout": "", "stderr": reason, "duration_ms": 0},
            token=False,
            headers={"Authorization": f"Bearer {reg['agent_token']}"},
        )
        self.assertEqual(st, 200, res)
        self.assertTrue(res.get("ok"))

        # Operator fetches command history -> sees failed, exit_code=-2, and the exact rejection reason.
        st, hist_res = self.call("GET", f"/api/v56/rmm-agent/commands/history?agent_id={aid}")
        self.assertEqual(st, 200, hist_res)
        cmd = next((c for c in (hist_res.get("commands") or []) if c.get("cmd_id") == cmd_id), None)
        self.assertIsNotNone(cmd, hist_res)
        self.assertEqual(cmd["status"], "failed")
        self.assertEqual(cmd["exit_code"], -2)
        self.assertIn("Invalid Ed25519 command signature", cmd["stderr"])


if __name__ == "__main__":
    unittest.main()
