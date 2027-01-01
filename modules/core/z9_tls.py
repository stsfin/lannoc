"""HTTPS of the server (/api/tls/*): its certificate, made here, imported or from Let's Encrypt, with the listener and the renewal."""
from __future__ import annotations

import base64
import datetime
import hashlib
import ipaddress
import os
import re
import socket
import ssl
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Callable

from z9_acme import ACME_PROD_DIRECTORY, ACME_STAGING_DIRECTORY, AcmeChallengeStore, AcmeError, AcmeV2Client, sanitize_domain_list
from z9_common import KeyedError, read_json, write_json
from z9_http_server import OwnPortHTTPServer, listen_url
from z9_p256_certs import generate_p256_key, generate_self_signed_p256_cert, load_p256_private_key_from_pem, p256_private_key_to_pem, p256_spki_sha256_b64, pem_decode_first


RENEW_THRESHOLD_DAYS = 30
DEFAULT_HTTPS_PORT = 8443

_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))+$"
)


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
        raise KeyedError("httpsName", f"{name[:80]} is not a valid host name or address.", {"name": name[:80]})
    return name


def _bad_port(http_port: int) -> KeyedError:
    return KeyedError("httpsPort", f"The HTTPS port must be from 1 to 65535 and not {http_port}, which HTTP uses.", {"n": http_port})


def _needs_public_name() -> KeyedError:
    return KeyedError("httpsChkDomain", "Let's Encrypt needs a public name such as noc.example.com. An IP address and names that end in "
                      ".local or .lan do not work.")


def validate_cert_and_key_pem(
    cert_pem: str,
    key_pem: str,
    chain_pem: str = "",
    passphrase: str = "",
) -> str:
    """The certificate with its chain, once Python's ssl has loaded it with its key. A KeyedError says why it can't."""
    cert_s = (cert_pem or "").strip()
    key_s = (key_pem or "").strip()
    chain_s = (chain_pem or "").strip()

    if "-----BEGIN CERTIFICATE-----" not in cert_s:
        raise KeyedError("tlsNoCert", "This is no PEM certificate: the line BEGIN CERTIFICATE is missing.")
    if "PRIVATE KEY-----" not in key_s:
        raise KeyedError("tlsNoKey", "This is no PEM private key: the line BEGIN PRIVATE KEY is missing.")

    fullchain = cert_s + "\n"
    if chain_s:
        if "-----BEGIN CERTIFICATE-----" not in chain_s:
            raise KeyedError("tlsNoChain", "The CA chain is no PEM certificate: the line BEGIN CERTIFICATE is missing.")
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
        return fullchain
    except (OSError, ValueError) as exc:  # ssl.SSLError is an OSError
        raise KeyedError("tlsPairBad", f"The certificate, its key and the passphrase do not work together: {exc}", {"detail": str(exc)}) from exc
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
        der = pem_decode_first(pem_text)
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
            add("dns", "ok", "httpsChkDnsOk", f"{dom} points to {shown}. Check that this is your public address.", name=dom, ips=shown)
        else:
            add("dns", "bad", "httpsChkDnsBad", f"{dom} was not found in DNS.", name=dom)
    else:
        why = _needs_public_name()
        add("domain", "bad", why.key, str(why))
    try:  # the port only has to reach Z9: the router may also forward 80 to Z9's own HTTP port
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if os.name != "nt":  # on Windows this option would let two programs share the port
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", 80))
        add("port80", "ok", "httpsChk80Free", "Port 80 is free: Z9 opens it for the check. Your router must forward port 80 to this server.")
    except OSError:
        add("port80", "warn", "httpsChk80Busy", f"Z9 cannot open port 80 here. Forward port 80 of the router to port {http_port} of this server.", n=http_port)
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
        self._https_server: OwnPortHTTPServer | None = None
        self._https_thread: threading.Thread | None = None
        self._running_port: int | None = None
        self._last_error: str = ""
        self._stop_event = threading.Event()
        self._renew_thread: threading.Thread | None = None
        self._acme_lock = threading.Lock()
        self._redirect_cache: tuple[bool, str] | None = None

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
        self._redirect_cache = (bool(merged.get("redirect_http")), str(merged.get("domain") or "").strip())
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
            if self._redirect_cache is None:
                cfg = self.load_config()
                self._redirect_cache = (bool(cfg.get("redirect_http")), str(cfg.get("domain") or "").strip())
            redir, dom = self._redirect_cache
            if not redir:
                return False, "", 0
            return True, dom, int(self._running_port)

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

    def listen_on(self, host: str) -> None:
        """Answers the network, or only this computer: the switch of the Microsoft Store app, see z9_store_app.py."""
        with self._lock:
            if host == self.bind_host:
                return
            self.bind_host, before = host, self._https_server
            self.reload_https()
        if before is not None:
            before.drop_visitors()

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

                class _TlsThreadingHTTPServer(OwnPortHTTPServer):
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
                self.log(f"Z9 Control Center HTTPS server listening on {listen_url('https', self.bind_host, port)}")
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
        try:
            fullchain = validate_cert_and_key_pem(cert_pem, key_pem, chain_pem, passphrase)
        except KeyedError as exc:
            return exc.refusal()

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
        enable_https: bool = True,
    ) -> dict[str, Any]:
        if not self._acme_lock.acquire(blocking=False):
            return {"ok": False, "error": "A Let's Encrypt certificate request is already running.", "error_key": "tlsErrAcmeBusy"}
        try:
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
                valid_fullchain = validate_cert_and_key_pem(fullchain_pem, key_pem)

                with self._lock:
                    self._install(valid_fullchain, key_pem)
                    cfg = {**self.load_config(), **asked}  # only now: a failed try must not send browsers to a name without a certificate
                    cfg["mode"] = "letsencrypt"
                    if enable_https:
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
        finally:
            self._acme_lock.release()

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
                        if not info.get("present") or info.get("error") or not isinstance(rem, int) or rem < RENEW_THRESHOLD_DAYS:
                            res = self.create_self_signed(cfg.get("selfsigned_names") or [], enable_https=bool(cfg.get("https_enabled")))
                            self.log("Renewed the self-signed certificate. Its key stays, so agents stay connected." if res["ok"] else f"Self-signed certificate not renewed: {res['error']}")
                    if cfg.get("mode") == "letsencrypt" and cfg.get("auto_renew") and cfg.get("domain"):
                        info = inspect_cert_file(self.cert_path, source="letsencrypt")
                        rem = info.get("days_remaining")
                        if not info.get("present") or info.get("error") or not isinstance(rem, int) or rem < RENEW_THRESHOLD_DAYS:
                            self.log(f"Auto-renewing Let's Encrypt certificate for {cfg.get('domain')} ({rem}d left)...")
                            self.issue_letsencrypt(enable_https=bool(cfg.get("https_enabled")))
                except Exception as exc:
                    self.log(f"Auto-renewal check error: {exc}")
                if self._stop_event.wait(12 * 3600.0):
                    break

        self._renew_thread = threading.Thread(target=_loop, daemon=True)
        self._renew_thread.start()

    def shutdown(self) -> None:
        self._stop_event.set()
        self.stop_https()


def _mgr(req: Any) -> "TlsServerManager":
    return req.service("tls_manager")


def _route_status(req: Any) -> None:
    tm = _mgr(req)
    st = tm.get_status()
    if not req.is_admin() and isinstance(st.get("config"), dict):
        st = {**st, "config": {**st["config"], "acme_email": ""}}
    req.send(200, {"ok": True, **st, "pins": tm.pin_info()})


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
