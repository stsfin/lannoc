#!/usr/bin/env python3
"""Z9 Control Center — Internal & External TLS Certificate Expiry Radar.

Auto-probes HTTPS/LDAPS/Proxmox/iDRAC/switch/reverse-proxy ports discovered
from the LAN Map topology plus user-defined custom domains, computing 30/14/7d
expiry alerts and full certificate metadata for the 1-click cert chain inspector.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import socket
import ssl
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from lannoc_cert_info import decode_certificate

from lannoc_common import first_node_ip

_LOCK = threading.RLock()
_HOST_RE = re.compile(r"^[A-Za-z0-9._:-]{1,253}$")
_TLS_PORTS_DEFAULT = (443, 636, 8006, 8443, 9443)


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "tls_radar.json"


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now_utc().isoformat().replace("+00:00", "Z")


def _load(data_dir: Path) -> dict[str, Any]:
    p = _store_path(data_dir)
    base: dict[str, Any] = {"targets": [], "results": {}, "last_scan_at": ""}
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                base.update(raw)
        except Exception:
            pass
    return base


def _save(data_dir: Path, st: dict[str, Any]) -> None:
    p = _store_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def classify_expiry(days_left: int | None) -> str:
    if days_left is None:
        return "error"
    if days_left <= 0:
        return "expired"
    if days_left <= 7:
        return "critical"
    if days_left <= 14:
        return "urgent"
    if days_left <= 30:
        return "warning"
    return "ok"


def _flatten_x509_name(name_tuple: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    if not name_tuple:
        return out
    for rdn in name_tuple:
        for k, v in rdn:
            out[str(k)] = str(v)
    return out


def _parse_asn1_time(val: str) -> datetime | None:
    s = str(val or "").strip()
    if not s:
        return None
    for fmt in ("%b %d %H:%M:%S %Y %Z", "%b  %d %H:%M:%S %Y %Z"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
        except Exception:
            pass
    return None


def probe_tls_endpoint(host: str, port: int = 443, sni: str = "", timeout: float = 4.0) -> dict[str, Any]:
    """Connect to `host:port` over TLS and inspect its leaf certificate (falls back
    to unverified TLS for internal/self-signed Proxmox/iDRAC/switch certificates)."""
    h = str(host or "").strip()
    p = max(1, min(65535, int(port or 443)))
    server_name = str(sni or h).strip()
    verified = True
    cert_dict: dict[str, Any] = {}
    der_bytes = b""
    proto = ""
    cipher_name = ""
    verify_err = ""

    def _connect(ctx: ssl.SSLContext):
        with socket.create_connection((h, p), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=server_name) as ssock:
                return (
                    ssock.getpeercert(binary_form=False) or {},
                    ssock.getpeercert(binary_form=True) or b"",
                    ssock.version() or "",
                    (ssock.cipher() or ("", "", 0))[0],
                )

    try:
        ctx = ssl.create_default_context()
        cert_dict, der_bytes, proto, cipher_name = _connect(ctx)
    except ssl.SSLCertVerificationError as e:
        verified = False
        verify_err = str(e)[:160]
        try:
            ctx2 = ssl._create_unverified_context()
            _, der_bytes, proto, cipher_name = _connect(ctx2)
            cert_dict = decode_certificate(der_bytes)  # not verified: ssl itself gives no fields
        except Exception as e2:
            return {
                "ok": False,
                "host": h,
                "port": p,
                "severity": "error",
                "error": str(e2)[:180],
                "checked_at": _now_iso(),
            }
    except Exception as e:
        return {
            "ok": False,
            "host": h,
            "port": p,
            "severity": "error",
            "error": str(e)[:180],
            "checked_at": _now_iso(),
        }

    subj = _flatten_x509_name(cert_dict.get("subject"))
    iss = _flatten_x509_name(cert_dict.get("issuer"))
    sans = [str(v) for (t, v) in (cert_dict.get("subjectAltName") or []) if t in ("DNS", "IP Address")][:20]
    nb_dt = _parse_asn1_time(cert_dict.get("notBefore") or "")
    na_dt = _parse_asn1_time(cert_dict.get("notAfter") or "")
    days_left: int | None = None
    if na_dt:
        days_left = int((na_dt - _now_utc()).total_seconds() // 86400)
    fp = hashlib.sha256(der_bytes).hexdigest() if der_bytes else ""
    self_signed = bool(subj and iss and subj == iss) or (not verified and "self" in verify_err.lower())
    return {
        "ok": True,
        "host": h,
        "port": p,
        "subject_cn": subj.get("commonName") or server_name,
        "subject": subj,
        "issuer_cn": iss.get("commonName") or iss.get("organizationName") or ("Self-signed" if self_signed else "Unknown"),
        "issuer": iss,
        "sans": sans,
        "not_before": nb_dt.isoformat().replace("+00:00", "Z") if nb_dt else "",
        "not_after": na_dt.isoformat().replace("+00:00", "Z") if na_dt else "",
        "days_left": days_left,
        "severity": classify_expiry(days_left),
        "verified": verified,
        "self_signed": self_signed,
        "verify_error": verify_err,
        "sha256": fp,
        "protocol": proto,
        "cipher": cipher_name,
        "checked_at": _now_iso(),
    }


def discover_topology_targets(data_dir: Path) -> list[dict[str, Any]]:
    """Auto-discover HTTPS/LDAPS/Proxmox/iDRAC targets from topology.json."""
    topo_path = Path(data_dir) / "topology.json"
    if not topo_path.exists():
        return []
    try:
        topo = json.loads(topo_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    for n in (topo.get("nodes") or []):
        if not isinstance(n, dict):
            continue
        ip = first_node_ip(n)
        label = str(n.get("label") or n.get("name") or ip or "Host")[:64]
        ports = [p for k in ("open_ports", "ports", "services") if isinstance(n.get(k), list) for p in n[k]]
        if ip and _HOST_RE.match(ip):
            for p in ports:
                try:
                    pi = int(p.get("port") if isinstance(p, dict) else p)
                except (TypeError, ValueError):
                    continue
                if pi in _TLS_PORTS_DEFAULT and (ip, pi) not in seen:
                    seen.add((ip, pi))
                    out.append({"id": f"topo_{ip}_{pi}", "host": ip, "port": pi, "label": f"{label} (:{pi})", "source": "topology"})
        url = str(n.get("url") or n.get("web_url") or "").strip()
        m = re.match(r"^https://([A-Za-z0-9._-]+)(?::(\d+))?", url, re.I)
        if m:
            uh = m.group(1)
            up = int(m.group(2) or 443)
            if (uh, up) not in seen:
                seen.add((uh, up))
                out.append({"id": f"topo_{uh}_{up}", "host": uh, "port": up, "label": label, "source": "topology"})
    return out[:60]


def add_target(data_dir: Path, host: str, port: int = 443, label: str = "") -> dict[str, Any]:
    h = str(host or "").strip()
    h = re.sub(r"^https?://", "", h, flags=re.I).split("/")[0].strip()
    if ":" in h and not h.startswith("["):
        parts = h.rsplit(":", 1)
        if parts[1].isdigit():
            h, port = parts[0], int(parts[1])
    if not h or not _HOST_RE.match(h):
        return {"ok": False, "error": "Invalid hostname or IP"}
    try:
        p = max(1, min(65535, int(port or 443)))
    except (TypeError, ValueError):
        return {"ok": False, "error": "Invalid port"}
    lbl = str(label or f"{h}:{p}").strip()[:80]
    with _LOCK:
        st = _load(data_dir)
        for existing in st["targets"]:
            if existing.get("host", "").lower() == h.lower() and int(existing.get("port") or 443) == p:
                existing["label"] = lbl
                _save(data_dir, st)
                return {"ok": True, "target": existing}
        rec = {"id": f"tls_{secrets.token_hex(5)}", "host": h, "port": p, "label": lbl, "source": "custom"}
        st["targets"].append(rec)
        _save(data_dir, st)
    return {"ok": True, "target": rec}


def delete_target(data_dir: Path, target_id: str) -> dict[str, Any]:
    tid = str(target_id or "").strip()
    if not tid:
        return {"ok": False, "error": "id is required"}
    with _LOCK:
        st = _load(data_dir)
        kept = [t for t in st["targets"] if t.get("id") != tid]
        if len(kept) == len(st["targets"]):
            return {"ok": False, "error": "Target not found"}
        st["targets"] = kept
        st.get("results", {}).pop(tid, None)
        _save(data_dir, st)
    return {"ok": True, "deleted": tid}


def list_targets_and_results(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
    topo = discover_topology_targets(data_dir)
    custom = list(st.get("targets") or [])
    seen = {(t["host"].lower(), int(t["port"])) for t in custom}
    all_targets = custom + [t for t in topo if (t["host"].lower(), int(t["port"])) not in seen]
    results = st.get("results") or {}
    rows = []
    for t in all_targets:
        r = results.get(t["id"]) or {}
        rows.append({**t, "result": r})
    expiring_30 = sum(1 for x in rows if x["result"].get("severity") in ("warning", "urgent", "critical", "expired"))
    return {
        "ok": True,
        "targets": rows,
        "last_scan_at": st.get("last_scan_at") or "",
        "expiring_count": expiring_30,
    }


def scan_all_targets(
    data_dir: Path,
    probe_fn: Callable[[str, int], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    info = list_targets_and_results(data_dir)
    fn = probe_fn or (lambda h, p: probe_tls_endpoint(h, p))

    def _one(t: dict[str, Any]) -> dict[str, Any]:
        try:
            return fn(t["host"], int(t["port"]))
        except Exception as e:
            return {"ok": False, "host": t["host"], "port": t["port"], "severity": "error", "error": str(e)[:160], "checked_at": _now_iso()}

    with ThreadPoolExecutor(max_workers=12) as pool:  # one by one, 60 silent hosts took 4 minutes
        new_res = dict(zip([t["id"] for t in info["targets"]], pool.map(_one, info["targets"])))
    with _LOCK:
        st = _load(data_dir)
        st["results"] = new_res
        st["last_scan_at"] = _now_iso()
        _save(data_dir, st)
    return list_targets_and_results(data_dir)


# ── HTTP routes (served through modules/core/lannoc_router.py) ──────────────

def route_list(req: Any) -> None:
    req.send(200, list_targets_and_results(req.data_dir))


def route_add(req: Any) -> None:
    body = req.body()
    req.send_result(add_target(req.data_dir, str(body.get("host") or ""), int(body.get("port") or 443), str(body.get("label") or "")))


def route_delete(req: Any) -> None:
    body = req.body()
    req.send_result(delete_target(req.data_dir, str(body.get("id") or "")), fail_status=404)


def route_scan(req: Any) -> None:
    req.send(200, scan_all_targets(req.data_dir))


ROUTES = [
    ("GET", "/api/v56/tls-radar", route_list, "ops_radars"),
    ("POST", "/api/v56/tls-radar/targets/add", route_add, "ops_radars"),
    ("POST", "/api/v56/tls-radar/targets/delete", route_delete, "ops_radars"),
    ("POST", "/api/v56/tls-radar/scan", route_scan, "ops_radars"),
]
