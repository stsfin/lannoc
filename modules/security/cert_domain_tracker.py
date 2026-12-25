"""Zero-dependency Domain (RDAP) & SSL/TLS Certificate Renewal Tracker."""

from __future__ import annotations

import datetime
import json
import re
import socket
import ssl
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from lannoc_cert_info import decode_certificate, expiry_text
from lannoc_client_sync import problem
from lannoc_common import KeyedError, to_float
from lannoc_external_lookups import lookup_allowed
from lannoc_router import error_answer


_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
DOMAIN_RE = re.compile(rf"(?:{_LABEL}\.)+(?:[a-z]{{2,24}}|xn--[a-z0-9-]{{2,59}})")
HOST_RE = re.compile(rf"(?:{_LABEL}\.)*{_LABEL}")
_MAX_ITEMS = 200
# What the registries that have no RDAP call it in their whois answer.
_WHOIS_EXPIRY = re.compile(r"^\s*(?:registry expiry date|registrar registration expiration date|expir[a-z]*(?:[ -]?(?:date|on|time))?|paid-till|renewal date|valid until)[ .]*:\s*(.+?)\s*$",
                           re.IGNORECASE | re.MULTILINE)


def _parse_iso_dt(raw: str) -> datetime.datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = None
    try:
        dt = datetime.datetime.fromisoformat(s)
    except ValueError:
        for shape in ("%Y-%m-%d", "%Y.%m.%d", "%Y/%m/%d", "%d.%m.%Y", "%d-%b-%Y", "%Y%m%d"):
            try:
                dt = datetime.datetime.strptime(re.split(r"[\sT]", s)[0], shape)
                break
            except ValueError:
                continue
    return dt.replace(tzinfo=datetime.timezone.utc) if dt is not None and dt.tzinfo is None else dt


def _days_left(expires: datetime.datetime | None) -> int | None:
    return None if expires is None else int((expires - datetime.datetime.now(datetime.timezone.utc)).total_seconds() // 86400)


def _now() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _ascii_name(name: Any) -> str:
    """A name with letters such as \u00e4 in the form that the internet uses for it."""
    s = str(name or "").strip().lower().rstrip(".")
    try:
        return s if s.isascii() else s.encode("idna").decode("ascii")
    except UnicodeError:
        return s


def _silent(who: str, exc: Exception) -> KeyedError:
    return KeyedError("v60WrFailed", f"{who} did not answer: {exc}", {"vendor": who, "detail": str(exc)})


def _whois(server: str, question: str, timeout: float) -> str:
    with socket.create_connection((server, 43), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(question.encode("ascii") + b"\r\n")
        buf = b""
        while len(buf) < 65536 and (chunk := sock.recv(4096)):
            buf += chunk
    return buf.decode("utf-8", errors="replace")


def _whois_expiry(dom: str, timeout: float) -> str:
    """When a domain expires, from the whois server of its registry: for endings such as .se that have no RDAP."""
    tld = dom.rpartition(".")[2]
    try:
        m = re.search(r"^whois:\s*(\S+)", _whois("whois.iana.org", tld, timeout), re.IGNORECASE | re.MULTILINE)
        server = m.group(1).lower() if m else ""
        said = _whois(server, dom, timeout) if DOMAIN_RE.fullmatch(server) else ""
    except OSError as exc:
        raise _silent("whois", exc) from exc
    for raw in _WHOIS_EXPIRY.findall(said):
        if when := _parse_iso_dt(raw):
            return when.isoformat(timespec="seconds")
    raise KeyedError("domErrNoDate", f"The registry of .{tld} does not tell when {dom} expires. Check that the name is right.", {"tld": tld, "domain": dom})


def check_domain_rdap(domain: str, timeout: float = 6.0, settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Query RDAP (rdap.org) for domain registration expiry and registrar."""
    if not lookup_allowed(settings, "rdap"):
        raise KeyedError("extLkDisabled", "This outside lookup is turned off in Settings → Security → Outside Lookups.")
    dom = _ascii_name(domain)
    if not DOMAIN_RE.fullmatch(dom):
        raise KeyedError("domErrName", f"{dom} is not a domain name such as example.com.", {"name": dom})

    url = f"https://rdap.org/domain/{dom}"
    req = urllib.request.Request(url, headers={"Accept": "application/rdap+json, application/json", "User-Agent": "Z9-Control-Center"})
    data: Any = {}
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as err:
        if err.code != 404:  # 404: this ending has no RDAP, or the domain does not exist
            raise _silent("RDAP", err) from err
    except (OSError, ValueError) as exc:
        raise _silent("RDAP", exc) from exc
    data = data if isinstance(data, dict) else {}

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

    if _parse_iso_dt(expiry_iso) is None:
        expiry_iso = _whois_expiry(dom, timeout)

    return {
        "ok": True,
        "type": "domain",
        "target": dom,
        "registrar": registrar,
        "expiresAt": expiry_iso,
        "createdAt": created_iso,
        "daysLeft": _days_left(_parse_iso_dt(expiry_iso)),
        "checkedAt": _now(),
    }


def check_ssl_cert(host: str, port: int = 443, timeout: float = 4.0) -> dict[str, Any]:
    """Connect over TLS and inspect certificate subject, issuer, SANs, and days remaining."""
    h = _ascii_name(host)
    if not (HOST_RE.fullmatch(h) or ":" in h and re.fullmatch(r"[0-9a-f:.]+", h)):
        raise KeyedError("domErrName", f"{h} is not a host name or an IP address.", {"name": h})
    p = max(1, min(65535, int(port or 443)))

    cert: dict[str, Any] | None = None
    why = ""
    try:
        try:
            with socket.create_connection((h, p), timeout=timeout) as sock:
                with ssl.create_default_context().wrap_socket(sock, server_hostname=h) as ssock:
                    cert = ssock.getpeercert()
        except ssl.SSLError as exc:
            why = str(getattr(exc, "verify_message", "") or exc)
            with socket.create_connection((h, p), timeout=timeout) as sock:
                with ssl._create_unverified_context().wrap_socket(sock, server_hostname=h) as ssock:
                    cert = decode_certificate(ssock.getpeercert(binary_form=True))
    except (OSError, ValueError) as exc:
        raise _silent(f"{h}:{p}", exc) from exc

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
            days_left = _days_left(exp_dt)
        except Exception:
            pass

    sans = [str(v) for t, v in ((cert or {}).get("subjectAltName") or ()) if t == "DNS"][:6]
    return {
        "ok": True,
        "type": "ssl",
        "target": h,
        "port": p,
        "verified": not why,
        "verifyError": why,
        "subject": _flatten_dn((cert or {}).get("subject")),
        "issuer": _flatten_dn((cert or {}).get("issuer")),
        "expiresAt": expires_iso,
        "daysLeft": days_left,
        "sans": sans,
        "checkedAt": _now(),
    }


def tidy_item(raw: dict[str, Any]) -> dict[str, Any] | None:
    """An entry as the list keeps it: type, target, port, warnDays. The target may come as an address copied from the browser."""
    kind = "ssl" if str(raw.get("type") or "").strip().lower() == "ssl" else "domain"
    target = re.sub(r"^[a-z][a-z0-9+.-]*://", "", str(raw.get("target") or "").strip(), flags=re.IGNORECASE)
    target = re.split(r"[/?#]", target)[0].rpartition("@")[2]
    port = raw.get("port")
    if m := re.fullmatch(r"\[([0-9a-fA-F:.]+)\](?::(\d+))?|([^:]+):(\d+)", target):
        target, port = m.group(1) or m.group(3), m.group(2) or m.group(4) or port
    if not target:
        return None
    out: dict[str, Any] = {"type": kind, "target": target[:253].lower()}
    if kind == "ssl":
        out["port"] = max(1, min(65535, int(to_float(port) or 443)))
    out["warnDays"] = max(1, min(180, int(to_float(raw.get("warnDays")) or (30 if kind == "domain" else 14))))
    return out


_FOUND = ("ok", "verified", "verifyError", "subject", "issuer", "registrar", "expiresAt", "createdAt", "daysLeft", "sans", "checkedAt", "error", "error_key", "error_params")


def _check_one(raw: dict[str, Any], settings: dict[str, Any] | None = None) -> dict[str, Any] | None:
    item = tidy_item(raw)
    if item is None:
        return None
    try:
        res = check_ssl_cert(item["target"], port=item["port"]) if item["type"] == "ssl" else check_domain_rdap(item["target"], settings=settings)
        return {**item, "checkedAt": _now(), **{k: v for k, v in res.items() if k in _FOUND}}
    except Exception as exc:
        # The date found earlier still holds; only the days are counted again.
        known = {k: raw[k] for k in _FOUND if k in raw and not k.startswith("error")}
        return {**item, **known, "daysLeft": _days_left(_parse_iso_dt(known.get("expiresAt"))), "ok": False, "checkedAt": _now(), **problem(exc)}


def check_tracked_items(items: list[dict[str, Any]], settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Check all tracked domains & SSL certificates and return updated list + expiring alerts."""
    todo = [x for x in (items or []) if isinstance(x, dict)][:_MAX_ITEMS]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = [r for r in pool.map(lambda x: _check_one(x, settings), todo) if r]
    expiring = [r for r in results if isinstance(r.get("daysLeft"), int) and r["daysLeft"] <= r["warnDays"]]
    return {"ok": True, "items": results, "expiring": expiring}


def _key(item: dict[str, Any]) -> tuple[str, str, int]:
    it = tidy_item(item) or {}
    return it.get("type", ""), it.get("target", ""), it.get("port", 0)


def merge_results(current: list[dict[str, Any]], checked: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The list as it is now with the results of a check that ran meanwhile; entries added, changed or removed since stay so."""
    results = {_key(x): x for x in checked}
    return [{**results[_key(x)], **{k: x[k] for k in ("type", "target", "port", "warnDays") if k in x}} if _key(x) in results else x
            for x in current if isinstance(x, dict)]


def _alert(res: dict[str, Any], notify: Any) -> None:
    for exp in res.get("expiring") or []:
        what = f"TLS certificate of {exp['target']}:{exp['port']}" if exp["type"] == "ssl" else f"Domain {exp['target']}"
        notify("tls_expiring", exp["target"], exp["target"], expiry_text(what, exp["daysLeft"]), _now())


def _failed(x: dict[str, Any]) -> bool:
    """Whether a check went wrong. One that is switched off did not: the date found earlier still counts then."""
    return x.get("ok") is False and x.get("error_key") != "extLkDisabled"


def check_due(settings: dict[str, Any], update_settings: Any, notify: Any) -> int:
    """Checks what was last checked over a day ago, or over an hour ago when that failed; returns how many. The server asks for
    this in the background: without it nothing would notice an expiry until somebody opens the page."""
    now = datetime.datetime.now(datetime.timezone.utc)

    def due(x: dict[str, Any]) -> bool:
        last = _parse_iso_dt(x.get("checkedAt"))
        return last is None or (now - last).total_seconds() >= (3600 if _failed(x) else 86400)

    todo = [x for x in _tracked(settings) if isinstance(x, dict) and tidy_item(x) and due(x)]
    if not todo:
        return 0
    res = check_tracked_items(todo, settings)

    def _mut(cur: dict[str, Any]) -> None:
        cur["trackedDomainsCerts"] = merge_results(_tracked(cur), res["items"])

    update_settings(_mut)
    # An expiry is told once a day, not every hour that a check fails.
    _alert({"expiring": [x for x in res["expiring"] if not _failed(x)]}, notify)
    return len(todo)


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
        res = check_tracked_items(new_items if new_items is not None else _tracked(req.settings()), req.settings())

        def _mut(cur: dict[str, Any]) -> None:
            cur["trackedDomainsCerts"] = res["items"] if new_items is not None else merge_results(_tracked(cur), res["items"])

        req.update_settings(_mut)
        _alert(res, req.service("alerts").notify)
        req.send(200, res)
    except Exception as exc:
        req.send(500, error_answer(exc, "domains-certs"))


def _add(req: Any, raw: dict[str, Any]) -> None:
    item = tidy_item(raw)
    if item is None:
        raise KeyedError("domErrName", "Give a domain name or a host name.", {"name": "-"})
    if not (DOMAIN_RE if item["type"] == "domain" else re.compile(r"[a-z0-9.:-]+")).fullmatch(_ascii_name(item["target"])):
        raise KeyedError("domErrName", f"{item['target']} is not a valid name.", {"name": item["target"]})
    res = check_tracked_items([item], req.settings())

    def _mut(cur: dict[str, Any]) -> list[dict[str, Any]]:
        rest = [x for x in _tracked(cur) if isinstance(x, dict) and _key(x) != _key(item)]
        cur["trackedDomainsCerts"] = [*rest, *res["items"]][-_MAX_ITEMS:]
        return cur["trackedDomainsCerts"]

    items = req.update_settings(_mut)
    _alert(res, req.service("alerts").notify)
    req.send(200, {"ok": True, "items": items, "expiring": res["expiring"]})


def _remove(req: Any, raw: dict[str, Any]) -> None:
    def _mut(cur: dict[str, Any]) -> list[dict[str, Any]]:
        cur["trackedDomainsCerts"] = [x for x in _tracked(cur) if isinstance(x, dict) and _key(x) != _key(raw)]
        return cur["trackedDomainsCerts"]

    req.send(200, {"ok": True, "items": req.update_settings(_mut)})


def _route_save(req: Any) -> None:
    """{"add": entry} or {"remove": entry} change one entry of the list; {"items": [...]} replaces all of it."""
    body = req.body(allow_empty=True)
    if isinstance(body.get("add"), dict):
        _add(req, body["add"])
    elif isinstance(body.get("remove"), dict):
        _remove(req, body["remove"])
    else:
        items = body.get("items")
        _check_and_save(req, items if isinstance(items, list) else None)


def _route_check(req: Any) -> None:
    _check_and_save(req, None)


ROUTES = [
    ("GET", "/api/domains-certs", _route_list, None),
    ("POST", "/api/domains-certs", _route_save, None),
    ("POST", "/api/domains-certs/check", _route_check, None),
]
