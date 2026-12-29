"""Central switches for outside lookups (/api/external-lookups): each service that is asked, and whether it may be."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from z9_common import read_json

DEFAULT_LOOKUPS: dict[str, bool] = {
    "publicIp": True,
    "spotPrice": True,
    "spotElecz": False,
    "spotEntsoe": False,
    "spotOctopus": False,
    "dnsbl": True,
    "updateCheck": True,
    "macLookup": True,
    "rdap": True,
    "threatFeed": False,
    "cveFeeds": True,
    "warranty": True,
}

LOOKUP_SERVICES: list[dict[str, str]] = [
    {"id": "publicIp", "hosts": "ipinfo.io, ipwho.is, api.ipify.org, api6.ipify.org"},
    {"id": "spotPrice", "hosts": "api.spot-hinta.fi"},
    {"id": "spotElecz", "hosts": "elecz-api.vercel.app"},
    {"id": "spotEntsoe", "hosts": "web-api.tp.entsoe.eu"},
    {"id": "spotOctopus", "hosts": "api.octopus.energy"},
    {"id": "dnsbl", "hosts": "zen.spamhaus.org, bl.spamcop.net, b.barracudacentral.org"},
    {"id": "updateCheck", "hosts": "api.github.com/repos/stsfin/lannoc"},
    {"id": "macLookup", "hosts": "api.maclookup.app, www.macvendorlookup.com"},
    {"id": "rdap", "hosts": "rdap.org, whois.iana.org, whois (TCP 43)"},
    {"id": "threatFeed", "hosts": "feodotracker.abuse.ch, urlhaus.abuse.ch, bazaar.abuse.ch"},
    {"id": "cveFeeds", "hosts": "www.cisa.gov, api.osv.dev"},
    {"id": "warranty", "hosts": "apigtwb2c.us.dell.com, support.hp.com, warranty.api.hp.com, pcsupport.lenovo.com, supportapi.lenovo.com, www.asus.com"},
]


def get_external_lookups(saved: dict[str, Any] | None) -> dict[str, bool]:
    raw = (saved or {}).get("externalLookups") if isinstance((saved or {}).get("externalLookups"), dict) else {}
    out = {k: bool(raw.get(k, default)) for k, default in DEFAULT_LOOKUPS.items()}
    # The MAC lookup has a card of its own with the same switch: one setting, shown in both places.
    card = (saved or {}).get("maclookup")
    out["macLookup"] = bool(card.get("enabled", True)) if isinstance(card, dict) else True
    return out


def lookup_allowed(saved: dict[str, Any] | None, key: str) -> bool:
    """Whether Settings → Security & API → Outside Lookups allows this one."""
    return get_external_lookups(saved if isinstance(saved, dict) else None).get(key, True)


def lookup_allowed_in(data_dir: Path, key: str) -> bool:
    """The same for code that has only the data folder, such as the threads of the RMM."""
    return lookup_allowed(read_json(Path(data_dir) / "settings.json", {}, dict), key)


def save_external_lookups(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, bool]:
    cur = get_external_lookups(saved)
    src = body.get("lookups") if isinstance(body.get("lookups"), dict) else body
    for k in DEFAULT_LOOKUPS:
        if isinstance(src.get(k), bool):  # the text "false" is not a choice, and would count as on
            cur[k] = src[k]
    saved["externalLookups"] = {k: v for k, v in cur.items() if k != "macLookup"}
    if isinstance(src.get("macLookup"), bool):
        card = saved.get("maclookup")
        saved["maclookup"] = {**(card if isinstance(card, dict) else {}), "enabled": src["macLookup"]}
    return dict(cur)


def _route_get(req: Any) -> None:
    req.send(200, {"ok": True, "lookups": get_external_lookups(req.settings()), "services": LOOKUP_SERVICES})


def _route_save(req: Any) -> None:
    body = req.body(allow_empty=False)
    # Applied as well: the running MAC lookup holds its own copy of the settings.
    updated = req.service("update_and_apply_settings")(lambda cur: save_external_lookups(cur, body))
    req.send(200, {"ok": True, "lookups": updated, "services": LOOKUP_SERVICES})


ROUTES = [
    ("GET",  "/api/external-lookups", _route_get,  None),
    ("POST", "/api/external-lookups", _route_save, None),
]
