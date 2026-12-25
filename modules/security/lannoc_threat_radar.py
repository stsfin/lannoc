"""Connections to addresses known for malware (/api/security/threat-radar*).

The lists come from abuse.ch: Feodo Tracker (servers that control infected computers) and URLhaus (addresses that hand out
malware). They are compared with the connections the NetFlow / sFlow collector has seen, so it finds nothing until a router or
switch sends its flows to this server. Endpoints do not report their connections, DNS queries or file hashes (docs/ROADMAP.md).
"""
from __future__ import annotations

import ipaddress
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

import lannoc_netflow
from lannoc_common import KeyedError, now_iso, read_json, write_json
from lannoc_external_lookups import lookup_allowed
from lannoc_msp_fleet_data import customer_scope
from lannoc_rmm_endpoint_tools import allowed

FEODO_URL = "https://feodotracker.abuse.ch/downloads/ipblocklist_recommended.txt"
URLHAUS_RECENT_URL = "https://urlhaus.abuse.ch/downloads/text_recent/"
_MOST_BYTES = 20_000_000
_REFRESH_SEC, _CHECK_SEC = 86400, 600

_LOCK = threading.Lock()
_next_refresh = _next_check = 0.0


def _cache_path(data_dir: Path) -> Path:
    return Path(data_dir) / "threat_radar_cache.json"


def _public(value: str) -> str:
    """The address when it is one on the internet, else "": a private one on a list must not raise an alarm for the own router."""
    try:
        ip = ipaddress.IPv4Address(value)
    except ValueError:
        return ""
    return str(ip) if ip.is_global and not ip.is_multicast else ""


def parse_feodo_ips(text: str) -> set[str]:
    return {ip for line in str(text or "").splitlines() if (ip := _public(line.strip()))}


def parse_urlhaus_ips(text: str) -> set[str]:
    """The addresses in a list of URLs. Host names are left out: a flow has only addresses."""
    out = set()
    for line in str(text or "").splitlines():
        try:
            host = urllib.parse.urlsplit(line.strip()).hostname or ""
        except ValueError:
            continue
        if ip := _public(host):
            out.add(ip)
    return out


def _load(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_cache_path(data_dir), {})
    raw = raw if isinstance(raw, dict) else {}
    lists = raw.get("lists") if isinstance(raw.get("lists"), dict) else {}
    return {
        "lists": {name: [str(x) for x in ips] for name, ips in lists.items() if isinstance(ips, list)},
        "refreshed_at": str(raw.get("refreshed_at") or ""),
        "last_scan_at": str(raw.get("last_scan_at") or ""),
        "hits": [h for h in (raw.get("hits") or []) if isinstance(h, dict)][:200],
        "errors": [str(e) for e in (raw.get("errors") or [])][:10],
    }


def _change(data_dir: Path, fields: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        cur = {**_load(data_dir), **fields}
        write_json(_cache_path(data_dir), cur)
    return cur


def _fetch_text(url: str, opener: Callable[..., Any] | None = None) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Z9-Control-Center"})
    if opener is not None:
        return str(opener(req))
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read(_MOST_BYTES).decode("utf-8", errors="replace")


def refresh_threat_feeds(data_dir: Path, settings: dict[str, Any] | None, opener: Callable[..., Any] | None = None) -> dict[str, Any]:
    """Fetches both lists. One that cannot be fetched keeps what it had."""
    if not lookup_allowed(settings, "threatFeed"):
        raise KeyedError("extLkDisabled", "This outside lookup is turned off in Settings → Security → Outside Lookups.")
    lists, errors = dict(_load(data_dir)["lists"]), []
    for name, url, parse in (("Feodo Tracker", FEODO_URL, parse_feodo_ips), ("URLhaus", URLHAUS_RECENT_URL, parse_urlhaus_ips)):
        try:
            lists[name] = sorted(parse(_fetch_text(url, opener)))
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    fields = {"lists": lists, "errors": errors}
    if len(errors) < 2:
        fields["refreshed_at"] = now_iso()
    _change(data_dir, fields)
    return get_threat_radar_state(data_dir)


def scan_flows(data_dir: Path, topology: dict[str, Any] | None) -> dict[str, Any]:
    """Which conversations of the collector had a listed address at one end."""
    lists = {name: set(ips) for name, ips in _load(data_dir)["lists"].items()}
    hits = []
    for c in lannoc_netflow.conversations(topology):
        for bad, own, name in ((c["dst"], c["src"], c["srcName"]), (c["src"], c["dst"], c["dstName"])):
            feed = next((n for n, ips in lists.items() if bad in ips), "")
            if feed:
                hits.append({"host": name, "ip": own, "ioc": bad, "feed": feed, "bytes": int(c.get("bytes") or 0)})
    _change(data_dir, {"last_scan_at": now_iso(), "hits": hits[:200]})
    return get_threat_radar_state(data_dir)


def get_threat_radar_state(data_dir: Path) -> dict[str, Any]:
    c = _load(data_dir)
    return {"ok": True, "refreshed_at": c["refreshed_at"], "last_scan_at": c["last_scan_at"], "address_count": len(set().union(*c["lists"].values())),
            "collector_running": bool(lannoc_netflow.status()["running"]), "hit_count": len(c["hits"]), "hits": c["hits"], "errors": c["errors"]}


def maybe_check(data_dir: Path, settings: dict[str, Any], topology_loader: Callable[[], dict[str, Any]], alert_fn: Callable[..., Any]) -> None:
    """Asked once a minute: new lists once a day, a look at the flows every ten minutes, and an alert for each match."""
    global _next_refresh, _next_check
    now = time.monotonic()
    if now < _next_check or not lookup_allowed(settings, "threatFeed") or not lannoc_netflow.status()["running"]:
        return
    _next_check = now + _CHECK_SEC
    if now >= _next_refresh:
        errors = refresh_threat_feeds(data_dir, settings)["errors"]
        _next_refresh = now + (3600 if errors else _REFRESH_SEC)
    for h in scan_flows(data_dir, topology_loader())["hits"]:
        alert_fn("known_bad_address", f"{h['ip']}|{h['ioc']}", h["host"], f"{h['host']} ({h['ip']}) exchanged data with {h['ioc']}, which is on the {h['feed']} list of abuse.ch.")


# --- routes --------------------------------------------------------------------------------------------------------

def _may_see(req: Any) -> bool:
    """The flows are those of the whole network and belong to no customer."""
    if not allowed(req, "rmm_view"):
        return False
    if customer_scope(req) is None:
        return True
    req.send(403, {"ok": False, "error_key": "v63ErrScope", "error": "Your role is limited to some customers. It can only change what belongs to them."})
    return False


def _route_state(req: Any) -> None:
    if _may_see(req):
        req.send(200, get_threat_radar_state(req.data_dir))


def _route_refresh(req: Any) -> None:
    if _may_see(req):
        req.send_result(refresh_threat_feeds(req.data_dir, req.settings()))


def _route_scan(req: Any) -> None:
    if _may_see(req):
        req.send(200, scan_flows(req.data_dir, req.topology()))


ROUTES = [
    ("GET",  "/api/security/threat-radar",         _route_state,   "audit"),
    ("POST", "/api/security/threat-radar/refresh", _route_refresh, "audit"),
    ("POST", "/api/security/threat-radar/scan",    _route_scan,    "audit"),
]
