"""Central switches for outside lookups (/api/external-lookups): ipinfo/ipwho.is/ipify, spot-hinta.fi, and DNSBL."""
from __future__ import annotations

from typing import Any

DEFAULT_LOOKUPS: dict[str, bool] = {
    "publicIp": True,
    "spotPrice": True,
    "dnsbl": True,
    "updateCheck": True,
    "macLookup": True,
    "rdap": True,
}

LOOKUP_SERVICES: list[dict[str, str]] = [
    {"id": "publicIp", "hosts": "ipinfo.io, ipwho.is, api.ipify.org, api6.ipify.org"},
    {"id": "spotPrice", "hosts": "api.spot-hinta.fi"},
    {"id": "dnsbl", "hosts": "zen.spamhaus.org, bl.spamcop.net, b.barracudacentral.org"},
    {"id": "updateCheck", "hosts": "api.github.com"},
    {"id": "macLookup", "hosts": "api.maclookup.app, www.macvendorlookup.com"},
    {"id": "rdap", "hosts": "rdap.org"},
]


def get_external_lookups(saved: dict[str, Any] | None) -> dict[str, bool]:
    raw = (saved or {}).get("externalLookups") if isinstance((saved or {}).get("externalLookups"), dict) else {}
    out = {k: bool(raw.get(k, default)) for k, default in DEFAULT_LOOKUPS.items()}
    if "macLookup" not in raw and isinstance((saved or {}).get("macLookup"), dict) and "enabled" in saved["macLookup"]:
        out["macLookup"] = bool(saved["macLookup"]["enabled"])
    return out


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
    if isinstance(src.get("macLookup"), bool):
        ml = dict(saved.get("macLookup") or {}) if isinstance(saved.get("macLookup"), dict) else {}
        ml["enabled"] = bool(cur["macLookup"])
        saved["macLookup"] = ml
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
