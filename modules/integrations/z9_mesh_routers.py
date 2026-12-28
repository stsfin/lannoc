"""TP-Link Deco and Huawei mesh routers (Wi-Fi AX3, Mesh, BE): model, state of the internet line and connected clients.

Both are read as their own web page reads them. The page of a Deco lets in one person at a time, so Z9 signs out again."""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.cookiejar
import json
import re
import secrets
import urllib.parse
import urllib.request
from typing import Any

from z9_common import KeyedError, to_float
from z9_tplink import _aes128_cbc_decrypt, _aes128_cbc_encrypt
from z9_vendor_http import failed, open_device, refused

TIMEOUT = 12.0  # a Deco with many clients takes its time
MAX_CLIENTS = 512
_DECO_BANDS = {"band2_4": "2.4G", "band5": "5G", "band6": "6G"}


def _raise(answer: dict[str, Any]) -> None:
    raise KeyedError(answer["error_key"], answer["error"], answer.get("error_params"))


def _rsa(data: bytes, n_hex: str, e_hex: str) -> str:
    """RSA with PKCS #1 v1.5 padding, as hex: the modulus and exponent come from the router."""
    n = int(n_hex, 16)
    size = (n.bit_length() + 7) // 8
    fill = size - 3 - len(data)
    if fill < 8:
        raise ValueError("The text is too long for the key of the router")
    padding = bytes(secrets.randbelow(255) + 1 for _ in range(fill))
    return format(pow(int.from_bytes(b"\x00\x02" + padding + b"\x00" + data, "big"), int(e_hex, 16), n), "x").zfill(size * 2)


class _Deco:
    def __init__(self, base: str, password: str) -> None:
        self.base, self.password, self.stok = base, password, ""
        self.cookies = (urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),)
        self.key, self.iv = secrets.token_hex(8).encode(), secrets.token_hex(8).encode()

    def _post(self, path: str, body: bytes = b"") -> dict[str, Any]:
        req = urllib.request.Request(f"{self.base}/cgi-bin/luci/;stok={self.stok}/{path}", data=body, method="POST", headers={"Content-Type": "application/json"})
        with open_device(req, TIMEOUT, self.cookies) as r:
            return json.loads(r.read().decode("utf-8", errors="replace"))

    def _secret(self, path: str, payload: dict[str, Any], login: bool = False) -> dict[str, Any]:
        data = base64.b64encode(_aes128_cbc_encrypt(self.key, self.iv, json.dumps(payload).encode())).decode()
        sign = f"h={hashlib.md5(('admin' + self.password).encode()).hexdigest()}&s={self.seq + len(data)}"
        if login:
            sign = f"k={self.key.decode()}&i={self.iv.decode()}&{sign}"
        signed = "".join(_rsa(sign[i:i + 53].encode(), *self.sign_key) for i in range(0, len(sign), 53))
        answer = self._post(path, urllib.parse.urlencode({"sign": signed, "data": data}).encode())
        if answer.get("data"):
            # A device name may hold broken text: that must not lose the whole list.
            answer = json.loads(_aes128_cbc_decrypt(self.key, self.iv, base64.b64decode(answer["data"])).decode("utf-8", errors="replace"))
        return answer

    def sign_in(self) -> None:
        password_key = self._post("login?form=keys&operation=read")["result"]["password"]
        auth = self._post("login?form=auth&operation=read")["result"]
        self.seq, self.sign_key = int(auth["seq"]), auth["key"][:2]
        answer = self._secret("login?form=login", {"params": {"password": _rsa(self.password.encode(), *password_key[:2])}, "operation": "login"}, login=True)
        if answer.get("error_code") != 0:
            _raise(refused())
        self.stok = answer["result"]["stok"]

    def read(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        answer = self._secret(path, {"operation": "read", **({"params": params} if params else {})})
        if answer.get("error_code") != 0:
            raise ValueError(f"The router answered with error {answer.get('error_code')}")
        return answer.get("result") or {}

    def sign_out(self) -> None:
        try:
            self._secret("admin/system?form=logout", {"operation": "logout"})
        except (OSError, ValueError, KeyError):
            pass  # what was read counts; the session ends by itself


def _decoded(name: Any) -> str:
    """A Deco sends the names in Base64."""
    try:
        return base64.b64decode(str(name or ""), validate=True).decode("utf-8")
    except ValueError:
        return str(name or "")


def _mac(value: Any) -> str:
    return str(value or "").strip().upper().replace("-", ":")


def probe_deco(base: str, host: str, password: str) -> dict[str, Any]:
    if not password:
        _raise(refused())
    deco = _Deco(base, password)
    try:
        deco.sign_in()
        try:
            units = [u for u in deco.read("admin/device?form=device_list").get("device_list") or [] if isinstance(u, dict)]
            rows = deco.read("admin/client?form=client_list", {"device_mac": "default"}).get("client_list") or []
        finally:
            deco.sign_out()
        main = next((u for u in units if u.get("role") == "master"), units[0] if units else {})
        inet = main.get("inet_status")
        return {
            "ok": True, "protocol": "deco", "vendor": "TP-Link Deco", "host": host, "modelKey": "tplink_deco", "ports": [], "uptimeSec": 0, "ponState": "",
            "model": f"TP-Link Deco {main.get('device_model') or ''}".strip(), "firmware": str(main.get("software_ver") or ""),
            "linkUp": inet == "online" if inet else None,
            "clients": [{"mac": _mac(c.get("mac")), "ip": str(c.get("ip") or ""), "name": _decoded(c.get("name"))[:80], "online": c.get("online") is True,
                         "wired": {"wired": True, "wireless": False}.get(c.get("wire_type")), "band": _DECO_BANDS.get(str(c.get("connection_type")), "")}
                        for c in rows[:MAX_CLIENTS] if isinstance(c, dict)],
        }
    except (KeyError, IndexError):
        _raise(failed(ValueError(), host))
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        _raise(failed(exc, host))
    raise AssertionError  # _raise always raises


def _huawei_proof(password: str, salt: str, iterations: int, first: str, server: str) -> str:
    """The proof of the password (SCRAM), with the arguments of the HMAC the way round Huawei has them."""
    salted = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), iterations, 32)
    client_key = hmac.new(b"Client Key", salted, hashlib.sha256).digest()
    signature = hmac.new(f"{first},{server},{server}".encode(), hashlib.sha256(client_key).digest(), hashlib.sha256).digest()
    return bytes(a ^ b for a, b in zip(client_key, signature)).hex()


def probe_huawei_mesh(base: str, host: str, user: str, password: str) -> dict[str, Any]:
    if not password:
        _raise(refused())
    cookies = (urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),)
    csrf: dict[str, str] = {}

    def call(path: str, body: dict[str, Any] | None = None) -> str:
        data = None if body is None else json.dumps({"csrf": dict(csrf), **body}).encode()
        req = urllib.request.Request(f"{base}/{path}", data=data, headers={"Content-Type": "application/json"} if data else {})
        with open_device(req, TIMEOUT, cookies) as r:
            return r.read().decode("utf-8", errors="replace")

    def ask(path: str, body: dict[str, Any] | None = None) -> Any:
        text = call(path, body)
        wrapped = re.search(r"/\*(.*)\*/", text, re.S)  # some models answer while(1); /*[…]*/
        out = json.loads(wrapped[1] if wrapped else text)
        if isinstance(out, dict):
            csrf.update({k: str(out[k]) for k in ("csrf_param", "csrf_token") if out.get(k)})
        return out

    try:
        page = call("html/index.html")
        for name in ("csrf_param", "csrf_token"):
            found = re.search(rf'<meta name="{name}" content="([^"]+)"', page)
            if not found:
                raise ValueError("Not the page of a Huawei router")
            csrf[name] = found[1]
        first = secrets.token_hex(32)
        hello = ask("api/system/user_login_nonce", {"data": {"username": user or "admin", "firstnonce": first}})
        if hello.get("err") or not hello.get("servernonce"):
            _raise(refused())
        rounds = int(hello["iterations"])
        if not 1 <= rounds <= 1_000_000:
            raise ValueError("Unbelievable number of iterations")
        proof = _huawei_proof(password, hello["salt"], rounds, first, hello["servernonce"])
        done = ask("api/system/user_login_proof", {"data": {"clientproof": proof, "finalnonce": hello["servernonce"]}})
        if done.get("err"):
            _raise(refused())
        try:
            info, rows = ask("api/system/deviceinfo"), ask("api/system/HostInfo")
        finally:
            try:
                ask("api/system/user_logout", {})
            except (OSError, ValueError):
                pass  # what was read counts; the session ends by itself
        info = info if isinstance(info, dict) else {}
        if not isinstance(rows, list):
            raise ValueError("No list of clients")
        return {
            "ok": True, "protocol": "huawei-mesh", "vendor": "Huawei", "host": host, "modelKey": "huawei_k572", "ports": [], "ponState": "", "linkUp": None,
            "model": str(info.get("FriendlyName") or info.get("DeviceName") or "Huawei Wi-Fi Mesh"), "firmware": str(info.get("SoftwareVersion") or ""),
            "uptimeSec": int(to_float(info.get("UpTime")) or 0),
            "clients": [{"mac": _mac(c.get("MACAddress")), "ip": str(c.get("IPAddress") or ""), "name": str(c.get("ActualName") or c.get("HostName") or "")[:80],
                         "online": c.get("Active") in (True, 1, "1"), "rssi": c.get("rssi") if isinstance(c.get("rssi"), int) and c["rssi"] < 0 else None}
                        for c in rows[:MAX_CLIENTS] if isinstance(c, dict)],
        }
    except KeyError:
        _raise(failed(ValueError(), host))
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        _raise(failed(exc, host))
    raise AssertionError  # _raise always raises
