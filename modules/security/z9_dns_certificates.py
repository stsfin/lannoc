"""Let's Encrypt certificates over DNS-01 with the program `lego` (4 or 5) and the credentials of the DNS providers in
z9_dns_control.py: the saved entries, issuing and renewing, and the renewal in the background. No port 80 needed."""
from __future__ import annotations

import json
import os
import re
import ssl
import subprocess
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from z9_cert_info import decode_certificate
from z9_dns_control import (
    _DOMAIN_RE, _ID_RE, _LOCK, _STEP_UP_KEY, _err, _find_binary, _google_key, _load_state, _now_iso, _record_audit,
    _save_state, _scrub_secrets, _spec, _tsig_algo, AUTO_RENEW_INTERVAL_SEC,
)
from z9_dns_zone_text import _norm_domain

_EMAIL_RE = re.compile(r"^[^@\s-][^@\s]*@[^@\s]+\.[^@\s]+$")
LE_STAGING_URL = "https://acme-staging-v02.api.letsencrypt.org/directory"
# What lego wants beside the credentials. A value in the server's own environment comes first.
_LEGO_DEFAULTS = {"ROUTE53": {"AWS_REGION": "us-east-1"}, "OVH": {"OVH_ENDPOINT": "ovh-eu"}}
# From the JSON of a custom provider lego gets its own variables, but none that change how a program runs.
_LEGO_VAR = re.compile(r"(?!(?:LEGO|EXEC|LD|DYLD|SSL|GO|HTTPS?|ALL|NO)_)[A-Z][A-Z0-9]*_[A-Z0-9_]+")


def _acme_dir(data_dir: Path) -> Path:
    d = Path(data_dir) / "acme"
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_acme_cert(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(body, dict):
        return _err("dnsCtlErrBody", "Invalid request.")
    raw_domains = body.get("domains")
    if isinstance(raw_domains, str):
        raw_domains = [x.strip() for x in re.split(r"[,\s]+", raw_domains) if x.strip()]
    if not isinstance(raw_domains, list) or not raw_domains:
        return _err("dnsCertErrAcmeDomains", "Enter at least one certificate domain.")
    domains: list[str] = []
    for d in raw_domains:
        dl = _norm_domain(d)
        if not dl or not _DOMAIN_RE.match(dl):
            return _err("dnsCtlErrDomain", "Invalid domain '{domain}'.", domain=dl)
        if dl not in domains:
            domains.append(dl)
    email = str(body.get("email") or "").strip()
    if not email or not _EMAIL_RE.match(email):
        return _err("dnsCertErrAcmeEmail", "Enter a valid contact email for Let's Encrypt.")
    pid = str(body.get("provider_id") or "").strip().lower()
    try:
        renew_days = max(5, min(60, int(body.get("renew_before_days") or 30)))
    except (TypeError, ValueError):
        renew_days = 30

    with _LOCK:
        st = _load_state(data_dir)
        if pid not in st["providers"]:
            return _err("dnsCtlErrProvNotFound", "DNS provider '{id}' not found.", id=pid)
        # lego keeps one certificate for each first name, so saving the same one again is an edit of it.
        same = next((k for k, v in st["acme_certs"].items() if (v.get("domains") or [""])[0] == domains[0]), "")
        cid = str(body.get("id") or "").strip().lower() or same or ("acme_" + uuid.uuid4().hex[:10])
        if not _ID_RE.match(cid):
            return _err("dnsCertErrNotFound", "Certificate '{id}' not found.", id=cid)
        existing = st["acme_certs"].get(cid) if isinstance(st["acme_certs"].get(cid), dict) else {}
        tos_at = str(existing.get("tos_accepted_at") or "")
        if body.get("accept_tos") is True:
            tos_at = tos_at or _now_iso()
        if not tos_at:
            return _err("dnsCertErrAcmeTos", "Accept the Let's Encrypt Subscriber Agreement to save this certificate.")
        st["acme_certs"][cid] = {
            "id": cid,
            "domains": domains,
            "email": email,
            "provider_id": pid,
            "staging": bool(body.get("staging", False)),
            "auto_renew": bool(body.get("auto_renew", True)),
            "renew_before_days": renew_days,
            "tos_accepted_at": tos_at,
            "last_status": str(existing.get("last_status") or "pending")
            if (existing.get("domains"), existing.get("staging")) == (domains, bool(body.get("staging", False))) else "pending",
            "last_renewed_at": str(existing.get("last_renewed_at") or ""),
            "last_error": str(existing.get("last_error") or ""),
            "updated_at": _now_iso(),
        }
        _save_state(data_dir, st)
        return {"ok": True, "cert": st["acme_certs"][cid]}


def delete_acme_cert(data_dir: Path, cert_id: str) -> dict[str, Any]:
    cid = str(cert_id or "").strip().lower()
    with _LOCK:
        st = _load_state(data_dir)
        if cid not in st["acme_certs"]:
            return _err("dnsCertErrNotFound", "Certificate '{id}' not found.", id=cid)
        del st["acme_certs"][cid]
        _save_state(data_dir, st)
        return {"ok": True, "deleted": cid}


def _build_lego_env(prov: dict[str, Any]) -> tuple[str, dict[str, str]]:
    ptype = str(prov.get("type") or "CUSTOM")
    spec = _spec(ptype)
    lego_code = str(prov.get("lego_code") or spec.get("lego_code") or "").strip().lower()
    creds = prov.get("creds") if isinstance(prov.get("creds"), dict) else {}
    env: dict[str, str] = {}
    for f in spec["fields"]:
        env_key = str(f.get("lego_env") or "").strip()
        if env_key and str(creds.get(f["key"]) or "").strip():
            env[env_key] = str(creds[f["key"]])
    if ptype == "GCLOUD":
        pem, info = _google_key(str(creds.get("private_key") or ""))
        env["GCE_SERVICE_ACCOUNT"] = json.dumps({"type": "service_account", "project_id": creds.get("project_id"), "client_email": creds.get("client_email"),
                                                 "token_uri": "https://oauth2.googleapis.com/token", **info, "private_key": pem})
    elif ptype == "BIND" and env.get("RFC2136_TSIG_KEY"):
        env["RFC2136_TSIG_ALGORITHM"] = _tsig_algo(creds) + "."
    elif ptype == "CUSTOM":
        try:
            own = json.loads(str(creds.get("creds_json") or "{}"))
        except ValueError:
            own = {}
        env.update({k: v for k, v in (own.items() if isinstance(own, dict) else ()) if isinstance(v, str) and _LEGO_VAR.fullmatch(k)})
    env.update({k: v for k, v in _LEGO_DEFAULTS.get(ptype, {}).items() if k not in os.environ})
    return lego_code, env


def _issued(data_dir: Path, domains: list[str]) -> dict[str, Any] | None:
    """The certificate that lego saved for the first of these names: its names, dates and whether it is one of the test CA.
    None when there is none, {} when it cannot be read."""
    p = Path(data_dir) / "acme" / "certificates" / f"{domains[0].replace('*', '_')}.crt"
    try:
        pem = p.read_text(encoding="ascii")
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {}
    m = re.search(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", pem, re.S)
    try:
        cert = decode_certificate(ssl.PEM_cert_to_DER_cert(m[0])) if m else {}
        return {"domains": sorted(v.lower() for k, v in cert.get("subjectAltName") or () if k == "DNS"),
                "from": ssl.cert_time_to_seconds(cert["notBefore"]), "to": ssl.cert_time_to_seconds(cert["notAfter"]),
                "staging": "(STAGING)" in str(cert.get("issuer"))}
    except (KeyError, ValueError):
        return {}


def _is_for(have: dict[str, Any], cert: dict[str, Any]) -> bool:
    """Whether the saved certificate is the one that this entry asks for."""
    return not have or (have["domains"], have["staging"]) == (sorted(cert["domains"]), bool(cert.get("staging")))


def _new_lego(exe: str) -> bool:
    """Whether this is lego 5 or later: the options come after "run" there, and "renew" is gone."""
    if not exe:
        return True
    try:
        proc = subprocess.run([exe, "--help"], capture_output=True, text=True, timeout=10)
        text = (proc.stdout or "") + (proc.stderr or "")
    except Exception:
        return False
    return bool(re.search(r"^\s+migrate\b", text, re.M)) and not re.search(r"^\s+renew\b", text, re.M)


def _lego_args(new: bool, cert: dict[str, Any], lego_code: str, acme_root: Path, renew: bool, other: bool) -> list[str]:
    """What lego is started with. other: a certificate is there, but for other names or from the other CA."""
    common = ["--accept-tos", "--email", cert["email"], "--dns", lego_code, "--path", str(acme_root)]
    if cert.get("staging"):
        common += ["--server", LE_STAGING_URL]
    for d in cert["domains"]:
        common += ["--domains", d]
    days = str(int(cert.get("renew_before_days") or 30))
    # Without --no-random-sleep lego waits up to 8 minutes first when nobody sits at a terminal.
    if new:
        return ["run", *common, "--renew-days", days, "--force-cert-domains", "--no-random-sleep", *(["--renew-force"] if other else [])]
    return [*common, *(["renew", "--days", days, "--no-random-sleep"] if renew else ["run"])]  # there "run" always gets a new one


def _register_with_tls_radar(data_dir: Path, domains: list[str]) -> None:
    """Add issued (non-wildcard) names to the TLS Certificate Expiry Radar so their expiry is watched."""
    try:
        import z9_tls_radar as _tr
        for d in domains:
            if not d.startswith("*."):
                _tr.add_target(data_dir, d, 443, label=d)
    except Exception:
        pass


def _days_note(data_dir: Path, domains: list[str]) -> str:
    have = _issued(data_dir, domains)
    if not have or not have.get("to"):
        return "no issued certificate on disk"
    return f"{int((float(have['to']) - time.time()) // 86400)} day(s) remaining"


def _send_acme_alert(data_dir: Path, notify_fn: Callable[..., Any] | None, cid: str, domains: list[str], error: str | None) -> None:
    """Tells that the automatic renewal failed with this error, or with None that it works again."""
    if not callable(notify_fn):
        return
    names, note = ", ".join(domains), _days_note(data_dir, domains)
    if error is None:
        notify_fn("acme_renew_recovered", f"acme:{cid}", names, f"Certificate renewal succeeded again for {names} ({note}).")
    else:
        notify_fn("acme_renew_failed", f"acme:{cid}", names, f"Certificate renewal failed for {names} ({note}): {error}")


def run_acme_renew(data_dir: Path, cert_id: str, dry_run: bool = False, actor: str = "admin",
                   notify_fn: Callable[..., Any] | None = None) -> dict[str, Any]:
    cid = str(cert_id or "").strip().lower()
    with _LOCK:
        st = _load_state(data_dir)
        cert = st["acme_certs"].get(cid)
        if not isinstance(cert, dict):
            return _err("dnsCertErrNotFound", "Certificate '{id}' not found.", id=cid)
        prov = st["providers"].get(str(cert.get("provider_id") or ""))
        if not isinstance(prov, dict):
            return _err("dnsCertErrProvGone", "The DNS provider for this certificate no longer exists.")

    lego_code, lego_env = _build_lego_env(prov)
    if not lego_code:
        return _err("dnsCertErrNoLegoCode", "DNS provider '{id}' has no lego DNS-01 code set.", id=prov.get("id"))
    if not dry_run and not cert.get("tos_accepted_at"):
        return _err("dnsCertErrAcmeTos", "Accept the Let's Encrypt Subscriber Agreement to save this certificate.")

    acme_root = _acme_dir(data_dir)
    exe = _find_binary("lego", data_dir)
    before = _issued(data_dir, cert["domains"])
    other = before is not None and not _is_for(before, cert)
    action = "renew" if before is not None and not other else "run"
    cmd = ["lego", *_lego_args(_new_lego(exe), cert, lego_code, acme_root, action == "renew", other)]

    if dry_run:
        return {"ok": True, "dry_run": True, "cert_id": cid, "lego_code": lego_code, "env_keys": sorted(lego_env.keys()),
                "command_preview": " ".join(cmd), "staging": bool(cert.get("staging")), "domains": cert["domains"]}

    if not exe:
        return {**_err("dnsCertErrNoLego", "lego is not installed on this server. Install it to issue and renew certificates."),
                "binary_missing": True, "cert_id": cid, "command_preview": " ".join(cmd)}

    try:
        proc = subprocess.run([exe, *cmd[1:]], env={**os.environ, **lego_env}, capture_output=True, text=True, timeout=180)
    except Exception as exc:
        # the text of a timeout is the whole command, with the reason at its end
        err_text = f"no answer after {exc.timeout:.0f} seconds" if isinstance(exc, subprocess.TimeoutExpired) else str(exc)[:200]
        with _LOCK:
            st_err = _load_state(data_dir)
            if cid in st_err["acme_certs"]:
                c_err = st_err["acme_certs"][cid]
                c_err["last_status"] = "failed"
                c_err["last_error"] = err_text
                c_err["last_checked_at"] = _now_iso()
                _save_state(data_dir, st_err)
        _record_audit(data_dir, actor, f"acme_dns01_{action}", ", ".join(cert["domains"]), False, {"cert_id": cid, "error": err_text})
        return {**_err("dnsCtlErrToolFailed", "{tool} failed (exit {code}): {detail}", tool="lego", code="-", detail=err_text), "cert_id": cid}

    output = _scrub_secrets(((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")).strip(), st)
    ok = proc.returncode == 0
    was_told = False
    with _LOCK:
        st2 = _load_state(data_dir)
        if cid in st2["acme_certs"]:
            c2 = st2["acme_certs"][cid]
            was_told = ok and bool(c2.pop("alert_failed_active", False))
            c2["last_status"] = "issued" if ok else "failed"
            c2["last_error"] = "" if ok else output[:400]
            c2["last_checked_at"] = _now_iso()
            after = _issued(data_dir, cert["domains"])
            if ok and (not after or after != before):  # lego is content too when it is not time yet
                c2["last_renewed_at"] = _now_iso()
        st2["run_history"].append({"ts": _now_iso(), "kind": f"acme_{action}", "domain": ", ".join(cert["domains"]), "actor": actor,
                                   "ok": ok, "exit_code": proc.returncode, "summary": output[:600]})
        _save_state(data_dir, st2)
    if was_told:
        _send_acme_alert(data_dir, notify_fn, cid, cert["domains"], None)
    if ok:
        _register_with_tls_radar(data_dir, cert["domains"])
    _record_audit(data_dir, actor, f"acme_dns01_{action}", ", ".join(cert["domains"]), ok, {"cert_id": cid, "exit_code": proc.returncode})
    res: dict[str, Any] = {"ok": ok, "cert_id": cid, "exit_code": proc.returncode, "output": output[:8000]}
    if not ok:
        res.update({k: v for k, v in _err("dnsCtlErrToolFailed", "{tool} failed (exit {code}): {detail}", tool="lego",
                                          code=proc.returncode, detail=output[-300:]).items() if k != "ok"})
    return res


def list_due_acme_renewals(data_dir: Path) -> list[str]:
    """IDs of auto-renew certificates that were issued here and expire within their renew window.

    A certificate that was never issued, or is now asked for with other names or from the other CA, is left for the
    admin's "Issue / Renew Now"."""
    with _LOCK:
        certs = dict(_load_state(data_dir)["acme_certs"])
    due: list[str] = []
    now = time.time()
    for cid, cert in certs.items():
        if not cert.get("auto_renew") or not cert.get("tos_accepted_at") or not cert.get("last_renewed_at"):
            continue
        have = _issued(data_dir, cert["domains"])
        if have and not _is_for(have, cert):
            continue
        try:  # without the file: the certificates of Let's Encrypt last 90 days
            start = have["from"] if have else datetime.fromisoformat(str(cert["last_renewed_at"]).replace("Z", "+00:00")).timestamp()
        except ValueError:
            continue
        end = have["to"] if have else start + 90 * 86400
        # Never more than two thirds of the lifetime: a shorter certificate would be renewed at every check.
        if end - now <= min(float(cert.get("renew_before_days") or 30) * 86400, (end - start) * 2 / 3):
            due.append(cid)
    return due


def run_due_renewals(data_dir: Path, notify_fn: Callable[..., Any] | None = None) -> list[dict[str, Any]]:
    """Renew every certificate that is due, and send an alert for each that fails. Returns one result per certificate tried."""
    results = []
    for cid in list_due_acme_renewals(data_dir):
        res = run_acme_renew(data_dir, cid, dry_run=False, actor="auto-renew", notify_fn=notify_fn)
        results.append(res)
        if res.get("ok"):
            continue
        with _LOCK:
            st = _load_state(data_dir)
            cert = st["acme_certs"].get(cid)
            if not isinstance(cert, dict):
                continue  # deleted meanwhile
            cert["alert_failed_active"] = True
            _save_state(data_dir, st)
        _send_acme_alert(data_dir, notify_fn, cid, cert["domains"], str(res.get("error") or ""))
    return results


def start_auto_renew_loop(data_dir: Path, stop_event: threading.Event, enabled: Callable[[], bool],
                          log: Callable[[str], None] | None = None, interval: float = AUTO_RENEW_INTERVAL_SEC,
                          first_delay: float = 300.0, notify_fn: Callable[..., Any] | None = None) -> threading.Thread:
    """Background thread: every `interval` seconds, renew due certificates while `enabled()` says so."""
    def _loop() -> None:
        wait = first_delay
        while not stop_event.wait(wait):
            wait = interval
            try:
                if not enabled():
                    continue
                for res in run_due_renewals(data_dir, notify_fn=notify_fn):
                    if log:
                        log(f"ACME auto-renew {res.get('cert_id')}: {'ok' if res.get('ok') else res.get('error')}")
            except Exception as exc:
                if log:
                    log(f"ACME auto-renew error: {exc}")

    th = threading.Thread(target=_loop, daemon=True, name="acme-auto-renew")
    th.start()
    return th


def route_acme_save(req: Any) -> None:
    body = req.body()
    res = save_acme_cert(req.data_dir, body)
    if res.get("ok"):
        cert = res.get("cert") if isinstance(res.get("cert"), dict) else {}
        doms = ", ".join(cert.get("domains") or []) or str(cert.get("id") or "")
        _record_audit(
            req.data_dir,
            req.actor(),
            "acme_cert_save",
            doms,
            True,
            {"cert_id": str(cert.get("id") or ""), "provider_id": str(cert.get("provider_id") or ""), "auto_renew": bool(cert.get("auto_renew", True))},
        )
    req.send_result(res)


def route_acme_delete(req: Any) -> None:
    body = req.body()
    cid = str(body.get("id") or body.get("cert_id") or "")
    res = delete_acme_cert(req.data_dir, cid)
    if res.get("ok"):
        _record_audit(req.data_dir, req.actor(), "acme_cert_delete", cid, True, {"cert_id": cid})
    req.send_result(res)


def route_acme_renew(req: Any) -> None:
    body = req.body()
    dry_run = bool(body.get("dry_run", False))
    stp = None
    if not dry_run:
        ok, stp = req.require_step_up(body, "Fresh Step-Up verification is required to issue or renew live ACME certificates.",
                                      _STEP_UP_KEY)
        if not ok:
            return
    req.send_result(run_acme_renew(req.data_dir, str(body.get("id") or body.get("cert_id") or ""),
                                   dry_run=dry_run, actor=req.actor(stp), notify_fn=req.alert_callback()))


ROUTES = [
    ("POST", "/api/v87/dns/acme/save", route_acme_save, "dns_zones"),
    ("POST", "/api/v87/dns/acme/delete", route_acme_delete, "dns_zones"),
    ("POST", "/api/v87/dns/acme/renew", route_acme_renew, "dns_zones"),
]
