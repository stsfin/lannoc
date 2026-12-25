"""How the clients of single brands call a device, and what they answer when it refuses or stays silent."""
from __future__ import annotations

import re
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any

from lannoc_common import KeyedError, make_ssl_ctx, open_url, service_refused


def refused() -> dict[str, Any]:
    return {"ok": False, "error_key": "vndErrLogin", "error": "The device refused the sign-in. Check the user name and the password."}


def nothing() -> dict[str, Any]:
    return {"ok": False, "error_key": "vndErrNoData", "error": "The device answered, but not with this brand's data. Check the brand and the address."}


def failed(exc: Exception, device: str) -> dict[str, Any]:
    """What to answer when a call failed: the reason, in a form that the page can translate."""
    if isinstance(exc, KeyedError):
        return exc.refusal()
    if isinstance(exc, urllib.error.HTTPError):
        return refused() if exc.code in (401, 403) else service_refused(device, exc.code, exc.reason).refusal()
    if isinstance(exc, OSError):
        return KeyedError("v60WrFailed", f"{device} did not answer: {exc}", {"vendor": device, "detail": str(exc)}).refusal()
    if isinstance(exc, (ValueError, ET.ParseError, AttributeError, TypeError)):  # not JSON or XML, or another shape
        return nothing()
    raise exc


def device_url(host: str, port: int = 0, scheme: str = "http") -> str:
    """The address without a slash at the end. A typed http:// or https:// and a typed port are kept."""
    s = str(host or "").strip()
    if "://" in s:
        scheme, s = s.split("://", 1)
        scheme = scheme.lower()
        if scheme not in ("http", "https"):
            raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
        port = 0 if port in (80, 443) else port  # the form fills these in by itself
    s = re.split(r"[/?#]", s, maxsplit=1)[0].rsplit("@", 1)[-1]
    if s.count(":") > 1 and not s.startswith("["):
        s = f"[{s}]"
    if port and port != {"http": 80, "https": 443}[scheme] and not re.search(r"(?:^[^:]*|\]):\d+$", s):
        s = f"{s}:{port}"
    return f"{scheme}://{s}"


def device_host(host: str) -> str:
    return urllib.parse.urlsplit(device_url(host)).hostname or ""


def open_device(req: Any, timeout: float, handlers: tuple[Any, ...] = (), verify: bool = False) -> Any:
    """Devices in the own network have certificates of their own. A redirect is not followed: the password would go along."""
    return open_url(req, timeout, context=make_ssl_ctx(not verify), handlers=handlers)
