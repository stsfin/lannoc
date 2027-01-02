"""Password manager: TLS certificates with their encrypted private key, and the certificates that Z9 has seen on devices."""
from __future__ import annotations

import datetime
import hashlib
import re
import secrets
import ssl
from pathlib import Path
from typing import Any

from z9_cert_info import decode_certificate
from z9_common import KeyedError, now_iso
from z9_passwords_items import need_row
from z9_passwords_store import Person, change, changed_meanwhile, log, need_folder, same_key, sealed, whole

_BLOCK = re.compile(r"-----BEGIN CERTIFICATE-----[A-Za-z0-9+/=\s]+?-----END CERTIFICATE-----")
MAX_PEM = 65_536


def _names(part: Any) -> dict[str, str]:
    return {k: v for row in part or () for k, v in row}


def _day(text: Any) -> str:
    return datetime.datetime.fromtimestamp(ssl.cert_time_to_seconds(str(text)), datetime.timezone.utc).date().isoformat()


def read_pem(text: Any) -> dict[str, Any]:
    """Everything that Z9 shows of a certificate comes from the certificate itself. Those after the first are its chain."""
    text = str(text or "").strip()
    if "PRIVATE KEY" in text:
        raise KeyedError("pwErrCertHasKey", "There is a private key in the field for the certificate. Paste it into its own field: only there is it encrypted.")
    blocks = _BLOCK.findall(text)
    try:
        der = ssl.PEM_cert_to_DER_cert(blocks[0]) if blocks and len(text) <= MAX_PEM else b""
        cert = decode_certificate(der)
        subject, issuer = _names(cert["subject"]), _names(cert["issuer"])
        sans = [str(v)[:160] for _kind, v in cert.get("subjectAltName") or ()][:50]
        return {"commonName": (subject.get("commonName") or (sans or [""])[0])[:160], "sans": sans, "issuer": (issuer.get("organizationName") or issuer.get("commonName") or "")[:160],
                "notBefore": _day(cert["notBefore"]), "notAfter": _day(cert["notAfter"]), "fingerprint": hashlib.sha256(der).hexdigest(), "certPem": "\n".join(blocks)}
    except (KeyError, ValueError):
        raise KeyedError("pwErrCertPem", "This is no certificate in PEM format. It starts with -----BEGIN CERTIFICATE-----.") from None


def save_cert(data_dir: Path, who: Person, body: dict[str, Any]) -> dict[str, Any]:
    """encPrivateKey: the encrypted key. Left out, a certificate keeps the one it has."""
    now, facts = now_iso(), read_pem(body.get("certPem"))
    facts.update(name=str(body.get("name") or facts["commonName"]).strip()[:140], **({"cmdbItemId": str(body["cmdbItemId"] or "").strip()[:80]} if "cmdbItemId" in body else {}))
    key = body.get("encPrivateKey")
    private = {**sealed(key, ("ciphertext", "iv"))} if key else None

    def run(doc: dict[str, Any]) -> dict[str, Any]:
        folder = need_folder(doc, body.get("folderId"), who, "write")
        same_key(folder, body.get("keyVersion"))
        if private:
            facts["encPrivateKey"] = {**private, "keyVersion": folder["keyVersion"]}
        if not body.get("id"):
            rec = {"id": "pwc_" + secrets.token_hex(8), "folderId": folder["id"], "cmdbItemId": "", "encPrivateKey": None, **facts, "version": 1,
                   "createdBy": who.name, "updatedBy": who.name, "createdAt": now, "updatedAt": now}
            doc["certs"].append(rec)
            log(doc, "cert_create", who.name, folder=folder["id"], item=rec["id"], detail=rec["name"])
            return rec
        rec, old = need_row(doc, "cert", body["id"], who, "write")
        if whole(body.get("version"), 0) != rec["version"] or (old["id"] != folder["id"] and rec.get("encPrivateKey") and not private):
            raise changed_meanwhile()  # the private key is encrypted with the key of the other folder
        rec.update(facts, folderId=folder["id"], version=rec["version"] + 1, updatedBy=who.name, updatedAt=now)
        if old["id"] != folder["id"]:
            log(doc, "cert_delete", who.name, folder=old["id"], item=rec["id"], detail=f"{rec['name']} → {folder['name']}")
        log(doc, "cert_update", who.name, folder=folder["id"], item=rec["id"], detail=rec["name"])
        return rec

    return change(data_dir, run)


def delete_cert(data_dir: Path, who: Person, cert_id: Any) -> None:
    def run(doc: dict[str, Any]) -> None:
        rec, folder = need_row(doc, "cert", cert_id, who, "write")
        doc["certs"].remove(rec)
        log(doc, "cert_delete", who.name, folder=folder["id"], item=rec["id"], detail=rec["name"])

    change(data_dir, run)


def seen_certs(topo: dict[str, Any], settings: dict[str, Any], only: set[str]) -> list[dict[str, Any]]:
    """The certificates that Z9 watches, and those that a scan found on devices. only: names and addresses of one device, or all without any."""
    out, only = [], {x.casefold() for x in only}

    def wanted(*names: Any) -> bool:
        return not only or bool(only & {str(n or "").casefold() for n in names})

    for x in settings.get("trackedDomainsCerts") or []:
        if isinstance(x, dict) and x.get("type") == "ssl" and x.get("target") and wanted(x["target"]):
            port = whole(x.get("port"), 443)
            out.append({"name": f"{x['target']}{'' if port == 443 else f':{port}'}", "issuer": str(x.get("issuer") or ""), "notAfter": str(x.get("expiresAt") or "")[:10]})
    for n in topo.get("nodes") or []:
        if not isinstance(n, dict) or not wanted(n.get("id"), n.get("label"), n.get("ip")):
            continue
        for s in n.get("services") if isinstance(n.get("services"), list) else []:
            if isinstance(s, dict) and isinstance(s.get("certDaysLeft"), int):
                try:
                    checked = datetime.date.fromisoformat(str(s.get("checkedAt") or "")[:10])  # the days were counted then
                except ValueError:
                    checked = datetime.date.today()
                out.append({"name": f"{n.get('label') or n.get('id')}:{whole(s.get('port'), 443)}", "issuer": str(s.get("certIssuer") or ""), "notAfter": (checked + datetime.timedelta(days=s["certDaysLeft"])).isoformat()})
    return sorted(out, key=lambda c: c["notAfter"] or "9")