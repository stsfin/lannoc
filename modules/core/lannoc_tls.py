#!/usr/bin/env python3
"""Z9 Control Center — Domain, HTTPS Listener, Automatic Let's Encrypt (ACME v2) & Custom SSL/TLS Manager.

Zero external pip dependencies: uses pure-Python NIST P-256 ECDSA + ASN.1 DER + JWS (ES256)
+ PKCS#10 CSR + RFC 8555 ACME v2 HTTP-01 client + Python stdlib ssl.SSLContext.
Works identically in Docker Alpine, Linux .deb/.rpm, macOS, and Windows standalone .exe.
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import ipaddress
import json
import os
import re
import secrets
import socket
import ssl
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError, keep_damaged, read_json, write_json

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
ACME_PROD_DIRECTORY = "https://acme-v02.api.letsencrypt.org/directory"
ACME_STAGING_DIRECTORY = "https://acme-staging-v02.api.letsencrypt.org/directory"
RENEW_THRESHOLD_DAYS = 30
DEFAULT_HTTPS_PORT = 8443

_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))+$"
)

# ---------------------------------------------------------------------------
# Pure-Python NIST P-256 (secp256r1 / prime256v1) ECDSA + ASN.1 DER Helpers
# ---------------------------------------------------------------------------
_P256_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_P256_A = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFC
_P256_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_P256_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_P256_GX = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
_P256_GY = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5


def _p256_add(p1: tuple[int, int] | None, p2: tuple[int, int] | None) -> tuple[int, int] | None:
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2:
        if (y1 + y2) % _P256_P == 0:
            return None
        lam = ((3 * x1 * x1 + _P256_A) * pow(2 * y1, -1, _P256_P)) % _P256_P
    else:
        lam = ((y2 - y1) * pow(x2 - x1, -1, _P256_P)) % _P256_P
    x3 = (lam * lam - x1 - x2) % _P256_P
    y3 = (lam * (x1 - x3) - y1) % _P256_P
    return (x3, y3)


def _p256_mul(k: int, pt: tuple[int, int] = (_P256_GX, _P256_GY)) -> tuple[int, int] | None:
    k = k % _P256_N
    res: tuple[int, int] | None = None
    addend: tuple[int, int] | None = pt
    while k > 0:
        if k & 1:
            res = _p256_add(res, addend)
        addend = _p256_add(addend, addend)
        k >>= 1
    return res


def generate_p256_key() -> tuple[int, int, int]:
    """Generate a new NIST P-256 keypair -> (d, x, y)."""
    while True:
        d = 1 + secrets.randbelow(_P256_N - 1)
        pub = _p256_mul(d)
        if pub is not None:
            return (d, pub[0], pub[1])


def p256_sign_rs(d: int, data: bytes) -> tuple[int, int]:
    """Sign data with SHA-256 + ECDSA P-256 -> (r, s) with low-S normalization."""
    z = int.from_bytes(hashlib.sha256(data).digest(), "big")
    while True:
        k = 1 + secrets.randbelow(_P256_N - 1)
        pt = _p256_mul(k)
        if pt is None:
            continue
        r = pt[0] % _P256_N
        if r == 0:
            continue
        s = (pow(k, -1, _P256_N) * (z + r * d)) % _P256_N
        if s == 0:
            continue
        if s > _P256_N // 2:
            s = _P256_N - s
        return (r, s)


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _der_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _der_tlv(tag: int, body: bytes) -> bytes:
    return bytes([tag]) + _der_len(len(body)) + body


def _der_seq(*items: bytes) -> bytes:
    return _der_tlv(0x30, b"".join(items))


def _der_set(*items: bytes) -> bytes:
    return _der_tlv(0x31, b"".join(items))


def _der_int(val: int) -> bytes:
    if val == 0:
        return _der_tlv(0x02, b"\x00")
    b = val.to_bytes((val.bit_length() + 7) // 8, "big")
    if b[0] & 0x80:
        b = b"\x00" + b
    return _der_tlv(0x02, b)


def _der_octets(data: bytes) -> bytes:
    return _der_tlv(0x04, data)


def _der_bitstr(data: bytes) -> bytes:
    return _der_tlv(0x03, b"\x00" + data)


def _der_oid(oid_str: str) -> bytes:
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
    return _der_tlv(0x06, bytes(out))


def _der_utf8(text: str) -> bytes:
    return _der_tlv(0x0C, text.encode("utf-8"))


def _der_ia5(text: str) -> bytes:
    return _der_tlv(0x16, text.encode("ascii"))


def _pem_encode(label: str, der: bytes) -> str:
    b64 = base64.b64encode(der).decode("ascii")
    lines = [b64[i : i + 64] for i in range(0, len(b64), 64)]
    return f"-----BEGIN {label}-----\n" + "\n".join(lines) + f"\n-----END {label}-----\n"


def _pem_decode_first(pem_text: str) -> bytes:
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
    ec_priv = _der_seq(
        _der_int(1),
        _der_octets(d_bytes),
        _der_tlv(0xA1, _der_bitstr(pub_bytes)),
    )
    alg_id = _der_seq(_der_oid("1.2.840.10045.2.1"), _der_oid("1.2.840.10045.3.1.7"))
    pkcs8 = _der_seq(_der_int(0), alg_id, _der_octets(ec_priv))
    return _pem_encode("PRIVATE KEY", pkcs8)


def load_p256_private_key_from_pem(pem_text: str) -> tuple[int, int, int]:
    """Load a PKCS#8 P-256 private key PEM generated by p256_private_key_to_pem."""
    der = _pem_decode_first(pem_text)
    # Locate the 32-byte OCTET STRING (0x04 0x20 <32 bytes>) inside ECPrivateKey
    idx = der.find(b"\x02\x01\x01\x04\x20")
    if idx < 0:
        raise ValueError("Unsupported or non-P-256 PKCS#8 private key")
    d_bytes = der[idx + 5 : idx + 37]
    if len(d_bytes) != 32:
        raise ValueError("Invalid P-256 private scalar length")
    d = int.from_bytes(d_bytes, "big")
    pub = _p256_mul(d)
    if pub is None:
        raise ValueError("Invalid P-256 private scalar")
    return (d, pub[0], pub[1])


def p256_jwk(x: int, y: int) -> dict[str, str]:
    return {
        "crv": "P-256",
        "kty": "EC",
        "x": _b64u(x.to_bytes(32, "big")),
        "y": _b64u(y.to_bytes(32, "big")),
    }


def p256_jwk_thumbprint(x: int, y: int) -> str:
    jwk = p256_jwk(x, y)
    canon = json.dumps(jwk, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return _b64u(hashlib.sha256(canon).digest())


def build_p256_csr_der(domains: list[str], d: int, x: int, y: int) -> bytes:
    """Build a standards-compliant PKCS#10 DER CSR with SubjectAltName DNS entries."""
    clean = [dom.strip().lower().rstrip(".") for dom in domains if dom and dom.strip()]
    if not clean:
        raise ValueError("At least one domain is required for CSR")
    cn = clean[0]
    subject = _der_seq(_der_set(_der_seq(_der_oid("2.5.4.3"), _der_utf8(cn))))
    pub_bytes = b"\x04" + x.to_bytes(32, "big") + y.to_bytes(32, "big")
    spki = _der_seq(
        _der_seq(_der_oid("1.2.840.10045.2.1"), _der_oid("1.2.840.10045.3.1.7")),
        _der_bitstr(pub_bytes),
    )
    san_entries = b"".join(_der_tlv(0x82, dom.encode("ascii")) for dom in clean)
    san_ext = _der_seq(_der_oid("2.5.29.17"), _der_octets(_der_seq(san_entries)))
    ext_req = _der_seq(_der_oid("1.2.840.113549.1.9.14"), _der_set(_der_seq(san_ext)))
    attrs = _der_tlv(0xA0, ext_req)
    cri = _der_seq(_der_int(0), subject, spki, attrs)
    r, s = p256_sign_rs(d, cri)
    sig_der = _der_seq(_der_int(r), _der_int(s))
    sig_alg = _der_seq(_der_oid("1.2.840.10045.4.3.2"))
    return _der_seq(cri, sig_alg, _der_bitstr(sig_der))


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
    name = _der_seq(_der_set(_der_seq(_der_oid("2.5.4.3"), _der_utf8(cn))))
    now = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=5)
    exp = now + datetime.timedelta(days=max(1, int(days)))
    validity = _der_seq(
        _der_tlv(0x17, now.strftime("%y%m%d%H%M%SZ").encode("ascii")),
        _der_tlv(0x17, exp.strftime("%y%m%d%H%M%SZ").encode("ascii")),
    )
    pub_bytes = b"\x04" + x.to_bytes(32, "big") + y.to_bytes(32, "big")
    spki = _der_seq(
        _der_seq(_der_oid("1.2.840.10045.2.1"), _der_oid("1.2.840.10045.3.1.7")),
        _der_bitstr(pub_bytes),
    )
    def _san(name: str) -> bytes:
        # IP addresses go in as iPAddress [7] (browsers ignore an IP written as a DNS name), names as dNSName [2].
        try:
            return _der_tlv(0x87, _ipa.ip_address(name).packed)
        except ValueError:
            return _der_tlv(0x82, name.encode("idna"))

    san_entries = b"".join(_san(dom) for dom in clean)
    san_ext = _der_seq(_der_oid("2.5.29.17"), _der_octets(_der_seq(san_entries)))
    # serverAuth extended key usage: macOS / iOS refuse a TLS server certificate without it.
    eku_ext = _der_seq(_der_oid("2.5.29.37"), _der_octets(_der_seq(_der_oid("1.3.6.1.5.5.7.3.1"))))
    exts = _der_tlv(0xA3, _der_seq(san_ext, eku_ext))
    sig_alg = _der_seq(_der_oid("1.2.840.10045.4.3.2"))
    tbs = _der_seq(
        _der_tlv(0xA0, _der_int(2)),  # X.509 v3
        _der_int(serial),
        sig_alg,
        name,
        validity,
        name,
        spki,
        exts,
    )
    r, s = p256_sign_rs(d, tbs)
    sig_der = _der_seq(_der_int(r), _der_int(s))
    cert_der = _der_seq(tbs, sig_alg, _der_bitstr(sig_der))
    return _pem_encode("CERTIFICATE", cert_der), p256_private_key_to_pem(d, x, y)


def p256_spki_sha256_b64(cert_pem: str) -> str:
    """base64 SHA-256 of the SubjectPublicKeyInfo of one of our own P-256 certificates (curl --pinnedpubkey)."""
    der = _pem_decode_first(cert_pem)
    marker = _der_seq(_der_oid("1.2.840.10045.2.1"), _der_oid("1.2.840.10045.3.1.7"))
    i = der.find(marker)
    if i < 2:
        return ""
    # SPKI = SEQUENCE { algorithm, BIT STRING (0x00 + 65-byte point) }: 2-byte header, 21-byte algorithm, 68-byte key.
    spki = der[i - 2 : i - 2 + 2 + len(marker) + 68]
    return base64.b64encode(hashlib.sha256(spki).digest()).decode("ascii")


def local_lan_names_and_ips() -> list[str]:
    """Names and addresses this server is reached by on the LAN, for a self-signed certificate."""
    names: list[str] = ["localhost", "127.0.0.1", "::1"]
    try:
        hn = socket.gethostname().strip().lower()
        if hn:
            names.append(hn)
            if "." not in hn:
                names.append(hn + ".local")
            fq = socket.getfqdn(hn).strip().lower()
            if fq and fq != hn and not fq.endswith(".in-addr.arpa"):
                names.append(fq)
            for info in socket.getaddrinfo(hn, None):
                names.append(str(info[4][0]).split("%")[0])
    except OSError:
        pass
    for target in ("192.0.2.1", "2001:db8::1"):   # documentation addresses: nothing is sent, only routed
        try:
            fam = socket.AF_INET6 if ":" in target else socket.AF_INET
            with socket.socket(fam, socket.SOCK_DGRAM) as sk:
                sk.connect((target, 9))
                names.append(str(sk.getsockname()[0]).split("%")[0])
        except OSError:
            pass
    out: list[str] = []
    for n in names:
        n = n.strip().lower()
        if n and n not in out and not n.startswith("fe80:") and n not in ("0.0.0.0", "::"):
            out.append(n)
    return out


# ---------------------------------------------------------------------------
# Validation & Certificate Inspection
# ---------------------------------------------------------------------------
def is_valid_public_domain(domain: str) -> bool:
    dom = (domain or "").strip().lower().rstrip(".")
    if not dom or dom == "localhost" or dom.endswith(".local") or dom.endswith(".lan"):
        return False
    return bool(_HOSTNAME_RE.match(dom))


def _host_name(value: Any) -> str:
    """A host name or address for the certificate and the HTTPS address, "" for none."""
    name = str(value or "").strip().lower().rstrip(".")
    if name and not re.fullmatch(r"[a-z0-9.:_-]{1,253}", name):
        raise KeyedError("v89TlsName", f"{name[:80]} is not a valid host name or address.", {"name": name[:80]})
    return name


def _bad_port(http_port: int) -> KeyedError:
    return KeyedError("v89TlsPort", f"The HTTPS port must be from 1 to 65535 and not {http_port}, which HTTP uses.", {"n": http_port})


def _needs_public_name() -> KeyedError:
    return KeyedError("v89ChkDomain", "Let's Encrypt needs a public name such as noc.example.com. An IP address and names that end in "
                      ".local or .lan do not work.")


def sanitize_domain_list(primary: str, extra: str | list[str] | None = None) -> list[str]:
    items: list[str] = []
    if primary and primary.strip():
        items.append(primary.strip().lower().rstrip("."))
    if isinstance(extra, str):
        for part in re.split(r"[\s,;]+", extra):
            if part.strip():
                items.append(part.strip().lower().rstrip("."))
    elif isinstance(extra, list):
        for part in extra:
            if isinstance(part, str) and part.strip():
                items.append(part.strip().lower().rstrip("."))
    seen: set[str] = set()
    out: list[str] = []
    for dom in items:
        if dom not in seen:
            seen.add(dom)
            out.append(dom)
    return out


def validate_cert_and_key_pem(
    cert_pem: str,
    key_pem: str,
    chain_pem: str = "",
    passphrase: str = "",
) -> tuple[bool, str, str]:
    """Validate PEM certificate + private key pair using Python's ssl.SSLContext.

    Returns (ok, error_message, fullchain_pem).
    """
    cert_s = (cert_pem or "").strip()
    key_s = (key_pem or "").strip()
    chain_s = (chain_pem or "").strip()

    if "-----BEGIN CERTIFICATE-----" not in cert_s:
        return False, "Certificate PEM must contain a '-----BEGIN CERTIFICATE-----' block.", ""
    if "PRIVATE KEY-----" not in key_s:
        return False, "Private key PEM must contain a '-----BEGIN ... PRIVATE KEY-----' block.", ""

    fullchain = cert_s + "\n"
    if chain_s:
        if "-----BEGIN CERTIFICATE-----" not in chain_s:
            return False, "CA chain PEM must contain a '-----BEGIN CERTIFICATE-----' block.", ""
        fullchain = cert_s + "\n" + chain_s + "\n"

    key_out = key_s + "\n"
    tmp_cert = ""
    tmp_key = ""
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".pem", delete=False) as fc:
            fc.write(fullchain)
            tmp_cert = fc.name
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".key", delete=False) as fk:
            fk.write(key_out)
            tmp_key = fk.name

        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(
            certfile=tmp_cert,
            keyfile=tmp_key,
            password=passphrase or "",  # without one, OpenSSL asks for it on the server's console and waits
        )
        return True, "", fullchain
    except ssl.SSLError as exc:
        return False, f"SSL certificate/key validation failed: {exc}", ""
    except Exception as exc:
        return False, f"Failed to load certificate/key: {exc}", ""
    finally:
        for p in (tmp_cert, tmp_key):
            if p:
                try:
                    os.unlink(p)
                except OSError:
                    pass


def inspect_cert_file(cert_path: Path, source: str = "") -> dict[str, Any]:
    """Return structured metadata for a PEM certificate file using stdlib only."""
    if not cert_path.exists():
        return {"present": False}
    try:
        pem_text = cert_path.read_text(encoding="utf-8", errors="replace")
        der = _pem_decode_first(pem_text)
        fp = hashlib.sha256(der).hexdigest().upper()
        fp_colon = ":".join(fp[i : i + 2] for i in range(0, len(fp), 2))
    except Exception as exc:
        return {"present": True, "error": f"Unreadable certificate: {exc}"}

    info: dict[str, Any] = {
        "present": True,
        "source": source or "unknown",
        "fingerprint_sha256": fp_colon,
        "cn": "",
        "sans": [],
        "issuer": "",
        "not_before": "",
        "not_after": "",
        "days_remaining": None,
        "expired": False,
    }
    try:
        decoded = ssl._ssl._test_decode_cert(str(cert_path))  # type: ignore[attr-defined]
        subj = {k: v for rdn in decoded.get("subject", ()) for (k, v) in rdn}
        iss = {k: v for rdn in decoded.get("issuer", ()) for (k, v) in rdn}
        sans = [v for (k, v) in decoded.get("subjectAltName", ()) if k in ("DNS", "IP Address")]
        info["cn"] = subj.get("commonName", "")
        info["sans"] = sans
        info["issuer"] = iss.get("organizationName") or iss.get("commonName") or ""
        nb = decoded.get("notBefore", "")
        na = decoded.get("notAfter", "")
        info["not_before"] = nb
        info["not_after"] = na
        if na:
            ts = ssl.cert_time_to_seconds(na)
            rem_days = int((ts - time.time()) // 86400)
            info["days_remaining"] = rem_days
            info["expired"] = rem_days < 0
    except Exception:
        pass
    return info


# ---------------------------------------------------------------------------
# ACME v2 (RFC 8555) HTTP-01 Client
# ---------------------------------------------------------------------------
class AcmeError(RuntimeError):
    pass


class AcmeChallengeStore:
    """Thread-safe in-memory store for active HTTP-01 tokens -> key authorizations."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tokens: dict[str, str] = {}

    def set(self, token: str, key_auth: str) -> None:
        with self._lock:
            self._tokens[token] = key_auth

    def get(self, token: str) -> str | None:
        with self._lock:
            return self._tokens.get(token)

    def remove(self, token: str) -> None:
        with self._lock:
            self._tokens.pop(token, None)

    def clear(self) -> None:
        with self._lock:
            self._tokens.clear()


class _OwnPortHTTPServer(ThreadingHTTPServer):
    request_queue_size = 128  # Python's 5 is too few on Linux: visitors who come at the same moment are cut off
    allow_reuse_address = os.name != "nt"  # on Windows it lets a second program share the port, and either may get the visitor


class _TempPort80ChallengeServer:
    """Best-effort ephemeral HTTP-01 server on port 80 during ACME issuance.

    If port 80 is already in use or requires elevated privileges, silently skips
    and relies on the main Z9 Control Center HTTP server (e.g. port 80 -> 8765 NAT/proxy).
    """

    def __init__(self, store: AcmeChallengeStore, bind_host: str = "0.0.0.0", port: int = 80) -> None:
        self.store = store
        self.bind_host = bind_host
        self.port = port
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.started = False

    def __enter__(self) -> "_TempPort80ChallengeServer":
        store = self.store

        class _H(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                prefix = "/.well-known/acme-challenge/"
                if self.path.startswith(prefix):
                    tok = self.path[len(prefix) :].split("?", 1)[0].strip()
                    val = store.get(tok)
                    if val is not None:
                        body = val.encode("ascii")
                        self.send_response(200)
                        self.send_header("Content-Type", "text/plain; charset=ascii")
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                        return
                self.send_response(404)
                self.end_headers()

            def log_message(self, format: str, *args: Any) -> None:
                pass

        try:
            srv = _OwnPortHTTPServer((self.bind_host, self.port), _H)
            srv.daemon_threads = True
            self._server = srv
            self._thread = threading.Thread(target=srv.serve_forever, daemon=True)
            self._thread.start()
            self.started = True
        except OSError:
            self.started = False
        return self

    def __exit__(self, *_args: Any) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None


class AcmeV2Client:
    """Minimal, pure-Python RFC 8555 ACME v2 HTTP-01 client (ES256)."""

    def __init__(
        self,
        directory_url: str,
        account_key_path: Path,
        challenge_store: AcmeChallengeStore,
        email: str = "",
        timeout: float = 20.0,
        try_port80_helper: bool = True,
        log_fn: Callable[[str], None] | None = None,
    ) -> None:
        self.directory_url = directory_url
        self.account_key_path = account_key_path
        self.challenge_store = challenge_store
        self.email = (email or "").strip()
        self.timeout = timeout
        self.try_port80_helper = try_port80_helper
        self.log = log_fn or (lambda _msg: None)
        self._nonce = ""
        self._kid = ""
        self._directory: dict[str, Any] = {}
        self._acct_d, self._acct_x, self._acct_y = self._load_or_create_account_key()

    def _load_or_create_account_key(self) -> tuple[int, int, int]:
        if self.account_key_path.exists():
            try:
                return load_p256_private_key_from_pem(self.account_key_path.read_text(encoding="utf-8"))
            except OSError:
                raise  # a new key would replace a good one
            except Exception:
                keep_damaged(self.account_key_path)
        d, x, y = generate_p256_key()
        self.account_key_path.parent.mkdir(parents=True, exist_ok=True)
        self.account_key_path.write_text(p256_private_key_to_pem(d, x, y), encoding="utf-8")
        try:
            os.chmod(self.account_key_path, 0o600)
        except OSError:
            pass
        return (d, x, y)

    def _http(
        self,
        url: str,
        method: str = "GET",
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        req = urllib.request.Request(url, data=body, method=method)
        req.add_header("User-Agent", "Z9-Control-Center-ACME/1.0")
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                hdrs = {k.lower(): v for k, v in resp.headers.items()}
                if "replay-nonce" in hdrs:
                    self._nonce = hdrs["replay-nonce"]
                return resp.status, hdrs, resp.read()
        except urllib.error.HTTPError as exc:
            hdrs = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}
            if "replay-nonce" in hdrs:
                self._nonce = hdrs["replay-nonce"]
            err_body = exc.read()
            return exc.code, hdrs, err_body

    def _get_nonce(self) -> str:
        if self._nonce:
            n, self._nonce = self._nonce, ""
            return n
        status, hdrs, _ = self._http(self._directory["newNonce"], method="HEAD")
        if status >= 400 or "replay-nonce" not in hdrs:
            raise AcmeError(f"Failed to obtain ACME Replay-Nonce (HTTP {status})")
        n = hdrs["replay-nonce"]
        self._nonce = ""
        return n

    def _jws_post(self, url: str, payload: dict[str, Any] | None, use_jwk: bool = False) -> tuple[int, dict[str, str], bytes]:
        for attempt in range(2):
            nonce = self._get_nonce()
            protected: dict[str, Any] = {
                "alg": "ES256",
                "nonce": nonce,
                "url": url,
            }
            if use_jwk or not self._kid:
                protected["jwk"] = p256_jwk(self._acct_x, self._acct_y)
            else:
                protected["kid"] = self._kid

            prot_b64 = _b64u(json.dumps(protected, separators=(",", ":")).encode("utf-8"))
            if payload is None:
                pay_b64 = ""
            else:
                pay_b64 = _b64u(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
            signing_input = f"{prot_b64}.{pay_b64}".encode("ascii")
            r, s = p256_sign_rs(self._acct_d, signing_input)
            sig_b64 = _b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
            jws = json.dumps(
                {"protected": prot_b64, "payload": pay_b64, "signature": sig_b64},
                separators=(",", ":"),
            ).encode("utf-8")
            status, hdrs, body = self._http(
                url,
                method="POST",
                body=jws,
                headers={"Content-Type": "application/jose+json"},
            )
            if status == 400 and b"badNonce" in body and attempt == 0:
                continue
            return status, hdrs, body
        raise AcmeError("ACME JWS request failed after badNonce retry")

    def issue_certificate(self, domains: list[str], key: tuple[int, int, int] | None = None) -> tuple[str, str]:
        """Execute full ACME v2 HTTP-01 issuance and return (fullchain_pem, private_key_pem). Without a key it makes one."""
        clean = sanitize_domain_list(domains[0] if domains else "", domains[1:] if len(domains) > 1 else [])
        if not clean:
            raise AcmeError("At least one valid domain name is required")

        # 1. Directory
        status, _, body = self._http(self.directory_url, method="GET")
        if status >= 400:
            raise AcmeError(f"Failed to fetch ACME directory ({status}): {body.decode('utf-8', 'replace')[:200]}")
        self._directory = json.loads(body.decode("utf-8"))

        # 2. Register / fetch account
        acct_payload: dict[str, Any] = {"termsOfServiceAgreed": True}
        if self.email:
            acct_payload["contact"] = [f"mailto:{self.email}"]
        status, hdrs, body = self._jws_post(self._directory["newAccount"], acct_payload, use_jwk=True)
        if status not in (200, 201):
            raise AcmeError(f"ACME newAccount failed ({status}): {body.decode('utf-8', 'replace')[:240]}")
        self._kid = hdrs.get("location", "")
        if not self._kid:
            raise AcmeError("ACME server did not return account Location header")

        # 3. Create Order
        order_payload = {"identifiers": [{"type": "dns", "value": d} for d in clean]}
        status, hdrs, body = self._jws_post(self._directory["newOrder"], order_payload)
        if status not in (200, 201):
            raise AcmeError(f"ACME newOrder failed ({status}): {body.decode('utf-8', 'replace')[:240]}")
        order_url = hdrs.get("location", "")
        order = json.loads(body.decode("utf-8"))

        thumbprint = p256_jwk_thumbprint(self._acct_x, self._acct_y)
        published_tokens: list[str] = []

        # 4. Complete HTTP-01 authorizations
        helper_ctx = (
            _TempPort80ChallengeServer(self.challenge_store)
            if self.try_port80_helper
            else _NullCtx()
        )
        try:
            with helper_ctx:
                for authz_url in order.get("authorizations", []):
                    st, _, ab = self._jws_post(authz_url, None)
                    if st >= 400:
                        raise AcmeError(f"Failed to fetch authorization ({st}): {ab.decode('utf-8', 'replace')[:200]}")
                    authz = json.loads(ab.decode("utf-8"))
                    if authz.get("status") == "valid":
                        continue
                    http_ch = next(
                        (c for c in authz.get("challenges", []) if c.get("type") == "http-01"),
                        None,
                    )
                    if not http_ch:
                        raise AcmeError("ACME server did not offer an http-01 challenge")
                    token = str(http_ch["token"])
                    ch_url = str(http_ch["url"])
                    key_auth = f"{token}.{thumbprint}"
                    self.challenge_store.set(token, key_auth)
                    published_tokens.append(token)
                    self.log(f"ACME HTTP-01 challenge published for {authz.get('identifier', {}).get('value', '')}")

                    st, _, cb = self._jws_post(ch_url, {})
                    if st >= 400:
                        raise AcmeError(f"Failed to trigger HTTP-01 challenge ({st}): {cb.decode('utf-8', 'replace')[:200]}")

                    # Poll authorization
                    deadline = time.monotonic() + 90.0
                    while True:
                        st, _, pb = self._jws_post(authz_url, None)
                        if st >= 400:
                            raise AcmeError(f"Error polling authorization ({st})")
                        cur = json.loads(pb.decode("utf-8"))
                        ast = cur.get("status")
                        if ast == "valid":
                            break
                        if ast in ("invalid", "revoked", "expired"):
                            err_detail = ""
                            for ch in cur.get("challenges", []):
                                if ch.get("error"):
                                    err_detail = str(ch["error"].get("detail") or ch["error"])
                                    break
                            raise AcmeError(
                                f"HTTP-01 validation failed ({ast}) for {cur.get('identifier', {}).get('value', '')}: "
                                f"{err_detail or 'Ensure TCP port 80 reaches Z9 Control Center /.well-known/acme-challenge/'}"
                            )
                        if time.monotonic() > deadline:
                            raise AcmeError("Timed out waiting for ACME HTTP-01 validation")
                        time.sleep(1.5)
        finally:
            for tok in published_tokens:
                self.challenge_store.remove(tok)

        # 5. CSR with the domain key, and finalize order
        cert_d, cert_x, cert_y = key or generate_p256_key()
        csr_der = build_p256_csr_der(clean, cert_d, cert_x, cert_y)
        st, _, fb = self._jws_post(order["finalize"], {"csr": _b64u(csr_der)})
        if st >= 400:
            raise AcmeError(f"ACME finalize failed ({st}): {fb.decode('utf-8', 'replace')[:240]}")
        fin = json.loads(fb.decode("utf-8"))

        # Poll order until certificate URL is ready
        cert_url = fin.get("certificate", "")
        deadline = time.monotonic() + 60.0
        while not cert_url:
            if not order_url:
                break
            time.sleep(1.5)
            st, _, ob = self._jws_post(order_url, None)
            if st >= 400:
                raise AcmeError(f"Error polling finalized order ({st})")
            fin = json.loads(ob.decode("utf-8"))
            ost = fin.get("status")
            cert_url = fin.get("certificate", "")
            if ost == "invalid":
                raise AcmeError(f"ACME order became invalid: {fin.get('error')}")
            if time.monotonic() > deadline:
                raise AcmeError("Timed out waiting for issued certificate URL")

        if not cert_url:
            raise AcmeError("ACME server did not provide certificate download URL")

        st, _, cert_bytes = self._jws_post(cert_url, None)
        if st >= 400:
            raise AcmeError(f"Failed to download issued certificate ({st})")
        fullchain_pem = cert_bytes.decode("utf-8").strip() + "\n"
        key_pem = p256_private_key_to_pem(cert_d, cert_x, cert_y)
        return fullchain_pem, key_pem


class _NullCtx:
    def __enter__(self) -> "_NullCtx":
        return self

    def __exit__(self, *_args: Any) -> None:
        pass


# ---------------------------------------------------------------------------
# Pre-flight Diagnostics (DNS + Ports)
# ---------------------------------------------------------------------------
def run_tls_preflight(domain: str, https_port: int = DEFAULT_HTTPS_PORT, http_port: int = 8765) -> dict[str, Any]:
    """What can be checked from here before a certificate is asked for. Each check has a text key for the page."""
    dom = (domain or "").strip().lower().rstrip(".")
    checks: list[dict[str, Any]] = []

    def add(cid: str, state: str, key: str = "", text: str = "", **params: Any) -> None:
        checks.append({"id": cid, "ok": state != "bad", "warn": state == "warn", "detail_key": key, "detail": text, "detail_params": params})

    if is_valid_public_domain(dom):
        add("domain", "ok", "", dom)
        try:
            ips = sorted({str(i[4][0]) for i in socket.getaddrinfo(dom, 80, proto=socket.IPPROTO_TCP)})
        except OSError:
            ips = []
        if ips:
            shown = ", ".join(ips[:4])
            add("dns", "ok", "v89ChkDnsOk", f"{dom} points to {shown}. Check that this is your public address.", name=dom, ips=shown)
        else:
            add("dns", "bad", "v89ChkDnsBad", f"{dom} was not found in DNS.", name=dom)
    else:
        why = _needs_public_name()
        add("domain", "bad", why.key, str(why))
    try:  # the port only has to reach Z9: the router may also forward 80 to Z9's own HTTP port
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if os.name != "nt":  # on Windows this option would let two programs share the port
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", 80))
        add("port80", "ok", "v89Chk80Free", "Port 80 is free: Z9 opens it for the check. Your router must forward port 80 to this server.")
    except OSError:
        add("port80", "warn", "v89Chk80Busy", f"Z9 cannot open port 80 here. Forward port 80 of the router to port {http_port} of this server.", n=http_port)
    if 1 <= https_port <= 65535 and https_port != http_port:
        add("https_port", "ok", "", str(https_port))
    else:
        bad = _bad_port(http_port)
        add("https_port", "bad", bad.key, str(bad), **bad.params)
    return {"ok": all(c["ok"] for c in checks), "domain": dom, "checks": checks}


# ---------------------------------------------------------------------------
# Live Managed HTTPS Server & Auto-Renewal Manager
# ---------------------------------------------------------------------------
def _is_ip(name: str) -> bool:
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return False


def _covers(cert_names: list[str], name: str) -> bool:
    """Whether a certificate with these names is good for that host name; "*.example.com" stands for one label."""
    name = name.lower().rstrip(".")
    names = {n.lower() for n in cert_names}
    return name in names or ("." in name and "*." + name.split(".", 1)[1] in names)


class TlsServerManager:
    """Manages TLS config persistence, live HTTPS ThreadingHTTPServer, ACME issuance & auto-renewal."""

    def __init__(
        self,
        data_dir: Path,
        handler_cls: type[BaseHTTPRequestHandler],
        bind_host: str = "0.0.0.0",
        http_port: int = 8765,
        log_fn: Callable[[str], None] | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.tls_dir = self.data_dir / "tls"
        self.config_path = self.tls_dir / "tls_config.json"
        self.cert_path = self.tls_dir / "cert.pem"
        self.key_path = self.tls_dir / "key.pem"
        self.passphrase_path = self.tls_dir / "key.pass"  # only for an imported key that has one
        # The key of the self-signed certificate. Agents installed with it accept only this key, so it stays for good.
        self.agent_key_path = self.tls_dir / "agent_key.pem"
        self.agent_cert_path = self.tls_dir / "agent_cert.pem"  # its certificate, next to an imported one
        self.acme_account_key_path = self.tls_dir / "acme_account.pem"
        self.handler_cls = handler_cls
        self.bind_host = bind_host
        self.http_port = int(http_port)
        self.log = log_fn or (lambda _m: None)
        self.challenge_store = AcmeChallengeStore()

        self._lock = threading.RLock()
        self._https_server: ThreadingHTTPServer | None = None
        self._https_thread: threading.Thread | None = None
        self._running_port: int | None = None
        self._last_error: str = ""
        self._stop_event = threading.Event()
        self._renew_thread: threading.Thread | None = None

    def _default_config(self) -> dict[str, Any]:
        return {
            "domain": "",
            "san_domains": [],
            "https_enabled": False,
            "https_port": DEFAULT_HTTPS_PORT,
            "redirect_http": False,
            "mode": "none",  # "none" | "letsencrypt" | "custom" | "selfsigned"
            "selfsigned_names": [],
            "spki_sha256_b64": "",
            "acme_email": "",
            "acme_staging": False,
            "auto_renew": True,
            "last_issued_at": "",
            "last_acme_status": "",
            "last_acme_error": "",
        }

    def load_config(self) -> dict[str, Any]:
        cfg = self._default_config()
        cfg.update(read_json(self.config_path, {}, dict))
        return cfg

    def save_config(self, cfg: dict[str, Any]) -> dict[str, Any]:
        merged = self._default_config()
        merged.update(cfg)
        write_json(self.config_path, merged)
        return merged

    def _install(self, cert_pem: str, key_pem: str, passphrase: str = "") -> None:
        """Puts the certificate and its key in place; the key and its passphrase are readable only by the server."""
        for path, text, mode in ((self.cert_path, cert_pem, 0o644), (self.key_path, key_pem, 0o600), (self.passphrase_path, passphrase, 0o600)):
            self._write(path, text, mode)

    def _write(self, path: Path, text: str, mode: int = 0o600) -> None:
        self.tls_dir.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.unlink(missing_ok=True)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        tmp.replace(path)

    def _agent_key(self, cfg: dict[str, Any]) -> tuple[int, int, int] | None:
        """The key that agents installed with the self-signed certificate accept. Older versions kept it only in key.pem."""
        for path in (self.agent_key_path, *([self.key_path] if cfg.get("mode") == "selfsigned" else [])):
            try:
                key = load_p256_private_key_from_pem(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if path != self.agent_key_path:
                self._write(self.agent_key_path, p256_private_key_to_pem(*key))
            return key
        return None

    def _agent_names(self, cfg: dict[str, Any]) -> list[str]:
        """What the self-signed certificate is for: names set by hand, then those of this server."""
        names = [*(cfg.get("selfsigned_names") or []), cfg.get("domain") or "", *(cfg.get("san_domains") or []), *local_lan_names_and_ips()]
        return list(dict.fromkeys(n for n in names if n))[:100]

    def _agent_context(self, cfg: dict[str, Any], cert_names: list[str]) -> ssl.SSLContext | None:
        """The self-signed certificate next to an imported one. None when nobody needs it."""
        key = self._agent_key(cfg) if cfg.get("mode") == "custom" and cert_names else None
        if key is None:
            return None
        cert_pem, _ = generate_self_signed_p256_cert(self._agent_names(cfg), days=397, key=key)
        self._write(self.agent_cert_path, cert_pem, 0o644)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(certfile=str(self.agent_cert_path), keyfile=str(self.agent_key_path))
        return ctx

    def _passphrase(self) -> str:
        try:
            return self.passphrase_path.read_text(encoding="utf-8")
        except OSError:
            return ""

    def should_redirect_http(self) -> tuple[bool, str, int]:
        with self._lock:
            if self._https_server is None or self._running_port is None:
                return False, "", 0
            cfg = self.load_config()
            if not cfg.get("redirect_http"):
                return False, "", 0
            return True, str(cfg.get("domain") or "").strip(), int(self._running_port)

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            cfg = self.load_config()
            cert_info = inspect_cert_file(self.cert_path, source=str(cfg.get("mode") or "unknown"))
            running = self._https_server is not None
            port = self._running_port or int(cfg.get("https_port") or DEFAULT_HTTPS_PORT)
            dom = str(cfg.get("domain") or "").strip()
            https_url = ""
            if running and dom:
                https_url = f"https://{dom}/" if port == 443 else f"https://{dom}:{port}/"
            elif running:
                https_url = f"https://localhost:{port}/"
            return {
                "config": cfg,
                "running": running,
                "running_port": self._running_port,
                "https_url": https_url,
                "http_port": self.http_port,
                "listener_error": self._last_error,
                "certificate": cert_info,
            }

    def stop_https(self) -> None:
        with self._lock:
            srv = self._https_server
            self._https_server = None
            self._running_port = None
            if srv is not None:
                try:
                    srv.shutdown()
                    srv.server_close()
                except Exception:
                    pass
                self.log("Z9 Control Center HTTPS listener stopped.")

    def reload_https(self) -> dict[str, Any]:
        """Start, reload, or stop the live HTTPS listener according to current config & cert files."""
        with self._lock:
            self.stop_https()
            self._last_error = ""
            cfg = self.load_config()
            if not cfg.get("https_enabled"):
                return self.get_status()
            if not (self.cert_path.exists() and self.key_path.exists()):
                self._last_error = "HTTPS is enabled, but no SSL certificate/key is installed yet."
                return self.get_status()

            port = int(cfg.get("https_port") or DEFAULT_HTTPS_PORT)
            if port == self.http_port:
                self._last_error = f"HTTPS port ({port}) cannot be the same as HTTP port ({self.http_port})."
                return self.get_status()

            try:
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                ctx.load_cert_chain(certfile=str(self.cert_path), keyfile=str(self.key_path), password=self._passphrase())
                info = inspect_cert_file(self.cert_path)
                names = [str(n) for n in info.get("sans") or [info.get("cn")] if n]
                agents = self._agent_context(cfg, names)
                if agents is not None:
                    main = ctx

                    def by_name(sock: ssl.SSLObject | ssl.SSLSocket, name: str | None, _ctx: ssl.SSLContext) -> None:
                        if name:
                            sock.context = main if _covers(names, name) else agents

                    # Who comes by IP address says no name: the imported certificate is for them only if it has an address.
                    ctx = main if any(_is_ip(n) for n in names) else agents
                    ctx.sni_callback = by_name

                class _TlsThreadingHTTPServer(_OwnPortHTTPServer):
                    def process_request_thread(self_srv, request: Any, client_address: Any) -> None:
                        try:
                            request.settimeout(10.0)
                            tls_sock = ctx.wrap_socket(request, server_side=True)
                            tls_sock.settimeout(None)
                        except Exception:
                            try:
                                request.close()
                            except Exception:
                                pass
                            return
                        super().process_request_thread(tls_sock, client_address)

                srv = _TlsThreadingHTTPServer((self.bind_host, port), self.handler_cls)
                srv.daemon_threads = True
                self._https_server = srv
                self._running_port = port
                self._https_thread = threading.Thread(target=srv.serve_forever, daemon=True)
                self._https_thread.start()
                self.log(f"Z9 Control Center HTTPS server listening on https://{self.bind_host}:{port}/")
            except Exception as exc:
                self._last_error = f"Failed to start HTTPS listener on port {port}: {exc}"
                self.log(self._last_error)
            return self.get_status()

    def update_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            cfg = self.load_config()
            if "domain" in payload:
                cfg["domain"] = _host_name(payload.get("domain"))
            if "san_domains" in payload:
                raw_sans = payload.get("san_domains")
                doms = sanitize_domain_list("", raw_sans)
                cfg["san_domains"] = [_host_name(d) for d in doms if d != cfg["domain"]]
            if "https_enabled" in payload:
                cfg["https_enabled"] = bool(payload.get("https_enabled"))
            if "https_port" in payload:
                try:
                    p = int(payload.get("https_port") or DEFAULT_HTTPS_PORT)
                except (TypeError, ValueError):
                    p = 0
                if not 1 <= p <= 65535 or p == self.http_port:
                    raise _bad_port(self.http_port)
                cfg["https_port"] = p
            if "redirect_http" in payload:
                cfg["redirect_http"] = bool(payload.get("redirect_http"))
            if "acme_email" in payload:
                cfg["acme_email"] = str(payload.get("acme_email") or "").strip()
            if "acme_staging" in payload:
                cfg["acme_staging"] = bool(payload.get("acme_staging"))
            if "auto_renew" in payload:
                cfg["auto_renew"] = bool(payload.get("auto_renew"))
            self.save_config(cfg)
            return self.reload_https()

    def import_custom_certificate(
        self,
        cert_pem: str,
        key_pem: str,
        chain_pem: str = "",
        passphrase: str = "",
        enable_https: bool = True,
        sure: bool = False,
    ) -> dict[str, Any]:
        """Agents installed with the self-signed certificate keep getting that one. Only at a name that the imported
        certificate is for too do they meet it, and refuse: so that needs sure."""
        ok, err, fullchain = validate_cert_and_key_pem(cert_pem, key_pem, chain_pem, passphrase)
        if not ok:
            return {"ok": False, "error": err}

        with self._lock:
            cfg = self.load_config()
            cut_off = [] if sure or self._agent_key(cfg) is None else self._names_in_both(fullchain, cfg)
            if cut_off:
                names = ", ".join(cut_off)
                return KeyedError("tlsAgentsImport", f"Agents installed with the self-signed certificate at {names} will not accept this one "
                                  "and must be installed again. Use it anyway?", {"names": names}).refusal()
            self._install(fullchain, key_pem.strip() + "\n", passphrase if "ENCRYPTED" in key_pem else "")
            cfg = self.load_config()
            cfg["mode"] = "custom"
            cfg["last_issued_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
            cfg["last_acme_error"] = ""
            if enable_https:
                cfg["https_enabled"] = True
            # Auto-populate domain from cert CN/SAN if user hasn't set one yet
            if not cfg.get("domain"):
                info = inspect_cert_file(self.cert_path, source="custom")
                names = [str(n) for n in info.get("sans") or [info.get("cn") or ""]]
                first_dom = next((n for n in names if not n.startswith("*")), "")  # nobody can open https://*.example.com
                if first_dom:
                    cfg["domain"] = str(first_dom).strip().lower()
            self.save_config(cfg)
            status = self.reload_https()
            status["ok"] = True
            return status

    def _names_in_both(self, cert_pem: str, cfg: dict[str, Any]) -> list[str]:
        self._write(self.agent_cert_path, cert_pem, 0o644)  # to read its names; the listener writes its own here
        info = inspect_cert_file(self.agent_cert_path)
        new = [str(n) for n in info.get("sans") or [info.get("cn")] if n]
        by_address = any(_is_ip(n) for n in new)
        mine = [n for n in self._agent_names(cfg) if n != "localhost" and not n.startswith("127.") and n != "::1"]
        return [n for n in mine if (by_address if _is_ip(n) else _covers(new, n))]

    def issue_letsencrypt(
        self,
        domain: str | None = None,
        san_domains: str | list[str] | None = None,
        email: str | None = None,
        staging: bool | None = None,
        directory_url_override: str | None = None,
        try_port80_helper: bool = True,
    ) -> dict[str, Any]:
        with self._lock:
            cfg = self.load_config()
            dom = (domain if domain is not None else str(cfg.get("domain") or "")).strip().lower().rstrip(".")
            sans = (
                sanitize_domain_list(dom, san_domains)
                if san_domains is not None
                else sanitize_domain_list(dom, cfg.get("san_domains") or [])
            )
            em = (email if email is not None else str(cfg.get("acme_email") or "")).strip()
            use_staging = bool(staging) if staging is not None else bool(cfg.get("acme_staging"))

            if not directory_url_override:
                for d in sans:
                    if not is_valid_public_domain(d):
                        return _needs_public_name().refusal()
                if not sans:
                    return _needs_public_name().refusal()

            asked = {"domain": dom, "san_domains": [d for d in sans if d != dom], "acme_email": em, "acme_staging": use_staging}
            key = self._agent_key(cfg)  # with the same key, agents installed with the self-signed certificate accept this one too

        dir_url = directory_url_override or (ACME_STAGING_DIRECTORY if use_staging else ACME_PROD_DIRECTORY)
        try:
            client = AcmeV2Client(
                directory_url=dir_url,
                account_key_path=self.acme_account_key_path,
                challenge_store=self.challenge_store,
                email=em,
                try_port80_helper=try_port80_helper,
                log_fn=self.log,
            )
            fullchain_pem, key_pem = client.issue_certificate(sans, key=key)
            ok, err, valid_fullchain = validate_cert_and_key_pem(fullchain_pem, key_pem)
            if not ok:
                raise AcmeError(f"Issued certificate failed validation: {err}")

            with self._lock:
                self._install(valid_fullchain, key_pem)
                cfg = {**self.load_config(), **asked}  # only now: a failed try must not send browsers to a name without a certificate
                cfg["mode"] = "letsencrypt"
                cfg["https_enabled"] = True
                cfg["last_issued_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                cfg["last_acme_status"] = "issued_staging" if use_staging else "issued"
                cfg["last_acme_error"] = ""
                self.save_config(cfg)
                status = self.reload_https()
                status["ok"] = True
                return status
        except Exception as exc:
            err_msg = str(exc)
            with self._lock:
                cfg = self.load_config()
                cfg["last_acme_status"] = "error"
                cfg["last_acme_error"] = err_msg
                self.save_config(cfg)
            self.log(f"Let's Encrypt issuance failed: {err_msg}")
            return {"ok": False, "error": err_msg}

    def create_self_signed(self, extra_names: list[str] | str | None = None, enable_https: bool = True,
                           redirect_http: bool | None = None, days: int = 397, sure: bool = False) -> dict[str, Any]:
        """Self-signed certificate for LAN use: every local IP, the host name (+ .local) and any extra LAN
        names. 397 days complies with Apple/iOS/macOS TLS limits. Renewed automatically 30 days before.
        It always has the same key, because agents accept only that. What cuts agents off needs sure."""
        if isinstance(extra_names, str):
            extra_names = [x for x in re.split(r"[\s,;]+", extra_names) if x]
        extra = []
        for n in extra_names or []:
            try:
                n = _host_name(n)
            except KeyedError as exc:
                return exc.refusal()
            if n:
                extra.append(n)
        with self._lock:
            cfg = self.load_config()
            names = self._agent_names({**cfg, "selfsigned_names": extra})
            key = self._agent_key(cfg)
            if key is None and not sure and (cfg.get("mode") == "selfsigned" or self.agent_key_path.exists()):
                file = f"{self.tls_dir.name}/{self.agent_key_path.name}"
                return KeyedError("tlsKeyLost", "The saved key of the self-signed certificate cannot be read. With a new key, all agents that use it "
                                  f"must be installed again. To keep them, first put the file {file} back from a backup. Make a new key anyway?", {"file": file}).refusal()
            if cfg.get("mode") in ("letsencrypt", "custom") and not sure:
                return KeyedError("tlsAgentsSelf", "Agents installed with the current certificate do not trust a self-signed one and must be "
                                  "installed again. Create it anyway?").refusal()
            key = key or generate_p256_key()
            cert_pem, key_pem = generate_self_signed_p256_cert(names, days=days, key=key)
            self._write(self.agent_key_path, key_pem)
            self._install(cert_pem, key_pem)
            cfg["mode"] = "selfsigned"
            cfg["selfsigned_names"] = extra
            cfg["spki_sha256_b64"] = p256_spki_sha256_b64(cert_pem)
            cfg["last_issued_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
            cfg["last_acme_error"] = ""
            if enable_https:
                cfg["https_enabled"] = True
            if redirect_http is not None:
                cfg["redirect_http"] = bool(redirect_http)
            self.save_config(cfg)
            status = self.reload_https()
            status["ok"] = True
            status["names"] = names
            return status

    def pin_info(self) -> dict[str, str]:
        """Pins for agents and installers when the certificate is self-signed (else empty)."""
        cfg = self.load_config()
        if cfg.get("mode") != "selfsigned" or self._https_server is None:
            return {}
        info = inspect_cert_file(self.cert_path, source="selfsigned")
        fp = str(info.get("fingerprint_sha256") or "").replace(":", "").lower()
        b64 = str(cfg.get("spki_sha256_b64") or "")
        spki_hex = base64.b64decode(b64).hex() if b64 else ""
        # Agents get the public-key pin (survives renewals); cert_sha256 is shown to people to compare.
        return {"cert_sha256": fp, "spki_sha256": spki_hex, "spki_sha256_b64": b64} if fp else {}

    def clear_certificate(self) -> dict[str, Any]:
        """The key that agents accept stays: with it, a new self-signed certificate brings them back."""
        with self._lock:
            self.stop_https()
            self._agent_key(self.load_config())
            for p in (self.cert_path, self.key_path, self.passphrase_path, self.agent_cert_path):
                try:
                    if p.exists():
                        p.unlink()
                except OSError:
                    pass
            cfg = self.load_config()
            cfg["https_enabled"] = False
            cfg["redirect_http"] = False
            cfg["mode"] = "none"
            cfg["last_acme_error"] = ""
            self.save_config(cfg)
            status = self.get_status()
            status["ok"] = True
            return status

    def start_background_services(self) -> None:
        """Start HTTPS listener (if configured) and daily Let's Encrypt auto-renewal loop."""
        self.reload_https()
        if self._renew_thread is not None and self._renew_thread.is_alive():
            return

        def _loop() -> None:
            # Wait 60s after boot, then check every 12h
            if self._stop_event.wait(60.0):
                return
            while not self._stop_event.is_set():
                try:
                    cfg = self.load_config()
                    if cfg.get("mode") == "selfsigned":
                        info = inspect_cert_file(self.cert_path, source="selfsigned")
                        rem = info.get("days_remaining")
                        if not info.get("present") or (isinstance(rem, int) and rem < RENEW_THRESHOLD_DAYS):
                            res = self.create_self_signed(cfg.get("selfsigned_names") or [], enable_https=bool(cfg.get("https_enabled")))
                            self.log("Renewed the self-signed certificate. Its key stays, so agents stay connected." if res["ok"] else f"Self-signed certificate not renewed: {res['error']}")
                    if cfg.get("mode") == "letsencrypt" and cfg.get("auto_renew") and cfg.get("domain"):
                        info = inspect_cert_file(self.cert_path, source="letsencrypt")
                        rem = info.get("days_remaining")
                        if not info.get("present") or (isinstance(rem, int) and rem < RENEW_THRESHOLD_DAYS):
                            self.log(f"Auto-renewing Let's Encrypt certificate for {cfg.get('domain')} ({rem}d left)...")
                            self.issue_letsencrypt()
                except Exception as exc:
                    self.log(f"Auto-renewal check error: {exc}")
                if self._stop_event.wait(12 * 3600.0):
                    break

        self._renew_thread = threading.Thread(target=_loop, daemon=True)
        self._renew_thread.start()

    def shutdown(self) -> None:
        self._stop_event.set()
        self.stop_https()


# ---------------------------------------------------------------------------
# API routes (served by modules/core/lannoc_router.py). The server's one TlsServerManager is the tls_manager service.
# ---------------------------------------------------------------------------

def _mgr(req: Any) -> "TlsServerManager":
    return req.service("tls_manager")


def _route_status(req: Any) -> None:
    tm = _mgr(req)
    req.send(200, {"ok": True, **tm.get_status(), "pins": tm.pin_info()})


def _route_config(req: Any) -> None:
    req.send(200, {"ok": True, **_mgr(req).update_config(req.body())})


def _route_preflight(req: Any) -> None:
    body = req.body(allow_empty=True)
    mgr = _mgr(req)
    cfg = mgr.load_config()
    dom = str(body.get("domain") if "domain" in body else cfg.get("domain") or "").strip()
    hport = int(body.get("https_port") or cfg.get("https_port") or DEFAULT_HTTPS_PORT)
    req.send(200, run_tls_preflight(dom, https_port=hport, http_port=mgr.http_port))


def _route_letsencrypt_issue(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send_result(_mgr(req).issue_letsencrypt(
        domain=body.get("domain"),
        san_domains=body.get("san_domains"),
        email=body.get("email"),
        staging=body.get("staging"),
    ))


def _route_import(req: Any) -> None:
    body = req.body()
    req.send_result(_mgr(req).import_custom_certificate(
        cert_pem=str(body.get("cert_pem") or ""),
        key_pem=str(body.get("key_pem") or ""),
        chain_pem=str(body.get("chain_pem") or ""),
        passphrase=str(body.get("passphrase") or ""),
        enable_https=bool(body.get("enable_https", True)),
        sure=bool(body.get("sure")),
    ))


def _route_self_signed(req: Any) -> None:
    body = req.body(allow_empty=True)
    names = [str(n) for n in (body.get("names") or []) if str(n).strip()]
    # The address the browser used (in Docker the container cannot see the host's LAN IP itself).
    host_hdr = str(req.headers.get("Host") or "").strip()
    if host_hdr.startswith("["):
        host_hdr = host_hdr[1:].split("]", 1)[0]
    elif host_hdr.count(":") == 1:
        host_hdr = host_hdr.split(":", 1)[0]
    if host_hdr and re.fullmatch(r"[A-Za-z0-9.:_-]{1,253}", host_hdr):
        names.append(host_hdr)
    req.send_result(_mgr(req).create_self_signed(
        extra_names=names,
        enable_https=bool(body.get("enable_https", True)),
        redirect_http=(bool(body["redirect_http"]) if "redirect_http" in body else None),
        sure=bool(body.get("sure")),
    ))


def _route_clear(req: Any) -> None:
    req.send(200, _mgr(req).clear_certificate())


ROUTES = [
    ("GET",  "/api/tls/status",            _route_status,            None),
    ("POST", "/api/tls/config",            _route_config,            None),
    ("POST", "/api/tls/preflight",         _route_preflight,         None),
    ("POST", "/api/tls/letsencrypt/issue", _route_letsencrypt_issue, None),
    ("POST", "/api/tls/import",            _route_import,            None),
    ("POST", "/api/tls/self-signed",       _route_self_signed,       None),
    ("POST", "/api/tls/clear",             _route_clear,             None),
]
