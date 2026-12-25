"""Central switches for outside lookups (/api/external-lookups): ipinfo/ipwho.is/ipify, spot-hinta.fi, and DNSBL."""
from __future__ import annotations

from typing import Any

DEFAULT_LOOKUPS: dict[str, bool] = {
    "publicIp": True,
    "spotPrice": True,
    "dnsbl": True,
}

LOOKUP_SERVICES: list[dict[str, str]] = [
    {"id": "publicIp", "hosts": "ipinfo.io, ipwho.is, api.ipify.org, api6.ipify.org"},
    {"id": "spotPrice", "hosts": "api.spot-hinta.fi"},
    {"id": "dnsbl", "hosts": "zen.spamhaus.org, bl.spamcop.net, b.barracudacentral.org"},
]


def get_external_lookups(saved: dict[str, Any] | None) -> dict[str, bool]:
    raw = (saved or {}).get("externalLookups") if isinstance((saved or {}).get("externalLookups"), dict) else {}
    return {k: bool(raw.get(k, default)) for k, default in DEFAULT_LOOKUPS.items()}


def lookup_allowed(saved: dict[str, Any] | None, key: str) -> bool:
    """True unless the operator explicitly turned this external lookup off in Settings."""
    if not isinstance(saved, dict):
        return DEFAULT_LOOKUPS.get(key, True)
    raw = saved.get("externalLookups")
    if not isinstance(raw, dict):
        return DEFAULT_LOOKUPS.get(key, True)
    return bool(raw.get(key, DEFAULT_LOOKUPS.get(key, True)))


def save_external_lookups(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, bool]:
    cur = get_external_lookups(saved)
    src = body.get("lookups") if isinstance(body.get("lookups"), dict) else body
    for k in DEFAULT_LOOKUPS:
        if isinstance(src.get(k), bool):  # the text "false" is not a choice, and would count as on
            cur[k] = src[k]
    saved["externalLookups"] = cur
    return dict(cur)


def _route_get(req: Any) -> None:
    req.send(200, {"ok": True, "lookups": get_external_lookups(req.settings()), "services": LOOKUP_SERVICES})


def _route_save(req: Any) -> None:
    body = req.body(allow_empty=False)
    updated = req.update_settings(lambda cur: save_external_lookups(cur, body))
    req.send(200, {"ok": True, "lookups": updated, "services": LOOKUP_SERVICES})


ROUTES = [
    ("GET",  "/api/external-lookups", _route_get,  None),
    ("POST", "/api/external-lookups", _route_save, None),
]
