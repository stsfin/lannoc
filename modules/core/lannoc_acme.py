"""The Let's Encrypt client (ACME v2, RFC 8555): asks for a certificate and answers the check over HTTP, on port 80 when that is free."""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from lannoc_common import keep_damaged
from lannoc_p256_certs import b64u, build_p256_csr_der, generate_p256_key, load_p256_private_key_from_pem, p256_jwk, p256_jwk_thumbprint, p256_private_key_to_pem, p256_sign_rs


ACME_PROD_DIRECTORY = "https://acme-v02.api.letsencrypt.org/directory"
ACME_STAGING_DIRECTORY = "https://acme-staging-v02.api.letsencrypt.org/directory"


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


class OwnPortHTTPServer(ThreadingHTTPServer):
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
            srv = OwnPortHTTPServer((self.bind_host, self.port), _H)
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
        pem = p256_private_key_to_pem(d, x, y)
        tmp = self.account_key_path.with_suffix(self.account_key_path.suffix + ".tmp")
        tmp.unlink(missing_ok=True)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(pem)
        tmp.replace(self.account_key_path)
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

            prot_b64 = b64u(json.dumps(protected, separators=(",", ":")).encode("utf-8"))
            if payload is None:
                pay_b64 = ""
            else:
                pay_b64 = b64u(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
            signing_input = f"{prot_b64}.{pay_b64}".encode("ascii")
            r, s = p256_sign_rs(self._acct_d, signing_input)
            sig_b64 = b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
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
        st, _, fb = self._jws_post(order["finalize"], {"csr": b64u(csr_der)})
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
