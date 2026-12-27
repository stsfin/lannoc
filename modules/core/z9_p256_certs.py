"""Keys, signatures and certificates on the curve P-256 in plain Python: DER and PEM, the certificate request, self-signed certificates and the
fingerprint that agents know the server by. Z9 has no library for them, so this is used for HTTPS, Let's Encrypt, the private CA and passkeys."""
from __future__ import annotations

import base64
import datetime
import hashlib
import json
import re
import secrets


P256_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
P256_A = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFC
P256_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
P256_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
P256_GX = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
P256_GY = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5


def p256_add(p1: tuple[int, int] | None, p2: tuple[int, int] | None) -> tuple[int, int] | None:
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2:
        if (y1 + y2) % P256_P == 0:
            return None
        lam = ((3 * x1 * x1 + P256_A) * pow(2 * y1, -1, P256_P)) % P256_P
    else:
        lam = ((y2 - y1) * pow(x2 - x1, -1, P256_P)) % P256_P
    x3 = (lam * lam - x1 - x2) % P256_P
    y3 = (lam * (x1 - x3) - y1) % P256_P
    return (x3, y3)


def p256_mul(k: int, pt: tuple[int, int] = (P256_GX, P256_GY)) -> tuple[int, int] | None:
    k = k % P256_N
    res: tuple[int, int] | None = None
    addend: tuple[int, int] | None = pt
    while k > 0:
        if k & 1:
            res = p256_add(res, addend)
        addend = p256_add(addend, addend)
        k >>= 1
    return res


def generate_p256_key() -> tuple[int, int, int]:
    """Generate a new NIST P-256 keypair -> (d, x, y)."""
    while True:
        d = 1 + secrets.randbelow(P256_N - 1)
        pub = p256_mul(d)
        if pub is not None:
            return (d, pub[0], pub[1])


def p256_sign_rs(d: int, data: bytes) -> tuple[int, int]:
    """Sign data with SHA-256 + ECDSA P-256 -> (r, s) with low-S normalization."""
    z = int.from_bytes(hashlib.sha256(data).digest(), "big")
    while True:
        k = 1 + secrets.randbelow(P256_N - 1)
        pt = p256_mul(k)
        if pt is None:
            continue
        r = pt[0] % P256_N
        if r == 0:
            continue
        s = (pow(k, -1, P256_N) * (z + r * d)) % P256_N
        if s == 0:
            continue
        if s > P256_N // 2:
            s = P256_N - s
        return (r, s)


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def der_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def der_tlv(tag: int, body: bytes) -> bytes:
    return bytes([tag]) + der_len(len(body)) + body


def der_seq(*items: bytes) -> bytes:
    return der_tlv(0x30, b"".join(items))


def der_set(*items: bytes) -> bytes:
    return der_tlv(0x31, b"".join(items))


def der_int(val: int) -> bytes:
    if val == 0:
        return der_tlv(0x02, b"\x00")
    b = val.to_bytes((val.bit_length() + 7) // 8, "big")
    if b[0] & 0x80:
        b = b"\x00" + b
    return der_tlv(0x02, b)


def der_octets(data: bytes) -> bytes:
    return der_tlv(0x04, data)


def der_bitstr(data: bytes) -> bytes:
    return der_tlv(0x03, b"\x00" + data)


def der_oid(oid_str: str) -> bytes:
    parts = [int(p) for p in oid_str.split(".")]
    out = bytearray([40 * parts[0] + parts[1]])
    for p in parts[2:]:
        if p == 0:
            out.append(0)
        else:
            chunks = []
            while p:
                chunks.append(p & 0x7F)
                p >>= 7
            chunks.reverse()
            for i, c in enumerate(chunks):
                out.append(c | (0x80 if i < len(chunks) - 1 else 0))
    return der_tlv(0x06, bytes(out))


def der_utf8(text: str) -> bytes:
    return der_tlv(0x0C, text.encode("utf-8"))


def der_ia5(text: str) -> bytes:
    return der_tlv(0x16, text.encode("ascii"))


def pem_encode(label: str, der: bytes) -> str:
    b64 = base64.b64encode(der).decode("ascii")
    lines = [b64[i : i + 64] for i in range(0, len(b64), 64)]
    return f"-----BEGIN {label}-----\n" + "\n".join(lines) + f"\n-----END {label}-----\n"


def pem_decode_first(pem_text: str) -> bytes:
    m = re.search(
        r"-----BEGIN [^-]+-----\s*([A-Za-z0-9+/=\r\n]+?)\s*-----END [^-]+-----",
        pem_text or "",
    )
    if not m:
        raise ValueError("No valid PEM block found")
    return base64.b64decode(re.sub(r"\s+", "", m.group(1)))


def p256_private_key_to_pem(d: int, x: int, y: int) -> str:
    """Encode a NIST P-256 private key as PKCS#8 PEM (-----BEGIN PRIVATE KEY-----)."""
    d_bytes = d.to_bytes(32, "big")
    pub_bytes = b"\x04" + x.to_bytes(32, "big") + y.to_bytes(32, "big")
    ec_priv = der_seq(
        der_int(1),
        der_octets(d_bytes),
        der_tlv(0xA1, der_bitstr(pub_bytes)),
    )
    alg_id = der_seq(der_oid("1.2.840.10045.2.1"), der_oid("1.2.840.10045.3.1.7"))
    pkcs8 = der_seq(der_int(0), alg_id, der_octets(ec_priv))
    return pem_encode("PRIVATE KEY", pkcs8)


def load_p256_private_key_from_pem(pem_text: str) -> tuple[int, int, int]:
    """Load a PKCS#8 P-256 private key PEM generated by p256_private_key_to_pem."""
    der = pem_decode_first(pem_text)
    # Locate the 32-byte OCTET STRING (0x04 0x20 <32 bytes>) inside ECPrivateKey
    idx = der.find(b"\x02\x01\x01\x04\x20")
    if idx < 0:
        raise ValueError("Unsupported or non-P-256 PKCS#8 private key")
    d_bytes = der[idx + 5 : idx + 37]
    if len(d_bytes) != 32:
        raise ValueError("Invalid P-256 private scalar length")
    d = int.from_bytes(d_bytes, "big")
    pub = p256_mul(d)
    if pub is None:
        raise ValueError("Invalid P-256 private scalar")
    return (d, pub[0], pub[1])


def p256_jwk(x: int, y: int) -> dict[str, str]:
    return {
        "crv": "P-256",
        "kty": "EC",
        "x": b64u(x.to_bytes(32, "big")),
        "y": b64u(y.to_bytes(32, "big")),
    }


def p256_jwk_thumbprint(x: int, y: int) -> str:
    jwk = p256_jwk(x, y)
    canon = json.dumps(jwk, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return b64u(hashlib.sha256(canon).digest())


def build_p256_csr_der(domains: list[str], d: int, x: int, y: int) -> bytes:
    """Build a standards-compliant PKCS#10 DER CSR with SubjectAltName DNS entries."""
    clean = [dom.strip().lower().rstrip(".") for dom in domains if dom and dom.strip()]
    if not clean:
        raise ValueError("At least one domain is required for CSR")
    cn = clean[0]
    subject = der_seq(der_set(der_seq(der_oid("2.5.4.3"), der_utf8(cn))))
    pub_bytes = b"\x04" + x.to_bytes(32, "big") + y.to_bytes(32, "big")
    spki = der_seq(
        der_seq(der_oid("1.2.840.10045.2.1"), der_oid("1.2.840.10045.3.1.7")),
        der_bitstr(pub_bytes),
    )
    san_entries = b"".join(der_tlv(0x82, dom.encode("ascii")) for dom in clean)
    san_ext = der_seq(der_oid("2.5.29.17"), der_octets(der_seq(san_entries)))
    ext_req = der_seq(der_oid("1.2.840.113549.1.9.14"), der_set(der_seq(san_ext)))
    attrs = der_tlv(0xA0, ext_req)
    cri = der_seq(der_int(0), subject, spki, attrs)
    r, s = p256_sign_rs(d, cri)
    sig_der = der_seq(der_int(r), der_int(s))
    sig_alg = der_seq(der_oid("1.2.840.10045.4.3.2"))
    return der_seq(cri, sig_alg, der_bitstr(sig_der))


def generate_self_signed_p256_cert(
    domains: list[str],
    days: int = 90,
    key: tuple[int, int, int] | None = None,
) -> tuple[str, str]:
    """Generate a self-signed X.509 v3 P-256 certificate & private key PEM pair (stdlib only).

    Useful for synthetic tests and optional local-LAN HTTPS bootstrap.
    """
    import ipaddress as _ipa
    clean = list(dict.fromkeys(dom.strip().lower().rstrip(".") for dom in domains if dom and dom.strip()))
    if not clean:
        clean = ["localhost"]
    d, x, y = key if key else generate_p256_key()
    cn = clean[0]
    serial = secrets.randbits(120) | 1
    name = der_seq(der_set(der_seq(der_oid("2.5.4.3"), der_utf8(cn))))
    now = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=5)
    exp = now + datetime.timedelta(days=max(1, int(days)))
    validity = der_seq(
        der_tlv(0x17, now.strftime("%y%m%d%H%M%SZ").encode("ascii")),
        der_tlv(0x17, exp.strftime("%y%m%d%H%M%SZ").encode("ascii")),
    )
    pub_bytes = b"\x04" + x.to_bytes(32, "big") + y.to_bytes(32, "big")
    spki = der_seq(
        der_seq(der_oid("1.2.840.10045.2.1"), der_oid("1.2.840.10045.3.1.7")),
        der_bitstr(pub_bytes),
    )
    def _san(name: str) -> bytes:
        # IP addresses go in as iPAddress [7] (browsers ignore an IP written as a DNS name), names as dNSName [2].
        try:
            return der_tlv(0x87, _ipa.ip_address(name).packed)
        except ValueError:
            return der_tlv(0x82, name.encode("idna"))

    san_entries = b"".join(_san(dom) for dom in clean)
    san_ext = der_seq(der_oid("2.5.29.17"), der_octets(der_seq(san_entries)))
    # serverAuth extended key usage: macOS / iOS refuse a TLS server certificate without it.
    eku_ext = der_seq(der_oid("2.5.29.37"), der_octets(der_seq(der_oid("1.3.6.1.5.5.7.3.1"))))
    exts = der_tlv(0xA3, der_seq(san_ext, eku_ext))
    sig_alg = der_seq(der_oid("1.2.840.10045.4.3.2"))
    tbs = der_seq(
        der_tlv(0xA0, der_int(2)),  # X.509 v3
        der_int(serial),
        sig_alg,
        name,
        validity,
        name,
        spki,
        exts,
    )
    r, s = p256_sign_rs(d, tbs)
    sig_der = der_seq(der_int(r), der_int(s))
    cert_der = der_seq(tbs, sig_alg, der_bitstr(sig_der))
    return pem_encode("CERTIFICATE", cert_der), p256_private_key_to_pem(d, x, y)


def p256_spki_sha256_b64(cert_pem: str) -> str:
    """base64 SHA-256 of the SubjectPublicKeyInfo of one of our own P-256 certificates (curl --pinnedpubkey)."""
    der = pem_decode_first(cert_pem)
    marker = der_seq(der_oid("1.2.840.10045.2.1"), der_oid("1.2.840.10045.3.1.7"))
    i = der.find(marker)
    if i < 2:
        return ""
    # SPKI = SEQUENCE { algorithm, BIT STRING (0x00 + 65-byte point) }: 2-byte header, 21-byte algorithm, 68-byte key.
    spki = der[i - 2 : i - 2 + 2 + len(marker) + 68]
    return base64.b64encode(hashlib.sha256(spki).digest()).decode("ascii")
