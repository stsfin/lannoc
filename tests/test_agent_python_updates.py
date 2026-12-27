"""Batch 9 shared tests for both Python agents: certificate pinning, wrong-SHA-256 update, interrupted update, and syntax floor."""
from __future__ import annotations

import _paths  # noqa: F401
import ast
import hashlib
import http.server
import importlib.util
import os
import shutil
import socketserver
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
RMM_AGENT_PATH = ROOT / "modules" / "rmm" / "lannoc-rmm-agent.py"
PROBE_AGENT_PATH = ROOT / "modules" / "rmm" / "lannoc-agent.py"


def _load_copy(src: Path, dest: Path, name: str):
    shutil.copy2(src, dest)
    spec = importlib.util.spec_from_file_location(name, str(dest))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _der_tlv(tag: int, body: bytes) -> bytes:
    n = len(body)
    if n < 128:
        ln = bytes([n])
    elif n < 256:
        ln = bytes([0x81, n])
    else:
        ln = bytes([0x82, n >> 8, n & 0xFF])
    return bytes([tag]) + ln + body


def _synthetic_der_cert(spki_payload: bytes) -> tuple[bytes, bytes]:
    spki = _der_tlv(0x30, spki_payload)
    tbs = (
        _der_tlv(0xA0, _der_tlv(0x02, b"\x02"))  # v3
        + _der_tlv(0x02, b"\x01")                # serial
        + _der_tlv(0x30, b"\x05\x00")            # sig alg
        + _der_tlv(0x30, b"")                    # issuer
        + _der_tlv(0x30, b"")                    # validity
        + _der_tlv(0x30, b"")                    # subject
        + spki
    )
    cert = _der_tlv(0x30, _der_tlv(0x30, tbs) + _der_tlv(0x30, b"") + _der_tlv(0x03, b"\x00"))
    return cert, spki


class _ScriptServer:
    """Tiny local HTTP server serving a configurable payload (normal, wrong body, or truncated mid-transfer)."""

    def __init__(self) -> None:
        self.payload = b""
        self.truncate_after: int | None = None
        parent = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                data = parent.payload
                if parent.truncate_after is not None:
                    # Claim full Content-Length, send only a prefix, and abruptly close the socket.
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data[: parent.truncate_after])
                    self.wfile.flush()
                    self.close_connection = True
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, fmt: str, *args: object) -> None:
                pass

        self._srv = socketserver.TCPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._srv.server_address[1]}"
        self._thread = threading.Thread(target=self._srv.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._srv.shutdown()
        self._srv.server_close()


class TestPythonAgentsShared(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="z9-py-agent-test-"))
        self.srv = _ScriptServer()

    def tearDown(self) -> None:
        self.srv.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_both_agents_verify_cert_and_spki_pins(self) -> None:
        rmm = _load_copy(RMM_AGENT_PATH, self.tmp / "rmm_pin.py", "z9_rmm_pin_mod")
        probe = _load_copy(PROBE_AGENT_PATH, self.tmp / "probe_pin.py", "z9_probe_pin_mod")
        cert, spki = _synthetic_der_cert(b"synthetic-public-key-bytes-for-pin-check")
        cert_sha = hashlib.sha256(cert).hexdigest()
        spki_sha = hashlib.sha256(spki).hexdigest()
        wrong_sha = "0" * 64

        self.assertTrue(rmm._pin_ok(cert, cert_sha))
        self.assertTrue(rmm._pin_ok(cert, spki_sha))
        self.assertFalse(rmm._pin_ok(cert, wrong_sha))
        self.assertFalse(rmm._pin_ok(b"\x30\x01", spki_sha))

        self.assertEqual(probe._spki_sha256_hex(cert), spki_sha)
        self.assertEqual(probe._spki_sha256_hex(b"\x30\x01"), "")

    def test_both_agents_reject_wrong_sha256_without_touching_file(self) -> None:
        rmm_copy = self.tmp / "rmm_bad_sha.py"
        probe_copy = self.tmp / "probe_bad_sha.py"
        rmm = _load_copy(RMM_AGENT_PATH, rmm_copy, "z9_rmm_badsha_mod")
        probe = _load_copy(PROBE_AGENT_PATH, probe_copy, "z9_probe_badsha_mod")
        rmm_orig = rmm_copy.read_bytes()
        probe_orig = probe_copy.read_bytes()

        self.srv.payload = b"print('tampered')\n"
        self.srv.truncate_after = None
        wrong_sha = hashlib.sha256(b"different-payload").hexdigest()

        with self.assertRaises(IOError):
            rmm.self_update(rmm.Client(self.srv.url), "/api/v56/script", wrong_sha)
        self.assertEqual(rmm_copy.read_bytes(), rmm_orig)

        self.assertFalse(probe._maybe_self_update(self.srv.url, wrong_sha))
        self.assertEqual(probe_copy.read_bytes(), probe_orig)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir() if p.name != "__pycache__"), ["probe_bad_sha.py", "rmm_bad_sha.py"])

    def test_both_agents_survive_truncated_and_interrupted_updates(self) -> None:
        rmm_copy = self.tmp / "rmm_cut.py"
        probe_copy = self.tmp / "probe_cut.py"
        rmm = _load_copy(RMM_AGENT_PATH, rmm_copy, "z9_rmm_cut_mod")
        probe = _load_copy(PROBE_AGENT_PATH, probe_copy, "z9_probe_cut_mod")
        rmm_orig = rmm_copy.read_bytes()
        probe_orig = probe_copy.read_bytes()

        full_body = b"# valid updated agent\n" + b"x = 1\n" * 400
        expected_sha = hashlib.sha256(full_body).hexdigest()

        # 1. Connection cut off mid-download: both refuse and leave files intact.
        self.srv.payload = full_body
        self.srv.truncate_after = 64
        with self.assertRaises(Exception):
            rmm.self_update(rmm.Client(self.srv.url), "/api/v56/script", expected_sha)
        self.assertEqual(rmm_copy.read_bytes(), rmm_orig)

        self.assertFalse(probe._maybe_self_update(self.srv.url, expected_sha))
        self.assertEqual(probe_copy.read_bytes(), probe_orig)

        # 2. Failure during atomic os.replace: both clean up temp files and keep originals.
        self.srv.truncate_after = None
        with mock.patch("os.replace", side_effect=OSError("simulated disk full")):
            with self.assertRaises(OSError):
                rmm.self_update(rmm.Client(self.srv.url), "/api/v56/script", expected_sha)
            self.assertFalse(probe._maybe_self_update(self.srv.url, expected_sha))
        self.assertEqual(rmm_copy.read_bytes(), rmm_orig)
        self.assertEqual(probe_copy.read_bytes(), probe_orig)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir() if p.name != "__pycache__"), ["probe_cut.py", "rmm_cut.py"])

    def test_both_agents_apply_valid_update_and_are_idempotent(self) -> None:
        rmm_copy = self.tmp / "rmm_ok.py"
        probe_copy = self.tmp / "probe_ok.py"
        rmm = _load_copy(RMM_AGENT_PATH, rmm_copy, "z9_rmm_ok_mod")
        probe = _load_copy(PROBE_AGENT_PATH, probe_copy, "z9_probe_ok_mod")

        new_body = b"#!/usr/bin/env python3\nUPDATED = True\n"
        new_sha = hashlib.sha256(new_body).hexdigest()
        self.srv.payload = new_body
        self.srv.truncate_after = None

        self.assertTrue(rmm.self_update(rmm.Client(self.srv.url), "/api/v56/script", new_sha))
        self.assertEqual(rmm_copy.read_bytes(), new_body)
        # Re-running with same SHA-256 is a no-op.
        self.assertFalse(rmm.self_update(rmm.Client(self.srv.url), "/api/v56/script", new_sha))

        self.assertTrue(probe._maybe_self_update(self.srv.url, new_sha))
        self.assertEqual(probe_copy.read_bytes(), new_body)
        self.assertFalse(probe._maybe_self_update(self.srv.url, new_sha))

    def test_python_version_floor_compatibility(self) -> None:
        rmm_src = RMM_AGENT_PATH.read_text(encoding="utf-8")
        probe_src = PROBE_AGENT_PATH.read_text(encoding="utf-8")
        # RMM Python agent promises Python 3.6+: no capture_output= (3.7+), no walrus := (3.8+), no match (3.10+).
        rmm_tree = ast.parse(rmm_src)
        for node in ast.walk(rmm_tree):
            self.assertNotIsInstance(node, ast.NamedExpr, "lannoc-rmm-agent.py must stay Python 3.6 compatible (no :=)")
            if hasattr(ast, "Match"):
                self.assertNotIsInstance(node, ast.Match, "lannoc-rmm-agent.py must stay Python 3.6 compatible (no match)")
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    self.assertNotEqual(kw.arg, "capture_output", "capture_output= requires Python 3.7+")
        # Probe agent promises Python 3.8+: uses future annotations and no match (3.10+).
        self.assertIn("from __future__ import annotations", probe_src)
        probe_tree = ast.parse(probe_src)
        if hasattr(ast, "Match"):
            for node in ast.walk(probe_tree):
                self.assertNotIsInstance(node, ast.Match, "lannoc-agent.py must stay Python 3.8 compatible (no match)")


if __name__ == "__main__":
    unittest.main()
