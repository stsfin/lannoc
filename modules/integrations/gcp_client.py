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

from lannoc_common import node_ips

_TOKEN_CACHE: dict[str, tuple[str, float]] = {}


def get_gcp_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    g = (saved or {}).get("gcp") or {}
    return {
        "enabled": bool(g.get("enabled", False)),
        "projectId": str(g.get("projectId") or ""),
        "authMode": str(g.get("authMode") or "oauth"),  # oauth | service_account | access_token
        "clientId": str(g.get("clientId") or ""),
        "hasSecret": bool(g.get("clientSecret") or g.get("refreshToken") or g.get("serviceAccountJson") or g.get("accessToken")),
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
        detail = exc.read().decode("utf-8", errors="replace")[:260]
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
    cache_key = f"{mode}:{cfg.get('projectId')}:{cfg.get('clientId')}"
    cached = _TOKEN_CACHE.get(cache_key)
    if cached and time.time() < cached[1]:
        return cached[0]

    if mode == "access_token":
        tok = str(cfg.get("accessToken") or "").strip()
        if not tok:
            raise ValueError("GCP Access Token is required")
        return tok

    if mode == "service_account":
        sa_raw = str(cfg.get("serviceAccountJson") or "").strip()
        if not sa_raw:
            raise ValueError("GCP Service Account JSON is required")
        tok, exp = _mint_sa_jwt_token(sa_raw)
        _TOKEN_CACHE[cache_key] = (tok, exp)
        return tok

    # Default: OAuth2 Refresh Token
    cid = str(cfg.get("clientId") or "").strip()
    csec = str(cfg.get("clientSecret") or "").strip()
    rtok = str(cfg.get("refreshToken") or "").strip()
    if not cid or not csec or not rtok:
        raise ValueError("GCP OAuth Client ID, Client Secret, and Refresh Token are required")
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


def _local_lan_nets(topology: dict[str, Any]) -> list[ipaddress.IPv4Network]:
    nets: list[ipaddress.IPv4Network] = []
    seen: set[str] = set()
    for n in (topology or {}).get("nodes") or []:
        for ip_s in node_ips(n):
            try:
                net = ipaddress.IPv4Network(f"{ip_s}/24", strict=False)
            except ValueError:
                continue
            if str(net) not in seen and net.is_private:
                seen.add(str(net))
                nets.append(net)
    return nets


def fetch_gcp_overview(saved: dict[str, Any], topology: dict[str, Any], override: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = dict((saved or {}).get("gcp") or {})
    if override:
        for k in ("projectId", "authMode", "clientId", "clientSecret", "refreshToken", "serviceAccountJson", "accessToken"):
            if override.get(k):
                cfg[k] = str(override[k]).strip()
    enabled = bool(cfg.get("enabled", False)) if not override else True
    proj = str(cfg.get("projectId") or "").strip()
    if not enabled:
        return {"ok": True, "enabled": False, "configured": False}
    if not proj:
        return {"ok": True, "enabled": True, "configured": False, "error": "GCP Project ID is required"}

    tok = _get_access_token(cfg)
    hdrs = {"Authorization": f"Bearer {tok}", "Accept": "application/json"}
    local_nets = _local_lan_nets(topology)

    vpcs: list[dict[str, Any]] = []
    overlaps: list[str] = []
    vpns: list[dict[str, Any]] = []
    vms: list[dict[str, Any]] = []
    gke: list[dict[str, Any]] = []

    # 1. Subnets (aggregated)
    try:
        sub_res = _http_json(f"https://compute.googleapis.com/compute/v1/projects/{urllib.parse.quote(proj)}/aggregated/subnetworks", headers=hdrs)
        for region_key, scoped in (sub_res.get("items") or {}).items():
            for sn in scoped.get("subnetworks") or []:
                cidr = str(sn.get("ipCidrRange") or "")
                overlap = False
                if cidr:
                    try:
                        gn = ipaddress.IPv4Network(cidr, strict=False)
                        for ln in local_nets:
                            if gn.overlaps(ln):
                                overlap = True
                                overlaps.append(f"{sn.get('name')} ({cidr}) overlaps local {ln}")
                                break
                    except Exception:
                        pass
                vpcs.append({
                    "name": sn.get("name"),
                    "network": str(sn.get("network") or "").rsplit("/", 1)[-1],
                    "region": str(sn.get("region") or region_key).rsplit("/", 1)[-1],
                    "cidr": cidr,
                    "overlap": overlap,
                    "consoleUrl": f"https://console.cloud.google.com/networking/networks/list?project={urllib.parse.quote(proj)}",
                })
    except Exception:
        pass

    # 2. Cloud VPN Tunnels (aggregated)
    try:
        vpn_res = _http_json(f"https://compute.googleapis.com/compute/v1/projects/{urllib.parse.quote(proj)}/aggregated/vpnTunnels", headers=hdrs)
        for region_key, scoped in (vpn_res.get("items") or {}).items():
            for vt in scoped.get("vpnTunnels") or []:
                vpns.append({
                    "name": vt.get("name"),
                    "status": vt.get("status") or "UNKNOWN",
                    "peerIp": vt.get("peerIp") or "",
                    "region": str(vt.get("region") or region_key).rsplit("/", 1)[-1],
                    "consoleUrl": f"https://console.cloud.google.com/hybrid/vpn/list?project={urllib.parse.quote(proj)}",
                })
    except Exception:
        pass

    # 3. Compute Engine VMs (aggregated)
    try:
        vm_res = _http_json(f"https://compute.googleapis.com/compute/v1/projects/{urllib.parse.quote(proj)}/aggregated/instances", headers=hdrs)
        for zone_key, scoped in (vm_res.get("items") or {}).items():
            for inst in scoped.get("instances") or []:
                zone = str(inst.get("zone") or zone_key).rsplit("/", 1)[-1]
                nics = inst.get("networkInterfaces") or []
                priv_ip = nics[0].get("networkIP", "") if nics else ""
                pub_ip = ""
                if nics and nics[0].get("accessConfigs"):
                    pub_ip = nics[0]["accessConfigs"][0].get("natIP", "") or ""
                vms.append({
                    "name": inst.get("name"),
                    "status": inst.get("status") or "UNKNOWN",
                    "zone": zone,
                    "machineType": str(inst.get("machineType") or "").rsplit("/", 1)[-1],
                    "privateIp": priv_ip,
                    "publicIp": pub_ip,
                    "consoleUrl": f"https://console.cloud.google.com/compute/instancesDetail/zones/{urllib.parse.quote(zone)}/instances/{urllib.parse.quote(str(inst.get('name') or ''))}?project={urllib.parse.quote(proj)}",
                })
    except Exception:
        pass

    # 4. GKE Clusters
    try:
        gke_res = _http_json(f"https://container.googleapis.com/v1/projects/{urllib.parse.quote(proj)}/locations/-/clusters", headers=hdrs)
        for cl in gke_res.get("clusters") or []:
            gke.append({
                "name": cl.get("name"),
                "location": cl.get("location") or "",
                "status": cl.get("status") or "UNKNOWN",
                "nodeCount": int(cl.get("currentNodeCount") or 0),
                "version": cl.get("currentMasterVersion") or "",
                "endpoint": cl.get("endpoint") or "",
                "consoleUrl": f"https://console.cloud.google.com/kubernetes/list/overview?project={urllib.parse.quote(proj)}",
            })
    except Exception:
        pass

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
        req.send(200, fetch_gcp_overview(saved, req.topology()))
    except Exception as exc:
        # the card shows the error in place, so this answers 200 as it always did
        req.send(200, {"ok": False, "enabled": True, "configured": True, "error": str(exc)})


def _route_gcp_test(req: Any) -> None:
    body = req.body(allow_empty=True)
    cur = req.settings()
    req.send(200, fetch_gcp_overview(cur, req.topology(), body if isinstance(body, dict) else None))


ROUTES = [
    ("GET",  "/api/v37/gcp/config",    _route_gcp_config_get,   None),
    ("GET",  "/api/v37/gcp/overview",  _route_gcp_overview,     None),
    ("POST", "/api/v37/gcp/config",    _route_gcp_config_post,  None),
    ("POST", "/api/v37/gcp/test",      _route_gcp_test,         None),
]
