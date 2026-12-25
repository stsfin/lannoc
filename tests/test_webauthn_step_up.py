#!/usr/bin/env python3
"""Passkey / YubiKey step-up (5.22.0): a software authenticator registers a credential and signs
assertions, and the server verifies them like a real ES256 / EdDSA / RS256 key. Forged, replayed,
cross-site and wrong-purpose ceremonies must all be refused."""

from __future__ import annotations

import _paths  # noqa: F401
import hashlib
import json
import pathlib
import secrets
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import lannoc_ed25519 as ED  # noqa: E402
import lannoc_rmm_endpoint_tools  # noqa: E402
import lannoc_stepup_policy  # noqa: E402
import lannoc_webauthn as WA  # noqa: E402

RP = "z9.example"
ORIGIN = f"https://{RP}"


def cbor(v) -> bytes:
    def head(major: int, n: int) -> bytes:
        if n < 24:
            return bytes([major << 5 | n])
        for info, size in ((24, 1), (25, 2), (26, 4), (27, 8)):
            if n < 1 << (8 * size):
                return bytes([major << 5 | info]) + n.to_bytes(size, "big")
        raise ValueError(n)
    if isinstance(v, bool):
        return bytes([0xF5 if v else 0xF4])
    if isinstance(v, int):
        return head(0, v) if v >= 0 else head(1, -1 - v)
    if isinstance(v, bytes):
        return head(2, len(v)) + v
    if isinstance(v, str):
        b = v.encode("utf-8")
        return head(3, len(b)) + b
    if isinstance(v, list):
        return head(4, len(v)) + b"".join(cbor(x) for x in v)
    if isinstance(v, dict):
        return head(5, len(v)) + b"".join(cbor(k) + cbor(x) for k, x in v.items())
    raise TypeError(v)


def der_int(x: int) -> bytes:
    b = x.to_bytes((x.bit_length() + 8) // 8, "big")  # leading 0 byte when the top bit is set
    return b"\x02" + bytes([len(b)]) + b


class SoftKey:
    """An ES256 authenticator in software."""

    def __init__(self) -> None:
        self.d = secrets.randbelow(WA.P256_N - 1) + 1
        self.q = WA.p256_mul(self.d, WA._G)
        self.cred_id = secrets.token_bytes(32)
        self.count = 0

    def cose(self) -> dict:
        return {1: 2, 3: -7, -1: 1, -2: self.q[0].to_bytes(32, "big"), -3: self.q[1].to_bytes(32, "big")}

    def sign(self, msg: bytes) -> bytes:
        e = int.from_bytes(hashlib.sha256(msg).digest(), "big")
        while True:
            k = secrets.randbelow(WA.P256_N - 1) + 1
            r = WA.p256_mul(k, WA._G)[0] % WA.P256_N
            s = pow(k, -1, WA.P256_N) * (e + r * self.d) % WA.P256_N
            if r and s:
                body = der_int(r) + der_int(s)
                return b"\x30" + bytes([len(body)]) + body

    def create(self, challenge: str, origin: str = ORIGIN, rp: str = RP) -> dict:
        cd = json.dumps({"type": "webauthn.create", "challenge": challenge, "origin": origin}).encode()
        ad = (hashlib.sha256(rp.encode()).digest() + bytes([0x41]) + (0).to_bytes(4, "big") + bytes(16)
              + len(self.cred_id).to_bytes(2, "big") + self.cred_id + cbor(self.cose()))
        return {"attestation_object": WA.b64url_encode(cbor({"fmt": "none", "attStmt": {}, "authData": ad})),
                "client_data_json": WA.b64url_encode(cd), "credential_id": WA.b64url_encode(self.cred_id)}

    def get(self, challenge: str, origin: str = ORIGIN, rp: str = RP, count: int | None = None) -> dict:
        self.count = self.count + 1 if count is None else count
        cd = json.dumps({"type": "webauthn.get", "challenge": challenge, "origin": origin}).encode()
        ad = hashlib.sha256(rp.encode()).digest() + bytes([0x05]) + self.count.to_bytes(4, "big")
        return {"credential_id": WA.b64url_encode(self.cred_id), "client_data_json": WA.b64url_encode(cd),
                "authenticator_data": WA.b64url_encode(ad), "signature": WA.b64url_encode(self.sign(ad + hashlib.sha256(cd).digest()))}


class WebAuthnStepUpTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="lannoc_5212_")
        self.d = pathlib.Path(self._tmp.name)
        self.key = SoftKey()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _register(self, key: SoftKey | None = None, **kw) -> dict:
        key = key or self.key
        ch = lannoc_stepup_policy.create_webauthn_challenge("create")["challenge"]
        r = key.create(ch, **kw)
        return lannoc_stepup_policy.register_passkey(self.d, "YubiKey 5C", r["attestation_object"], r["client_data_json"], r["credential_id"], rp_id=RP)

    def _start(self) -> str:
        res = lannoc_stepup_policy.issue_webauthn_stepup_challenge(self.d, rp_id=RP)
        self.assertTrue(res["ok"], res)
        return res["challenge"]

    def test_register_and_step_up_with_a_real_signature(self) -> None:
        reg = self._register()
        self.assertTrue(reg["ok"], reg)
        self.assertEqual(reg["passkey"]["public_key"]["alg"], -7)
        self.assertEqual(reg["passkey"]["rp_id"], RP)
        self.assertTrue(lannoc_stepup_policy.passkey_stepup_available(self.d))

        ch = self._start()
        ok = lannoc_stepup_policy.verify_webauthn_stepup_assertion(self.d, self.key.get(ch), expected_rp_id=RP)
        self.assertTrue(ok["ok"], ok)
        self.assertEqual(ok["sign_count"], 1)

        ch2 = self._start()
        self.assertTrue(lannoc_stepup_policy.verify_webauthn_stepup_assertion(self.d, self.key.get(ch2), expected_rp_id=RP)["ok"])

    def test_forged_replayed_and_misdirected_assertions_are_refused(self) -> None:
        self.assertTrue(self._register()["ok"])

        # Forged signature: right shape, wrong key
        ch = self._start()
        forged = SoftKey()
        forged.cred_id = self.key.cred_id
        res = lannoc_stepup_policy.verify_webauthn_stepup_assertion(self.d, forged.get(ch), expected_rp_id=RP)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_key"], "v87PkErrVerify")

        # Filler bytes as the signature (what the 5.21.0 test used)
        ch = self._start()
        a = self.key.get(ch)
        a["signature"] = WA.b64url_encode(b"\x30" * 64)
        self.assertFalse(lannoc_stepup_policy.verify_webauthn_stepup_assertion(self.d, a, expected_rp_id=RP)["ok"])

        # Replay of a good assertion
        ch = self._start()
        good = self.key.get(ch)
        self.assertTrue(lannoc_stepup_policy.verify_webauthn_stepup_assertion(self.d, good, expected_rp_id=RP)["ok"])
        self.assertFalse(lannoc_stepup_policy.verify_webauthn_stepup_assertion(self.d, good, expected_rp_id=RP)["ok"])

        # Another site (phishing origin) and another RP ID
        ch = self._start()
        self.assertFalse(lannoc_stepup_policy.verify_webauthn_stepup_assertion(self.d, self.key.get(ch, origin="https://evil.example"), expected_rp_id=RP)["ok"])
        ch = self._start()
        self.assertFalse(lannoc_stepup_policy.verify_webauthn_stepup_assertion(self.d, self.key.get(ch, rp="evil.example"), expected_rp_id=RP)["ok"])
        # The request came in on another host name than the key belongs to
        ch = self._start()
        self.assertFalse(lannoc_stepup_policy.verify_webauthn_stepup_assertion(self.d, self.key.get(ch), expected_rp_id="other.example")["ok"])

        # A registration challenge cannot be used to sign in
        ch = lannoc_stepup_policy.create_webauthn_challenge("create")["challenge"]
        self.assertFalse(lannoc_stepup_policy.verify_webauthn_stepup_assertion(self.d, self.key.get(ch), expected_rp_id=RP)["ok"])

        # Cloned key: the counter goes backwards
        ch = self._start()
        self.assertFalse(lannoc_stepup_policy.verify_webauthn_stepup_assertion(self.d, self.key.get(ch, count=1), expected_rp_id=RP)["ok"])

    def test_registration_is_checked(self) -> None:
        # Plain HTTP on a real host name, another origin, a used challenge, a made-up challenge
        self.assertFalse(self._register(origin=f"http://{RP}")["ok"])
        self.assertFalse(self._register(origin="https://evil.example")["ok"])
        ch = lannoc_stepup_policy.create_webauthn_challenge("create")["challenge"]
        r = self.key.create(ch)
        args = (r["attestation_object"], r["client_data_json"], r["credential_id"])
        self.assertTrue(lannoc_stepup_policy.register_passkey(self.d, "k", *args, rp_id=RP)["ok"])
        self.assertFalse(lannoc_stepup_policy.register_passkey(self.d, "k", *args, rp_id=RP)["ok"])
        r2 = SoftKey().create("made-up-challenge")
        self.assertFalse(lannoc_stepup_policy.register_passkey(self.d, "k", r2["attestation_object"], r2["client_data_json"], r2["credential_id"], rp_id=RP)["ok"])
        # The attested credential ID has to match the one the browser reported
        ch = lannoc_stepup_policy.create_webauthn_challenge("create")["challenge"]
        r3 = SoftKey().create(ch)
        self.assertFalse(lannoc_stepup_policy.register_passkey(self.d, "k", r3["attestation_object"], r3["client_data_json"], WA.b64url_encode(b"x" * 32), rp_id=RP)["ok"])
        # localhost works over plain HTTP, as in browsers
        ch = lannoc_stepup_policy.create_webauthn_challenge("create")["challenge"]
        r4 = SoftKey().create(ch, origin="http://localhost:8080", rp="localhost")
        self.assertTrue(lannoc_stepup_policy.register_passkey(self.d, "k", r4["attestation_object"], r4["client_data_json"], r4["credential_id"], rp_id="localhost")["ok"])

    def test_passkeys_from_before_5212_must_be_registered_again(self) -> None:
        pol = lannoc_stepup_policy.get_stepup_policy(self.d)["policy"]
        pol["passkeys"] = [{"id": "pk_old", "label": "Old", "credential_id": WA.b64url_encode(self.key.cred_id), "public_key_b64": ""}]
        lannoc_rmm_endpoint_tools._write_json(lannoc_stepup_policy._stepup_path(self.d), pol)
        self.assertFalse(lannoc_stepup_policy.passkey_stepup_available(self.d))
        self.assertEqual(lannoc_stepup_policy.issue_webauthn_stepup_challenge(self.d, rp_id=RP)["error_key"], "v87PkErrNoneForHost")
        ch = lannoc_stepup_policy.create_webauthn_challenge("get")["challenge"]
        res = lannoc_stepup_policy.verify_webauthn_stepup_assertion(self.d, self.key.get(ch), expected_rp_id=RP)
        self.assertEqual(res["error_key"], "v87PkErrReRegister")

    def test_eddsa_and_rs256_signatures(self) -> None:
        seed = secrets.token_bytes(32)
        pub = {"alg": -8, "x": ED.ed25519_public_key(seed).hex()}
        msg = b"authData||sha256(clientData)"
        self.assertTrue(WA.verify_signature(pub, msg, ED.ed25519_sign(seed, msg)))
        self.assertFalse(WA.verify_signature(pub, msg + b"!", ED.ed25519_sign(seed, msg)))

        def prime(bits: int) -> int:
            while True:
                c = secrets.randbits(bits) | (3 << (bits - 2)) | 1  # top two bits: the product has 2048 bits
                if all(pow(a, c - 1, c) == 1 for a in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)):
                    return c
        e = 65537
        while True:
            p_, q_ = prime(1024), prime(1024)
            if p_ != q_ and (p_ - 1) % e and (q_ - 1) % e:
                break
        n = p_ * q_
        dd = pow(e, -1, (p_ - 1) * (q_ - 1))
        k = (n.bit_length() + 7) // 8
        t = WA._SHA256_DIGEST_INFO + hashlib.sha256(msg).digest()
        em = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
        sig = pow(int.from_bytes(em, "big"), dd, n).to_bytes(k, "big")
        rpub = WA.cose_to_public_key({1: 3, 3: -257, -1: n.to_bytes(k, "big"), -2: e.to_bytes(3, "big")})
        self.assertTrue(WA.verify_signature(rpub, msg, sig))
        self.assertFalse(WA.verify_signature(rpub, msg + b"!", sig))

    def test_bad_keys_and_cbor_are_rejected(self) -> None:
        with self.assertRaises(WA.WebAuthnError):  # a point that is not on P-256
            WA.cose_to_public_key({1: 2, 3: -7, -1: 1, -2: (1).to_bytes(32, "big"), -3: (1).to_bytes(32, "big")})
        with self.assertRaises(WA.WebAuthnError):  # RSA under 2048 bits
            WA.cose_to_public_key({1: 3, 3: -257, -1: (2**1023 + 1).to_bytes(128, "big"), -2: b"\x01\x00\x01"})
        with self.assertRaises(WA.WebAuthnError):
            WA._cbor_decode(b"\x5f")  # indefinite-length byte string
        with self.assertRaises(WA.WebAuthnError):
            WA._cbor_decode(b"\x59\xff\xff")  # length past the end


if __name__ == "__main__":
    unittest.main()
