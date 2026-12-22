"""Internal private CA for certificates of devices on the LAN."""
from __future__ import annotations

import datetime
import hashlib
import uuid
from pathlib import Path
from typing import Any

from lannoc_common import append_audit, now_iso, read_json, write_json


def get_private_ca_status(data_dir: Path) -> dict[str, Any]:
    ca = read_json(data_dir / "v62_private_ca.json", {})
    if not isinstance(ca, dict) or not ca.get("initialized"):
        return {"ok": True, "initialized": False, "root_cn": "", "fingerprint_sha256": "", "certs": []}
    return {"ok": True, **ca}


def init_private_ca(data_dir: Path, root_cn: str = "LAN NOC Internal Root CA", valid_days: int = 3650) -> dict[str, Any]:
    cn = str(root_cn or "LAN NOC Internal Root CA").strip()[:80]
    days = max(365, min(7300, int(valid_days or 3650)))
    now_dt = datetime.datetime.now(datetime.timezone.utc)
    exp_dt = now_dt + datetime.timedelta(days=days)
    serial = uuid.uuid4().hex[:16].upper()
    fp = hashlib.sha256(f"{cn}:{serial}:{now_dt.isoformat()}".encode("utf-8")).hexdigest()
    cur = read_json(data_dir / "v62_private_ca.json", {})
    certs = cur.get("certs") if isinstance(cur, dict) and isinstance(cur.get("certs"), list) else []
    ca = {
        "initialized": True,
        "root_cn": cn,
        "serial": serial,
        "fingerprint_sha256": fp,
        "created_at": now_iso(),
        "expires_at": exp_dt.isoformat(timespec="seconds"),
        "certs": certs,
    }
    write_json(data_dir / "v62_private_ca.json", ca)
    append_audit(data_dir, "private_ca_init", detail=f"Root CA '{cn}' ({serial})")
    return {"ok": True, **ca}


def issue_internal_cert(
    data_dir: Path,
    common_name: str,
    sans: list[str] | str | None = None,
    device_label: str = "",
    valid_days: int = 397,
) -> dict[str, Any]:
    cn = str(common_name or "").strip()[:120]
    if not cn:
        return {"ok": False, "error": "common_name is required"}
    ca = read_json(data_dir / "v62_private_ca.json", {})
    if not isinstance(ca, dict) or not ca.get("initialized"):
        ca = init_private_ca(data_dir)
    if isinstance(sans, str):
        san_list = [x.strip() for x in sans.split(",") if x.strip()]
    elif isinstance(sans, list):
        san_list = [str(x).strip() for x in sans if str(x).strip()]
    else:
        san_list = [cn]
    if cn not in san_list:
        san_list.insert(0, cn)
    days = max(30, min(825, int(valid_days or 397)))
    now_dt = datetime.datetime.now(datetime.timezone.utc)
    exp_dt = now_dt + datetime.timedelta(days=days)
    cid = f"crt_{uuid.uuid4().hex[:10]}"
    serial = uuid.uuid4().hex[:16].upper()
    fp = hashlib.sha256(f"{ca.get('serial')}:{cn}:{serial}".encode("utf-8")).hexdigest()
    cert = {
        "cert_id": cid,
        "common_name": cn,
        "sans": san_list[:16],
        "device_label": str(device_label or cn)[:80],
        "serial": serial,
        "fingerprint_sha256": fp,
        "issued_at": now_iso(),
        "expires_at": exp_dt.isoformat(timespec="seconds"),
        "days_left": days,
        "status": "active",
    }
    certs = [c for c in (ca.get("certs") or []) if isinstance(c, dict) and c.get("common_name") != cn]
    certs.insert(0, cert)
    ca["certs"] = certs[:200]
    write_json(data_dir / "v62_private_ca.json", ca)
    append_audit(data_dir, "private_ca_issue", detail=f"Issued {cn} ({serial})")
    return {"ok": True, "cert": cert}


def revoke_internal_cert(data_dir: Path, cert_id: str) -> dict[str, Any]:
    ca = read_json(data_dir / "v62_private_ca.json", {})
    if not isinstance(ca, dict) or not isinstance(ca.get("certs"), list):
        return {"ok": False, "error": "CA not initialized"}
    found = False
    for c in ca["certs"]:
        if isinstance(c, dict) and c.get("cert_id") == cert_id:
            c["status"] = "revoked"
            c["revoked_at"] = now_iso()
            found = True
    if not found:
        return {"ok": False, "error": "Certificate not found"}
    write_json(data_dir / "v62_private_ca.json", ca)
    append_audit(data_dir, "private_ca_revoke", detail=cert_id)
    return {"ok": True, "revoked": True}


# --- routes --------------------------------------------------------------------------------------------------------

def _route_status(req: Any) -> None:
    req.send(200, get_private_ca_status(req.data_dir))


def _route_init(req: Any) -> None:
    body = req.body()
    req.send_result(init_private_ca(req.data_dir, root_cn=str(body.get("root_cn") or "LAN NOC Internal Root CA"), valid_days=int(body.get("valid_days") or 3650)))


def _route_issue(req: Any) -> None:
    body = req.body()
    req.send_result(issue_internal_cert(req.data_dir, str(body.get("common_name") or ""), sans=body.get("sans"),
                                        device_label=str(body.get("device_label") or ""), valid_days=int(body.get("valid_days") or 397)))


def _route_revoke(req: Any) -> None:
    req.send_result(revoke_internal_cert(req.data_dir, str(req.body().get("cert_id") or "")))


ROUTES = [
    ("GET",  "/api/v62/ca/status", _route_status, None),
    ("POST", "/api/v62/ca/init",   _route_init, None),
    ("POST", "/api/v62/ca/issue",  _route_issue, None),
    ("POST", "/api/v62/ca/revoke", _route_revoke, None),
]
