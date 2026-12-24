"""A private certificate authority for devices on the LAN: one root certificate to install on your computers, and server
certificates signed by it for switches, NAS boxes and the like. Everything is made here, without OpenSSL.

The root key is in private_ca/root.key.pem in the data folder. The key of a certificate is handed out once and not kept."""
from __future__ import annotations

import datetime
import hashlib
import ipaddress
import os
import re
import secrets
import threading
import uuid
from pathlib import Path
from typing import Any

from lannoc_common import append_audit, list_full, now_iso, read_json, write_json
from lannoc_tls import (
    _der_bitstr, _der_int, _der_octets, _der_oid, _der_seq, _der_set, _der_tlv, _der_utf8, _pem_decode_first, _pem_encode,
    generate_p256_key, load_p256_private_key_from_pem, p256_private_key_to_pem, p256_sign_rs,
)

DEFAULT_ROOT_CN = "Z9 Control Center Internal Root CA"
MAX_CERTS, MAX_NAMES = 200, 32
_LOCK = threading.Lock()
_NAME_RE = re.compile(r"(?=.{1,253}\Z)(\*\.)?[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*")


def _list_file(data_dir: Path) -> Path:
    return data_dir / "v62_private_ca.json"


def _key_file(data_dir: Path) -> Path:
    return data_dir / "private_ca" / "root.key.pem"


def _load(data_dir: Path) -> dict[str, Any]:
    """{} when there is no CA. Versions before 5.26 kept only a list and never made a key or a certificate: that is no CA."""
    ca = read_json(_list_file(data_dir), {})
    return ca if isinstance(ca, dict) and ca.get("root_pem") and _key_file(data_dir).exists() else {}


def _expired(ca_or_cert: dict[str, Any]) -> bool:
    return datetime.datetime.fromisoformat(ca_or_cert["expires_at"]) <= datetime.datetime.now(datetime.timezone.utc)


def _public(ca: dict[str, Any]) -> dict[str, Any]:
    now = datetime.datetime.now(datetime.timezone.utc)
    certs = [{**c, "days_left": (datetime.datetime.fromisoformat(c["expires_at"]) - now).days} for c in ca.get("certs") or []]
    return {"ok": True, "initialized": True, **ca, "expired": _expired(ca), "certs": certs}


def get_private_ca_status(data_dir: Path) -> dict[str, Any]:
    ca = _load(data_dir)
    return _public(ca) if ca else {"ok": True, "initialized": False, "root_cn": "", "fingerprint_sha256": "", "root_pem": "", "certs": []}


# --- certificates ---------------------------------------------------------------------------------------------------

def _public_point(key: tuple[int, int, int]) -> bytes:
    return b"\x04" + key[1].to_bytes(32, "big") + key[2].to_bytes(32, "big")


def _extension(oid: str, value: bytes, critical: bool = False) -> bytes:
    return _der_seq(_der_oid(oid), *([_der_tlv(0x01, b"\xff")] if critical else []), _der_octets(value))


def _time(at: datetime.datetime) -> bytes:
    return _der_tlv(0x17, at.strftime("%y%m%d%H%M%SZ").encode("ascii")) if at.year < 2050 else _der_tlv(0x18, at.strftime("%Y%m%d%H%M%SZ").encode("ascii"))


def _certificate(subject: str, issuer: str, key: tuple[int, int, int], signer: tuple[int, int, int], start: datetime.datetime,
                 end: datetime.datetime, names: list[str] | None = None) -> tuple[str, str, str]:
    """(PEM, serial, SHA-256 fingerprint). With names it is a server certificate, without them the root."""
    def name(cn: str) -> bytes:
        return _der_seq(_der_set(_der_seq(_der_oid("2.5.4.3"), _der_utf8(cn))))

    def alt(value: str) -> bytes:  # a browser ignores an address written as a name
        try:
            return _der_tlv(0x87, ipaddress.ip_address(value).packed)
        except ValueError:
            return _der_tlv(0x82, value.encode("ascii"))
    key_id, signer_id = (hashlib.sha1(_public_point(k)).digest() for k in (key, signer))
    exts = [_extension("2.5.29.14", _der_octets(key_id)), _extension("2.5.29.35", _der_seq(_der_tlv(0x80, signer_id)))]
    if names is None:
        exts += [_extension("2.5.29.19", _der_seq(_der_tlv(0x01, b"\xff"), _der_int(0)), critical=True),  # a CA, with no CA below it
                 _extension("2.5.29.15", _der_tlv(0x03, b"\x01\x06"), critical=True)]                       # signs certificates and revocation lists
    else:
        exts += [_extension("2.5.29.19", _der_seq(), critical=True),
                 _extension("2.5.29.15", _der_tlv(0x03, b"\x07\x80"), critical=True),                       # digital signature
                 _extension("2.5.29.37", _der_seq(_der_oid("1.3.6.1.5.5.7.3.1"))),                          # TLS server
                 _extension("2.5.29.17", _der_seq(*[alt(n) for n in names]))]
    serial = secrets.randbits(120) | (1 << 119)
    algorithm = _der_seq(_der_oid("1.2.840.10045.4.3.2"))
    body = _der_seq(
        _der_tlv(0xA0, _der_int(2)), _der_int(serial), algorithm, name(issuer), _der_seq(_time(start), _time(end)), name(subject),
        _der_seq(_der_seq(_der_oid("1.2.840.10045.2.1"), _der_oid("1.2.840.10045.3.1.7")), _der_bitstr(_public_point(key))),
        _der_tlv(0xA3, _der_seq(*exts)))
    r, s = p256_sign_rs(signer[0], body)
    der = _der_seq(body, algorithm, _der_bitstr(_der_seq(_der_int(r), _der_int(s))))
    return _pem_encode("CERTIFICATE", der), f"{serial:X}", hashlib.sha256(der).hexdigest()


def _span(days: int) -> tuple[datetime.datetime, datetime.datetime]:
    start = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0) - datetime.timedelta(minutes=5)
    return start, start + datetime.timedelta(days=days)


def init_private_ca(data_dir: Path, root_cn: str = DEFAULT_ROOT_CN, valid_days: int = 3650, actor: str = "admin") -> dict[str, Any]:
    cn = " ".join(str(root_cn or "").split())[:64] or DEFAULT_ROOT_CN
    with _LOCK:
        old = _load(data_dir)
        if old and not _expired(old):
            return {"ok": False, "error_key": "caErrExists", "error": "There is a CA already. A new root would make every certificate it issued invalid."}
        start, end = _span(max(365, min(7300, int(valid_days or 3650))))
        key = generate_p256_key()
        pem, serial, fingerprint = _certificate(cn, cn, key, key, start, end)
        path = _key_file(data_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as fh:
            fh.write(p256_private_key_to_pem(*key))
        ca = {"root_cn": cn, "serial": serial, "fingerprint_sha256": fingerprint, "created_at": now_iso(), "expires_at": end.isoformat(),
              "root_pem": pem, "certs": []}
        write_json(_list_file(data_dir), ca)
    append_audit(data_dir, "private_ca_init", actor=actor, detail=f"{cn} ({serial})")
    return _public(ca)


def _clean_name(raw: Any) -> str:
    """A host name, *.name or address as it goes into a certificate; "" when it is none of them."""
    text = str(raw or "").strip(" ").lower().rstrip(".")
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        pass
    try:
        text = text if text.isascii() else text.encode("idna").decode("ascii")
    except UnicodeError:
        return ""
    return text if _NAME_RE.fullmatch(text) else ""


def issue_internal_cert(data_dir: Path, common_name: str, sans: list[str] | str | None = None, device_label: str = "",
                        valid_days: int = 397, actor: str = "admin") -> dict[str, Any]:
    """The answer holds cert_pem (the certificate and the root) and key_pem, which is not stored."""
    extra = sans.split(",") if isinstance(sans, str) else sans if isinstance(sans, list) else []
    wanted = [common_name, *[x for x in extra if str(x).strip()]]
    names = [_clean_name(x) for x in wanted]
    if not all(names):
        bad = str(wanted[names.index("")] or "")[:80]
        return {"ok": False, "error_key": "caErrName", "error_params": {"name": bad}, "error": f"Not a host name or IP address: {bad}"}
    names = list(dict.fromkeys(names))
    if len(names) > MAX_NAMES:
        raise list_full(MAX_NAMES)
    with _LOCK:
        ca = _load(data_dir)
        if not ca:
            return {"ok": False, "error_key": "caErrNoCa", "error": "Set up the root CA first."}
        if _expired(ca):
            return {"ok": False, "error_key": "caErrExpired", "error": "The root certificate has expired. Set up a new root CA."}
        while len(ca["certs"]) >= MAX_CERTS:  # the oldest expired or revoked one makes room, never one in use
            gone = next((c for c in reversed(ca["certs"]) if _expired(c) or c["status"] == "revoked"), None)
            if not gone:
                raise list_full(MAX_CERTS)
            ca["certs"].remove(gone)
        root_key = load_p256_private_key_from_pem(_key_file(data_dir).read_text(encoding="ascii"))
        start, end = _span(max(30, min(825, int(valid_days or 397))))
        end = min(end, datetime.datetime.fromisoformat(ca["expires_at"]))
        key = generate_p256_key()
        pem, serial, fingerprint = _certificate(names[0][:64], ca["root_cn"], key, root_key, start, end, names)
        cert = {"cert_id": f"crt_{uuid.uuid4().hex[:10]}", "common_name": names[0], "sans": names, "device_label": str(device_label or names[0])[:80],
                "serial": serial, "fingerprint_sha256": fingerprint, "issued_at": now_iso(), "expires_at": end.isoformat(), "status": "active"}
        ca["certs"] = [cert, *ca["certs"]]
        write_json(_list_file(data_dir), ca)
    append_audit(data_dir, "private_ca_issue", actor=actor, detail=f"{names[0]} ({serial})")
    return {"ok": True, "cert": cert, "cert_pem": pem + ca["root_pem"], "key_pem": p256_private_key_to_pem(*key)}


def revoke_internal_cert(data_dir: Path, cert_id: str, actor: str = "admin") -> dict[str, Any]:
    """Marks it in the list. Nothing tells the devices: they accept it until it expires."""
    with _LOCK:
        ca = _load(data_dir)
        cert = next((c for c in ca.get("certs") or [] if c.get("cert_id") == cert_id), None)
        if not cert:
            return {"ok": False, "error_key": "caErrNoCert", "error": "Certificate not found."}
        cert.update(status="revoked", revoked_at=now_iso())
        write_json(_list_file(data_dir), ca)
    append_audit(data_dir, "private_ca_revoke", actor=actor, detail=f"{cert['common_name']} ({cert['serial']})")
    return {"ok": True, "revoked": True}


# --- routes --------------------------------------------------------------------------------------------------------

def _confirmed(req: Any, body: dict[str, Any]) -> str:
    """Who is acting. Whoever can issue a certificate can pose as any site to computers that trust the root."""
    ok, step_up = req.require_step_up(body, "Confirm with the Admin PIN, a passkey or single sign-on, and try again.", "v87StepUpNeeded")
    return req.actor(step_up) if ok else ""


def _route_status(req: Any) -> None:
    req.send(200, get_private_ca_status(req.data_dir))


def _route_init(req: Any) -> None:
    body = req.body(allow_empty=True)
    if who := _confirmed(req, body):
        req.send_result(init_private_ca(req.data_dir, root_cn=str(body.get("root_cn") or ""), valid_days=int(body.get("valid_days") or 3650), actor=who))


def _route_issue(req: Any) -> None:
    body = req.body()
    if who := _confirmed(req, body):
        req.send_result(issue_internal_cert(req.data_dir, str(body.get("common_name") or ""), sans=body.get("sans"),
                                            device_label=str(body.get("device_label") or ""), valid_days=int(body.get("valid_days") or 397), actor=who))


def _route_revoke(req: Any) -> None:
    body = req.body()
    if who := _confirmed(req, body):
        req.send_result(revoke_internal_cert(req.data_dir, str(body.get("cert_id") or ""), actor=who))


ROUTES = [
    ("GET",  "/api/v62/ca/status", _route_status, None),
    ("POST", "/api/v62/ca/init",   _route_init, None),
    ("POST", "/api/v62/ca/issue",  _route_issue, None),
    ("POST", "/api/v62/ca/revoke", _route_revoke, None),
]
