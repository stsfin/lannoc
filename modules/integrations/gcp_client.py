#!/usr/bin/env python3
"""
Z9 Control Center — Zero-Dependency Google Cloud Platform (GCP) Hybrid Cloud Client
Monitors VPC Networks & Subnets (with local LAN CIDR overlap warnings),
Cloud VPN Tunnels, Compute Engine VMs, and GKE Clusters using pure Python stdlib.
Supports:
  1) OAuth2 Refresh Token (client_id + client_secret + refresh_token)
  2) Service Account JSON key (RS256 JWT signed via system openssl CLI)
  3) Direct Bearer Access Token
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import shutil
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from lannoc_common import KeyedError, Remembered, node_ips

_TOKEN_CACHE: dict[str, tuple[str, float]] = {}
_overview = Remembered(60)
_SECRETS = ("clientSecret", "refreshToken", "serviceAccountJson", "accessToken")


def get_gcp_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    g = (saved or {}).get("gcp") or {}
    return {
        "enabled": bool(g.get("enabled", False)),
        "projectId": str(g.get("projectId") or ""),
        "authMode": str(g.get("authMode") or "oauth"),  # oauth | service_account | access_token
        "clientId": str(g.get("clientId") or ""),
        "hasSecret": any(g.get(k) for k in _SECRETS),
        "saved": {k: bool(g.get(k)) for k in _SECRETS},
    }


def save_gcp_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    g = dict((saved or {}).get("gcp") or {})
    if "enabled" in body:
        g["enabled"] = bool(body.get("enabled"))
    for k in ("projectId", "authMode", "clientId"):
        if k in body and isinstance(body[k], str):
            g[k] = body[k].strip()
    if g.get("authMode") not in ("oauth", "service_account", "access_token"):
        g["authMode"] = "oauth"
    for sk in ("clientSecret", "refreshToken", "serviceAccountJson", "accessToken"):
        val = str(body.get(sk) or "").strip()
        if val:
            g[sk] = val
    saved["gcp"] = g
    _TOKEN_CACHE.clear()
    return get_gcp_public_config(saved)


def _http_json(url: str, *, method: str = "GET", headers: dict[str, str] | None = None, body: bytes | None = None, timeout: float = 12.0) -> dict[str, Any]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        try:  # Google's own sentence, without the JSON around it
            j = json.loads(detail)
            detail = j["error"]["message"] if isinstance(j.get("error"), dict) else j.get("error_description") or detail
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
        detail = str(detail)[:260]
        raise RuntimeError(f"GCP HTTP {exc.code}: {detail}") from exc


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _mint_sa_jwt_token(sa_json_str: str) -> tuple[str, float]:
    sa = json.loads(sa_json_str)
    client_email = sa.get("client_email")
    private_key = sa.get("private_key")
    token_uri = str(sa.get("token_uri") or "https://oauth2.googleapis.com/token").strip()
    parsed_tu = urllib.parse.urlparse(token_uri)
    if parsed_tu.scheme != "https" or parsed_tu.hostname not in ("oauth2.googleapis.com", "www.googleapis.com", "accounts.google.com"):
        raise ValueError(f"Untrusted GCP token_uri host: {parsed_tu.hostname}")
    if not client_email or not private_key:
        raise ValueError("Service Account JSON missing client_email or private_key")
    openssl = shutil.which("openssl")
    if not openssl:
        raise RuntimeError("Service Account RS256 signing requires openssl in PATH; use OAuth2 Refresh Token mode instead.")
    now = int(time.time())
    hdr = _b64u(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    clm = _b64u(json.dumps({
        "iss": client_email,
        "scope": "https://www.googleapis.com/auth/cloud-platform.read-only",
        "aud": token_uri,
        "iat": now,
        "exp": now + 3600,
    }, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{hdr}.{clm}".encode("ascii")
    import os
    fd, key_path = tempfile.mkstemp(suffix=".pem")
    try:
        try:
            os.chmod(key_path, 0o600)
        except OSError:
            pass
        with os.fdopen(fd, "w", encoding="utf-8") as kf:
            kf.write(private_key)
        proc = subprocess.run(
            [openssl, "dgst", "-sha256", "-sign", key_path],
            input=signing_input,
            capture_output=True,
            check=True,
            timeout=10,
        )
        sig = _b64u(proc.stdout)
    finally:
        try:
            os.unlink(key_path)
        except OSError:
            pass
    assertion = f"{hdr}.{clm}.{sig}"
    form = urllib.parse.urlencode({
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
        "assertion": assertion,
    }).encode("utf-8")
    res = _http_json(token_uri, method="POST", headers={"Content-Type": "application/x-www-form-urlencoded"}, body=form)
    tok = str(res.get("access_token") or "")
    if not tok:
        raise RuntimeError("GCP token endpoint did not return access_token")
    return tok, time.time() + int(res.get("expires_in") or 3300) - 120


def _get_access_token(cfg: dict[str, Any]) -> str:
    mode = cfg.get("authMode") or "oauth"
    cache_key = hashlib.sha256(json.dumps([mode, *(str(cfg.get(k) or "") for k in ("projectId", "clientId", *_SECRETS))]).encode("utf-8")).hexdigest()
    cached = _TOKEN_CACHE.get(cache_key)
    if cached and time.time() < cached[1]:
        return cached[0]

    if mode == "access_token":
        tok = str(cfg.get("accessToken") or "").strip()
        if not tok:
            raise KeyedError("gcpErrCreds", "Fill in the sign-in details of the chosen method.")
        return tok

    if mode == "service_account":
        sa_raw = str(cfg.get("serviceAccountJson") or "").strip()
        if not sa_raw:
            raise KeyedError("gcpErrCreds", "Fill in the sign-in details of the chosen method.")
        tok, exp = _mint_sa_jwt_token(sa_raw)
        _TOKEN_CACHE[cache_key] = (tok, exp)
        return tok

    # Default: OAuth2 Refresh Token
    cid = str(cfg.get("clientId") or "").strip()
    csec = str(cfg.get("clientSecret") or "").strip()
    rtok = str(cfg.get("refreshToken") or "").strip()
    if not cid or not csec or not rtok:
        raise KeyedError("gcpErrCreds", "Fill in the sign-in details of the chosen method.")
    form = urllib.parse.urlencode({
        "grant_type": "refresh_token",
        "client_id": cid,
        "client_secret": csec,
        "refresh_token": rtok,
    }).encode("utf-8")
    res = _http_json(
        "https://oauth2.googleapis.com/token",
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        body=form,
    )
    tok = str(res.get("access_token") or "")
    if not tok:
        raise RuntimeError("Google OAuth2 did not return an access_token")
    _TOKEN_CACHE[cache_key] = (tok, time.time() + int(res.get("expires_in") or 3300) - 120)
    return tok


def _local_lan_nets(topology: dict[str, Any], cloud_ips: set[str]) -> list[ipaddress.IPv4Network]:
    """The networks of the map: the ones in its settings, and a /24 around other private addresses. A cloud machine that
    was put on the map is not a local network."""
    meta = (topology or {}).get("meta") or {}
    nets: list[ipaddress.IPv4Network] = []
    for raw in [x.get("cidr") if isinstance(x, dict) else x for x in (meta.get("networks") or [])] + [meta.get("subnet")]:
        try:
            nets.append(ipaddress.IPv4Network(str(raw or "").strip(), strict=False))
        except ValueError:
            continue
    for n in (topology or {}).get("nodes") or []:
        for ip_s in node_ips(n):
            try:
                net = ipaddress.IPv4Network(f"{ip_s}/24", strict=False)
            except ValueError:
                continue
            if ip_s not in cloud_ips and net.is_private and not any(net.subnet_of(x) for x in nets):
                nets.append(net)
    return nets


def _pages(url: str, hdrs: dict[str, str]) -> list[dict[str, Any]]:
    """Every page of a list, up to ten."""
    out, token = [], ""
    for _ in range(10):
        page = _http_json(url + (f"?pageToken={urllib.parse.quote(token, safe='')}" if token else ""), headers=hdrs)
        out.append(page)
        token = str(page.get("nextPageToken") or "")
        if not token:
            break
    return out


def _last(value: Any) -> str:
    return str(value or "").rsplit("/", 1)[-1]


def fetch_gcp_overview(saved: dict[str, Any], topology: dict[str, Any], override: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = dict((saved or {}).get("gcp") or {})
    if override:
        for k in ("projectId", "authMode", "clientId", *_SECRETS):
            if override.get(k):
                cfg[k] = str(override[k]).strip()
    enabled = bool(cfg.get("enabled", False)) if override is None else True
    proj = str(cfg.get("projectId") or "").strip()
    if not enabled:
        return {"ok": True, "enabled": False, "configured": False}
    if not proj:
        raise KeyedError("gcpErrProject", "Enter the Google Cloud project ID.")

    hdrs = {"Authorization": f"Bearer {_get_access_token(cfg)}", "Accept": "application/json"}
    q = urllib.parse.quote(proj, safe="")
    console = "https://console.cloud.google.com"
    problems: list[dict[str, str]] = []

    def scoped(kind: str, label: str) -> list[tuple[str, dict[str, Any]]]:
        """(region or zone, item) of an aggregated Compute Engine list. What cannot be read is told, not shown as empty."""
        try:
            return [(place, item) for page in _pages(f"https://compute.googleapis.com/compute/v1/projects/{q}/aggregated/{kind}", hdrs)
                    for place, part in (page.get("items") or {}).items() for item in part.get(kind) or []]
        except Exception as exc:
            problems.append({"what": label, "error": str(exc)})
            return []

    subnets = scoped("subnetworks", "VPC")
    tunnels = scoped("vpnTunnels", "VPN")
    machines = scoped("instances", "VM")
    try:
        clusters = _http_json(f"https://container.googleapis.com/v1/projects/{q}/locations/-/clusters", headers=hdrs).get("clusters") or []
    except Exception as exc:
        clusters = []
        problems.append({"what": "GKE", "error": str(exc)})
    if len(problems) == 4:
        raise RuntimeError(problems[0]["error"])

    vms = []
    for place, inst in machines:
        zone, nic = _last(inst.get("zone") or place), (inst.get("networkInterfaces") or [{}])[0]
        vms.append({
            "name": inst.get("name"),
            "status": inst.get("status") or "UNKNOWN",
            "zone": zone,
            "machineType": _last(inst.get("machineType")),
            "privateIp": str(nic.get("networkIP") or ""),
            "publicIp": str(((nic.get("accessConfigs") or [{}])[0]).get("natIP") or ""),
            "consoleUrl": f"{console}/compute/instancesDetail/zones/{urllib.parse.quote(zone)}/instances/{urllib.parse.quote(str(inst.get('name') or ''))}?project={q}",
        })
    vms.sort(key=lambda v: (v["status"] != "RUNNING", str(v["name"])))

    local = _local_lan_nets(topology, {ip for v in vms for ip in (v["privateIp"], v["publicIp"]) if ip})
    vpcs, overlaps = [], []
    for place, sn in subnets:
        cidrs = [str(c) for c in (sn.get("ipCidrRange"), *(r.get("ipCidrRange") for r in sn.get("secondaryIpRanges") or [])) if c]
        hit = False
        for cidr in cidrs:  # the secondary ranges are those of GKE pods and services
            try:
                gn = ipaddress.IPv4Network(cidr, strict=False)
            except ValueError:
                continue
            clash = next((ln for ln in local if gn.overlaps(ln)), None)
            if clash:
                hit = True
                overlaps.append({"name": str(sn.get("name") or ""), "cidr": cidr, "local": str(clash)})
        vpcs.append({
            "name": sn.get("name"),
            "network": _last(sn.get("network")),
            "region": _last(sn.get("region") or place),
            "cidr": cidrs[0] if cidrs else "",
            "overlap": hit,
            "consoleUrl": f"{console}/networking/networks/list?project={q}",
        })
    vpns = [{
        "name": vt.get("name"),
        "status": vt.get("status") or "UNKNOWN",
        "peerIp": vt.get("peerIp") or "",
        "region": _last(vt.get("region") or place),
        "consoleUrl": f"{console}/hybrid/vpn/list?project={q}",
    } for place, vt in tunnels]
    gke = [{
        "name": cl.get("name"),
        "location": cl.get("location") or "",
        "status": cl.get("status") or "UNKNOWN",
        "nodeCount": int(cl.get("currentNodeCount") or 0),
        "version": cl.get("currentMasterVersion") or "",
        "endpoint": cl.get("endpoint") or "",
        "consoleUrl": f"{console}/kubernetes/list/overview?project={q}",
    } for cl in clusters]
    return {
        "ok": True,
        "enabled": True,
        "configured": True,
        "projectId": proj,
        "subnets": vpcs[:40],
        "overlaps": overlaps[:10],
        "vpnTunnels": vpns[:20],
        "vms": vms[:40],
        "gkeClusters": gke[:20],
        "counts": {"subnets": len(vpcs), "vpnTunnels": len(vpns), "vms": len(vms), "gkeClusters": len(gke)},
        "problems": problems,
    }


# ── Routes (/api/v37/gcp: Google Cloud config, overview, test) ──

def _route_gcp_config_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_gcp_public_config(req.settings())})


def _route_gcp_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_gcp_config(cur, body))})


def _route_gcp_overview(req: Any) -> None:
    try:
        saved = req.settings()
        req.send(200, _overview.get(saved.get("gcp"), lambda: fetch_gcp_overview(saved, req.topology())))
    except Exception as exc:
        # the card shows the error in place, so this answers 200 as it always did
        told = exc.refusal() if isinstance(exc, KeyedError) else {"error": str(exc)}
        req.send(200, {**told, "ok": False, "enabled": True, "configured": True})


def _route_gcp_test(req: Any) -> None:
    body = req.body(allow_empty=True)
    cur = req.settings()
    req.send(200, fetch_gcp_overview(cur, req.topology(), body))


ROUTES = [
    ("GET",  "/api/v37/gcp/config",    _route_gcp_config_get,   None),
    ("GET",  "/api/v37/gcp/overview",  _route_gcp_overview,     None),
    ("POST", "/api/v37/gcp/config",    _route_gcp_config_post,  None),
    ("POST", "/api/v37/gcp/test",      _route_gcp_test,         None),
]
