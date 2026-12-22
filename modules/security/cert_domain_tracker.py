"""Zero-dependency Domain (RDAP) & SSL/TLS Certificate Renewal Tracker."""

from __future__ import annotations

import datetime
import json
import re
import socket
import ssl
import urllib.error
import urllib.request
from typing import Any


DOMAIN_RE = re.compile(r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,24}$")


def _parse_iso_dt(raw: str) -> datetime.datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt
    except Exception:
        return None


def check_domain_rdap(domain: str, timeout: float = 6.0) -> dict[str, Any]:
    """Query RDAP (rdap.org) for domain registration expiry and registrar."""
    dom = str(domain or "").strip().lower().rstrip(".")
    if not DOMAIN_RE.match(dom):
        return {"ok": False, "target": dom, "error": "Invalid domain name"}

    url = f"https://rdap.org/domain/{dom}"
    req = urllib.request.Request(url, headers={"Accept": "application/rdap+json, application/json", "User-Agent": "LanMap/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as err:
        return {"ok": False, "target": dom, "error": f"RDAP HTTP {err.code}"}
    except Exception as exc:
        return {"ok": False, "target": dom, "error": str(exc)}

    expiry_iso = ""
    created_iso = ""
    for ev in (data.get("events") or []):
        if not isinstance(ev, dict):
            continue
        act = str(ev.get("eventAction") or "").lower()
        dt_str = str(ev.get("eventDate") or "")
        if act == "expiration" and not expiry_iso:
            expiry_iso = dt_str
        elif act == "registration" and not created_iso:
            created_iso = dt_str

    registrar = ""
    for ent in (data.get("entities") or []):
        if not isinstance(ent, dict):
            continue
        roles = [str(r).lower() for r in (ent.get("roles") or [])]
        if "registrar" in roles:
            vcard = ent.get("vcardArray")
            if isinstance(vcard, list) and len(vcard) >= 2 and isinstance(vcard[1], list):
                for item in vcard[1]:
                    if isinstance(item, list) and len(item) >= 4 and item[0] == "fn":
                        registrar = str(item[3] or "").strip()
                        break
            if not registrar:
                registrar = str(ent.get("handle") or "").strip()
            break

    days_left = None
    exp_dt = _parse_iso_dt(expiry_iso)
    if exp_dt is not None:
        now = datetime.datetime.now(datetime.timezone.utc)
        days_left = int((exp_dt - now).total_seconds() // 86400)

    return {
        "ok": True,
        "type": "domain",
        "target": dom,
        "registrar": registrar,
        "expiresAt": expiry_iso,
        "createdAt": created_iso,
        "daysLeft": days_left,
        "checkedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def check_ssl_cert(host: str, port: int = 443, timeout: float = 4.0) -> dict[str, Any]:
    """Connect over TLS and inspect certificate subject, issuer, SANs, and days remaining."""
    h = str(host or "").strip()
    if not h or any(c.isspace() for c in h):
        return {"ok": False, "target": h, "error": "Invalid hostname"}
    p = max(1, min(65535, int(port or 443)))

    cert: dict[str, Any] | None = None
    verified = True
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((h, p), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=h) as ssock:
                cert = ssock.getpeercert()
    except ssl.SSLError:
        verified = False
        try:
            ctx2 = ssl._create_unverified_context()
            with socket.create_connection((h, p), timeout=timeout) as sock:
                with ctx2.wrap_socket(sock, server_hostname=h) as ssock:
                    der = ssock.getpeercert(binary_form=True)
                    cert = {}
                    if der and hasattr(ssl, "_ssl") and hasattr(ssl._ssl, "_test_decode_cert"):
                        import tempfile, os
                        pem = ssl.DER_cert_to_PEM_cert(der)
                        with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as tf:
                            tf.write(pem)
                            tpath = tf.name
                        try:
                            cert = ssl._ssl._test_decode_cert(tpath) or {}
                        finally:
                            try:
                                os.unlink(tpath)
                            except OSError:
                                pass
        except Exception as exc:
            return {"ok": False, "type": "ssl", "target": h, "port": p, "error": str(exc)}
    except Exception as exc:
        return {"ok": False, "type": "ssl", "target": h, "port": p, "error": str(exc)}

    def _flatten_dn(dn_tuple: Any) -> str:
        parts = []
        for rdn in (dn_tuple or ()):
            for k, v in rdn:
                if k in ("commonName", "organizationName"):
                    parts.append(f"{v}")
        return " / ".join(parts)

    not_after = str((cert or {}).get("notAfter") or "")
    days_left = None
    expires_iso = ""
    if not_after:
        try:
            ts = ssl.cert_time_to_seconds(not_after)
            exp_dt = datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc)
            expires_iso = exp_dt.isoformat(timespec="seconds")
            days_left = int((exp_dt - datetime.datetime.now(datetime.timezone.utc)).total_seconds() // 86400)
        except Exception:
            pass

    sans = [str(v) for t, v in ((cert or {}).get("subjectAltName") or ()) if t == "DNS"][:6]
    return {
        "ok": True,
        "type": "ssl",
        "target": h,
        "port": p,
        "verified": verified,
        "subject": _flatten_dn((cert or {}).get("subject")),
        "issuer": _flatten_dn((cert or {}).get("issuer")),
        "expiresAt": expires_iso,
        "daysLeft": days_left,
        "sans": sans,
        "checkedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def check_tracked_items(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Check all tracked domains & SSL certificates and return updated list + expiring alerts."""
    results: list[dict[str, Any]] = []
    expiring: list[dict[str, Any]] = []
    for raw in (items or []):
        if not isinstance(raw, dict):
            continue
        kind = str(raw.get("type") or "domain").strip().lower()
        target = str(raw.get("target") or "").strip()
        if not target:
            continue
        port = int(raw.get("port") or 443)
        warn_days = max(1, min(180, int(raw.get("warnDays") or (30 if kind == "domain" else 14))))
        res = check_ssl_cert(target, port=port) if kind == "ssl" else check_domain_rdap(target)
        merged = dict(raw)
        merged.update(res)
        merged["warnDays"] = warn_days
        results.append(merged)
        dl = merged.get("daysLeft")
        if isinstance(dl, int) and dl <= warn_days:
            expiring.append(merged)
    return {"ok": True, "items": results, "expiring": expiring}


def merge_results(current: list[dict[str, Any]], checked: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The list as it is now with the results of a check that ran meanwhile; entries added, changed or removed since stay so."""
    key = lambda x: (str(x.get("type") or "domain").strip().lower(), str(x.get("target") or "").strip(), str(x.get("port") or 443))
    results = {key(x): x for x in checked}
    return [{**results.get(key(x), {}), **{k: x[k] for k in ("type", "target", "port", "warnDays") if k in x}} if key(x) in results else x
            for x in current if isinstance(x, dict)]


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
# Sign-in and the admin check of the POST routes run in serve_map before the router.

def _tracked(settings: dict[str, Any]) -> list[dict[str, Any]]:
    items = settings.get("trackedDomainsCerts")
    return items if isinstance(items, list) else []


def _route_list(req: Any) -> None:
    req.send(200, {"ok": True, "items": _tracked(req.settings())})


def _check_and_save(req: Any, new_items: list[dict[str, Any]] | None) -> None:
    """Checks the given list, or the saved one, saves the results and sends the expiry alerts."""
    try:
        # Outside the settings lock: every check waits for a server on the internet.
        res = check_tracked_items(new_items if new_items is not None else _tracked(req.settings()))

        def _mut(cur: dict[str, Any]) -> None:
            cur["trackedDomainsCerts"] = res["items"] if new_items is not None else merge_results(_tracked(cur), res["items"])

        req.update_settings(_mut)
        now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        for exp in res.get("expiring") or []:
            req.service("alerts").notify("tls_expiring", exp.get("target", ""), exp.get("target", ""),
                                         f"{str(exp.get('type', '')).upper()} {exp.get('target')} expires in {exp.get('daysLeft')}d", now_iso)
        req.send(200, res)
    except Exception as exc:
        req.send(500, {"ok": False, "error": str(exc)})


def _route_save(req: Any) -> None:
    items = req.body(allow_empty=True).get("items")
    _check_and_save(req, items if isinstance(items, list) else None)


def _route_check(req: Any) -> None:
    _check_and_save(req, None)


ROUTES = [
    ("GET", "/api/domains-certs", _route_list, None),
    ("POST", "/api/domains-certs", _route_save, None),
    ("POST", "/api/domains-certs/check", _route_check, None),
]
