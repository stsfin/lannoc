"""DNS & C2 Threat-Feed Radar (/api/security/threat-radar*).

Fetches and caches Abuse.ch threat feeds (Feodo Tracker C2 IP blocklist and MalwareBazaar / URLhaus
recent indicators) and matches endpoint DNS queries, open connections, and NetFlow destinations
against them to detect infected hosts early.
"""
from __future__ import annotations

import ipaddress
import re
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from lannoc_common import now_iso, read_json, write_json
from lannoc_msp_fleet_data import customer_scope, fleet_agents
from lannoc_rmm_endpoint_tools import allowed

FEODO_URL = "https://feodotracker.abuse.ch/downloads/ipblocklist_recommended.txt"
MALWAREBAZAAR_SHA_URL = "https://bazaar.abuse.ch/export/txt/sha256/recent/"
URLHAUS_RECENT_URL = "https://urlhaus.abuse.ch/downloads/text_recent/"

_LOCK = threading.Lock()
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def _cache_path(data_dir: Path) -> Path:
    return Path(data_dir) / "threat_radar_cache.json"


def parse_feodo_ips(text: str) -> list[str]:
    out: set[str] = set()
    for line in str(text or "").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        try:
            ipaddress.IPv4Address(s)
            out.add(s)
        except ValueError:
            continue
    return sorted(out)


def parse_malwarebazaar_hashes(text: str) -> list[str]:
    out: set[str] = set()
    for line in str(text or "").splitlines():
        s = line.strip().lower()
        if s and not s.startswith("#") and _SHA256_RE.match(s):
            out.add(s)
    return sorted(out)[:5000]


def parse_urlhaus_hosts(text: str) -> tuple[list[str], list[str]]:
    """Extract malicious domains and IPv4s from a URLhaus/Abuse.ch URL list."""
    domains: set[str] = set()
    ips: set[str] = set()
    for line in str(text or "").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        try:
            host = (urllib.parse.urlsplit(s).hostname or "").strip().lower().rstrip(".")
        except Exception:
            continue
        if not host:
            continue
        try:
            ipaddress.IPv4Address(host)
            ips.add(host)
        except ValueError:
            if "." in host and len(host) <= 253:
                domains.add(host)
    return sorted(domains)[:10000], sorted(ips)[:5000]


def _load_cache(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_cache_path(data_dir), {})
    if not isinstance(raw, dict):
        raw = {}
    return {
        "feodo_ips": [str(x) for x in (raw.get("feodo_ips") or []) if x],
        "malware_domains": [str(x).lower() for x in (raw.get("malware_domains") or []) if x],
        "malware_hashes": [str(x).lower() for x in (raw.get("malware_hashes") or []) if x],
        "refreshed_at": str(raw.get("refreshed_at") or ""),
        "last_scan_at": str(raw.get("last_scan_at") or ""),
        "hits": [h for h in (raw.get("hits") or []) if isinstance(h, dict)][:200],
        "errors": [str(e) for e in (raw.get("errors") or [])][:10],
    }


def _fetch_text(url: str, opener: Callable[..., Any] | None = None, timeout: float = 12.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Z9-Control-Center/threat-radar"})
    if opener is not None:
        return str(opener(req, timeout=timeout))
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def refresh_threat_feeds(
    data_dir: Path,
    settings: dict[str, Any] | None = None,
    opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Fetch Feodo Tracker & MalwareBazaar/URLhaus feeds and persist them locally."""
    errors: list[str] = []
    feodo_ips: list[str] = []
    mal_domains: list[str] = []
    mal_hashes: list[str] = []
    try:
        feodo_ips = parse_feodo_ips(_fetch_text(FEODO_URL, opener=opener))
    except Exception as exc:
        errors.append(f"Feodo Tracker: {exc}")
    try:
        doms, uh_ips = parse_urlhaus_hosts(_fetch_text(URLHAUS_RECENT_URL, opener=opener))
        mal_domains = doms
        feodo_ips = sorted(set(feodo_ips) | set(uh_ips))
    except Exception as exc:
        errors.append(f"URLhaus: {exc}")
    try:
        mal_hashes = parse_malwarebazaar_hashes(_fetch_text(MALWAREBAZAAR_SHA_URL, opener=opener))
    except Exception as exc:
        errors.append(f"MalwareBazaar: {exc}")

    with _LOCK:
        cur = _load_cache(data_dir)
        if feodo_ips:
            cur["feodo_ips"] = feodo_ips
        if mal_domains:
            cur["malware_domains"] = mal_domains
        if mal_hashes:
            cur["malware_hashes"] = mal_hashes
        cur["refreshed_at"] = now_iso()
        cur["errors"] = errors
        write_json(_cache_path(data_dir), cur)
    return {
        "ok": True,
        "refreshed_at": cur["refreshed_at"],
        "feodo_ip_count": len(cur["feodo_ips"]),
        "malware_domain_count": len(cur["malware_domains"]),
        "malware_hash_count": len(cur["malware_hashes"]),
        "errors": errors,
    }


def scan_endpoints_against_iocs(
    data_dir: Path,
    *,
    agents: list[dict[str, Any]] | None = None,
    extra_dns: list[dict[str, Any]] | None = None,
    extra_connections: list[dict[str, Any]] | None = None,
    scope: list[str] | None = None,
    alert_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Match endpoint open connections, DNS queries, and file hashes against cached Abuse.ch IOCs."""
    with _LOCK:
        cache = _load_cache(data_dir)
    c2_ips = set(cache["feodo_ips"])
    bad_domains = set(cache["malware_domains"])
    bad_hashes = set(cache["malware_hashes"])

    ep_list = list(agents) if agents is not None else fleet_agents(data_dir, scope)
    hits: list[dict[str, Any]] = []
    ts = now_iso()

    def _add_hit(host: str, agent_id: str, kind: str, ioc: str, feed: str) -> None:
        hits.append({"ts": ts, "host": host, "agent_id": agent_id, "kind": kind, "ioc": ioc, "feed": feed, "severity": "critical"})

    for ag in ep_list:
        if not isinstance(ag, dict):
            continue
        aid = str(ag.get("agent_id") or "")
        host = str(ag.get("hostname") or aid or "unknown")
        tel = ag.get("telemetry") if isinstance(ag.get("telemetry"), dict) else {}
        conns = tel.get("open_connections") or tel.get("connections") or ag.get("open_connections") or []
        for c in conns if isinstance(conns, list) else []:
            rip = str(c.get("remote_ip") or c.get("dst_ip") or c.get("ip") or "" if isinstance(c, dict) else c).strip()
            if rip and rip in c2_ips:
                _add_hit(host, aid, "c2_connection", rip, "Abuse.ch Feodo Tracker")
        dns_list = tel.get("dns_queries") or ag.get("dns_queries") or []
        for q in dns_list if isinstance(dns_list, list) else []:
            dom = str(q.get("domain") or q.get("query") or "" if isinstance(q, dict) else q).strip().lower().rstrip(".")
            if dom and dom in bad_domains:
                _add_hit(host, aid, "malicious_dns", dom, "Abuse.ch URLhaus")
        hashes = tel.get("file_hashes") or ag.get("file_hashes") or []
        for h in hashes if isinstance(hashes, list) else []:
            hv = str(h.get("sha256") if isinstance(h, dict) else h).strip().lower()
            if hv and hv in bad_hashes:
                _add_hit(host, aid, "malware_hash", hv, "Abuse.ch MalwareBazaar")

    for row in (extra_dns or []):
        if isinstance(row, dict):
            dom = str(row.get("domain") or "").strip().lower().rstrip(".")
            if dom and dom in bad_domains:
                _add_hit(str(row.get("host") or row.get("client") or "network"), "", "malicious_dns", dom, "Abuse.ch URLhaus")

    for row in (extra_connections or []):
        if isinstance(row, dict):
            rip = str(row.get("dst_ip") or row.get("remote_ip") or "").strip()
            if rip and rip in c2_ips:
                _add_hit(str(row.get("src_ip") or row.get("host") or "network"), "", "c2_connection", rip, "Abuse.ch Feodo Tracker")

    with _LOCK:
        cache["last_scan_at"] = ts
        cache["hits"] = hits[:200]
        write_json(_cache_path(data_dir), cache)

    if hits and alert_fn is not None:
        alert_fn("threat_radar_hit", f"{len(hits)} C2/malware indicator match(es) detected", hits)

    return {
        "ok": True,
        "scanned_at": ts,
        "hit_count": len(hits),
        "hits": hits,
        "feed_stats": {
            "feodo_ip_count": len(c2_ips),
            "malware_domain_count": len(bad_domains),
            "malware_hash_count": len(bad_hashes),
            "refreshed_at": cache["refreshed_at"],
        },
    }


def get_threat_radar_state(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        c = _load_cache(data_dir)
    return {
        "ok": True,
        "refreshed_at": c["refreshed_at"],
        "last_scan_at": c["last_scan_at"],
        "feodo_ip_count": len(c["feodo_ips"]),
        "malware_domain_count": len(c["malware_domains"]),
        "malware_hash_count": len(c["malware_hashes"]),
        "hit_count": len(c["hits"]),
        "hits": c["hits"],
        "errors": c["errors"],
    }


def _route_state(req: Any) -> None:
    req.send(200, get_threat_radar_state(req.data_dir))


def _route_refresh(req: Any) -> None:
    req.send(200, refresh_threat_feeds(req.data_dir, settings=req.settings()))


def _route_scan(req: Any) -> None:
    if not allowed(req, "rmm_view"):
        return
    body = req.body(allow_empty=True) or {}
    req.send(200, scan_endpoints_against_iocs(
        req.data_dir,
        extra_dns=body.get("dns_queries") if isinstance(body.get("dns_queries"), list) else None,
        extra_connections=body.get("connections") if isinstance(body.get("connections"), list) else None,
        scope=customer_scope(req),
    ))


ROUTES = [
    ("GET",  "/api/security/threat-radar",         _route_state,   "audit"),
    ("POST", "/api/security/threat-radar/refresh", _route_refresh, "audit"),
    ("POST", "/api/security/threat-radar/scan",    _route_scan,    "audit"),
]
