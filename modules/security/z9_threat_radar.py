"""Threat lists for IPs, DNS domains, and file hashes (/api/security/threat-radar*).

Fetches public abuse.ch lists:
- Feodo Tracker (malicious C2 IPv4 addresses)
- URLhaus (malicious URLs -> IPv4 addresses + DNS domains)
- MalwareBazaar (recent malware SHA-256 file hashes)

Compares them against NetFlow / sFlow conversations AND enrolled RMM endpoints' reported open connections,
recent DNS queries, and temp/staging executable SHA-256 hashes.
"""
from __future__ import annotations

import ipaddress
import re
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

import z9_netflow
from z9_common import KeyedError, now_iso, read_json, write_json
from z9_external_lookups import lookup_allowed
from z9_msp_fleet_data import customer_scope, fleet_agents
from z9_rmm_endpoint_tools import allowed

FEODO_URL = "https://feodotracker.abuse.ch/downloads/ipblocklist_recommended.txt"
URLHAUS_RECENT_URL = "https://urlhaus.abuse.ch/downloads/text_recent/"
MALWAREBAZAAR_SHA256_URL = "https://bazaar.abuse.ch/export/txt/sha256/recent/"
_MOST_BYTES = 20_000_000
_REFRESH_SEC, _CHECK_SEC = 86400, 600
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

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
    """The public IPv4 addresses in a list of URLs."""
    out = set()
    for line in str(text or "").splitlines():
        try:
            host = urllib.parse.urlsplit(line.strip()).hostname or ""
        except ValueError:
            continue
        if ip := _public(host):
            out.add(ip)
    return out


def parse_urlhaus_domains(text: str) -> set[str]:
    """The DNS hostnames (excluding raw IPs) in a list of URLs."""
    out = set()
    for line in str(text or "").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        try:
            host = (urllib.parse.urlsplit(s).hostname or "").strip().rstrip(".").lower()
        except ValueError:
            continue
        if not host or "." not in host:
            continue
        try:
            ipaddress.ip_address(host)
            continue
        except ValueError:
            pass
        if not host.endswith((".local", ".lan", ".arpa")):
            out.add(host)
    return out


def parse_malwarebazaar_hashes(text: str) -> set[str]:
    """Recent malware SHA-256 hashes from MalwareBazaar."""
    out = set()
    for line in str(text or "").splitlines():
        h = line.strip().lower()
        if _SHA256_RE.match(h):
            out.add(h)
    return out


def _load(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_cache_path(data_dir), {})
    raw = raw if isinstance(raw, dict) else {}
    lists = raw.get("lists") if isinstance(raw.get("lists"), dict) else {}
    return {
        "lists": {name: [str(x) for x in ips] for name, ips in lists.items() if isinstance(ips, list)},
        "domains": [str(d) for d in (raw.get("domains") or []) if isinstance(d, str)],
        "hashes": [str(h) for h in (raw.get("hashes") or []) if isinstance(h, str)],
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
    """Fetches Feodo Tracker (IPs), URLhaus (IPs + DNS domains), and MalwareBazaar (SHA-256 hashes). Failed feeds keep previous data."""
    if not lookup_allowed(settings, "threatFeed"):
        raise KeyedError("extLkDisabled", "This outside lookup is turned off in Settings → Security & API → Outside Lookups.")
    cur = _load(data_dir)
    lists = dict(cur["lists"])
    domains = list(cur["domains"])
    hashes = list(cur["hashes"])
    errors: list[str] = []

    try:
        lists["Feodo Tracker"] = sorted(parse_feodo_ips(_fetch_text(FEODO_URL, opener)))
    except Exception as exc:
        errors.append(f"Feodo Tracker: {exc}")

    try:
        uh_txt = _fetch_text(URLHAUS_RECENT_URL, opener)
        lists["URLhaus"] = sorted(parse_urlhaus_ips(uh_txt))
        domains = sorted(parse_urlhaus_domains(uh_txt))[:50_000]
    except Exception as exc:
        errors.append(f"URLhaus: {exc}")

    try:
        hashes = sorted(parse_malwarebazaar_hashes(_fetch_text(MALWAREBAZAAR_SHA256_URL, opener)))[:50_000]
    except Exception as exc:
        errors.append(f"MalwareBazaar: {exc}")

    fields: dict[str, Any] = {"lists": lists, "domains": domains, "hashes": hashes, "errors": errors}
    if len(errors) < 3:
        fields["refreshed_at"] = now_iso()
    _change(data_dir, fields)
    return get_threat_radar_state(data_dir)


def scan_flows(data_dir: Path, topology: dict[str, Any] | None) -> dict[str, Any]:
    """Compare NetFlow/sFlow traffic AND enrolled RMM endpoints (connections, DNS queries, file hashes) against abuse.ch lists."""
    c_data = _load(data_dir)
    lists = {name: set(ips) for name, ips in c_data["lists"].items()}
    bad_domains = set(c_data["domains"])
    bad_hashes = set(c_data["hashes"])
    hits: list[dict[str, Any]] = []
    seen_hits: set[tuple[str, str, str]] = set()

    def _add(hit: dict[str, Any]) -> None:
        key = (str(hit.get("kind") or ""), str(hit.get("host") or ""), str(hit.get("ioc") or ""))
        if key not in seen_hits:
            seen_hits.add(key)
            hits.append(hit)

    # 1. NetFlow / sFlow conversations
    for c in z9_netflow.conversations(topology):
        for bad, own, name in ((c["dst"], c["src"], c["srcName"]), (c["src"], c["dst"], c["dstName"])):
            feed = next((n for n, ips in lists.items() if bad in ips), "")
            if feed:
                _add({"kind": "flow_ip", "host": name, "ip": own, "ioc": bad, "feed": feed, "bytes": int(c.get("bytes") or 0)})

    # 2. Enrolled RMM endpoints: open connections, DNS queries, and file SHA-256 hashes
    for ag in fleet_agents(data_dir):
        host = str(ag.get("hostname") or ag.get("agent_id") or "")
        own_ip = str(ag.get("ip") or ag.get("source_ip") or "")
        tel = ag.get("telemetry") if isinstance(ag.get("telemetry"), dict) else {}

        for conn in (tel.get("open_connections") or []):
            if not isinstance(conn, dict):
                continue
            rip = str(conn.get("ip") or "").strip()
            feed = next((n for n, ips in lists.items() if rip in ips), "")
            if feed:
                _add({"kind": "endpoint_ip", "host": host, "ip": own_ip, "ioc": rip, "port": int(conn.get("port") or 0), "feed": feed})

        for dom in (tel.get("dns_queries") or []):
            d = str(dom or "").strip().rstrip(".").lower()
            if d and d in bad_domains:
                _add({"kind": "endpoint_dns", "host": host, "ip": own_ip, "ioc": d, "feed": "URLhaus DNS"})

        for fh in (tel.get("file_hashes") or []):
            if not isinstance(fh, dict):
                continue
            sha = str(fh.get("sha256") or "").strip().lower()
            if sha and sha in bad_hashes:
                _add({"kind": "endpoint_hash", "host": host, "ip": own_ip, "ioc": sha, "path": str(fh.get("path") or ""), "feed": "MalwareBazaar"})

    _change(data_dir, {"last_scan_at": now_iso(), "hits": hits[:200]})
    return get_threat_radar_state(data_dir)


def get_threat_radar_state(data_dir: Path) -> dict[str, Any]:
    c = _load(data_dir)
    agents = fleet_agents(data_dir)
    reporting = sum(
        1 for a in agents
        if isinstance(a.get("telemetry"), dict)
        and (a["telemetry"].get("open_connections") or a["telemetry"].get("dns_queries") or a["telemetry"].get("file_hashes"))
    )
    return {
        "ok": True,
        "refreshed_at": c["refreshed_at"],
        "last_scan_at": c["last_scan_at"],
        "address_count": len(set().union(*c["lists"].values())) if c["lists"] else 0,
        "domain_count": len(c["domains"]),
        "hash_count": len(c["hashes"]),
        "endpoints_reporting": reporting,
        "collector_running": bool(z9_netflow.status()["running"]),
        "hit_count": len(c["hits"]),
        "hits": c["hits"],
        "errors": c["errors"],
    }


def maybe_check(data_dir: Path, settings: dict[str, Any], topology_loader: Callable[[], dict[str, Any]], alert_fn: Callable[..., Any]) -> None:
    """Asked once a minute: new lists once a day, a look at flows & endpoints every ten minutes, and an alert for each match."""
    global _next_refresh, _next_check
    now = time.monotonic()
    if now < _next_check or not lookup_allowed(settings, "threatFeed"):
        return
    if not z9_netflow.status()["running"] and not fleet_agents(data_dir):
        return
    _next_check = now + _CHECK_SEC
    if now >= _next_refresh:
        errors = refresh_threat_feeds(data_dir, settings)["errors"]
        _next_refresh = now + (3600 if errors else _REFRESH_SEC)
    for h in scan_flows(data_dir, topology_loader())["hits"]:
        kind = str(h.get("kind") or "flow_ip")
        if kind == "endpoint_dns":
            alert_fn("known_bad_domain", f"{h['host']}|{h['ioc']}", h["host"], f"{h['host']} resolved domain {h['ioc']}, which is on the {h['feed']} list of abuse.ch.")
        elif kind == "endpoint_hash":
            alert_fn("known_bad_file_hash", f"{h['host']}|{h['ioc']}", h["host"], f"{h['host']} has file {h.get('path') or h['ioc']} matching MalwareBazaar SHA-256 {h['ioc'][:16]}….")
        else:
            alert_fn("known_bad_address", f"{h['ip']}|{h['ioc']}", h["host"], f"{h['host']} ({h['ip']}) exchanged data with {h['ioc']}, which is on the {h['feed']} list of abuse.ch.")


# --- routes --------------------------------------------------------------------------------------------------------

def _may_see(req: Any) -> bool:
    """The flows are those of the whole network and belong to no customer."""
    if not allowed(req, "rmm_view"):
        return False
    if customer_scope(req) is None:
        return True
    req.send(403, {"ok": False, "error_key": "commonErrScope", "error": "Your role is limited to some customers. It can only change what belongs to them."})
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
