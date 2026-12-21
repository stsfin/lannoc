"""Z9 Control Center Operations: cloud (AWS / Cloudflare), public IP monitor, smart-plug power cycling, VPN mesh, OIDC, digests, TOTP, Docker/Proxmox quick actions, remote site agents, alert routing, IPAM, LLDP/CDP, status page, config diff, routing tunnels, health advisor, maintenance windows, reports.
"""
from __future__ import annotations

import base64
import calendar
import concurrent.futures
import csv
import datetime
import hashlib
import hmac
import html
import http.client
import io
import ipaddress
import json
import pathlib
import platform
import re
import secrets
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from pathlib import Path
from typing import Any
import lannoc_config_backup as _cfgstore


# ============================================================================
# Z9 Control Center v3.3.0 — Cloud & Hybrid (AWS SigV4 + Cloudflare Tunnels/DNS),
#   Public IP/ASN Change Monitor, and Smart Plug Power-Cycle Automation.
#   Zero external runtime dependencies (Python 3.12 stdlib only).
# ============================================================================


def _ssl_ctx(verify: bool = True) -> ssl.SSLContext:
    if verify:
        return ssl.create_default_context()
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _http_req(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = 10.0,
    verify_ssl: bool = True,
) -> tuple[int, str]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    ctx = _ssl_ctx(verify_ssl) if url.startswith("https://") else None
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return int(resp.status), resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:260]
        raise RuntimeError(f"HTTP {e.code}: {detail}") from e


# ── 1. AWS Signature V4 (EC2 / VPC / Site-to-Site VPN — Zero boto3) ─────────

def _sigv4_sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _aws_ec2_query(access_key: str, secret_key: str, region: str, action: str) -> ET.Element:
    reg = (region or "eu-north-1").strip()
    host = f"ec2.{reg}.amazonaws.com"
    now = datetime.datetime.now(datetime.timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")

    params = [("Action", action), ("Version", "2016-11-15")]
    canonical_qs = urllib.parse.urlencode(params)
    payload_hash = hashlib.sha256(b"").hexdigest()
    canonical_hdrs = f"host:{host}\nx-amz-date:{amz_date}\n"
    signed_hdrs = "host;x-amz-date"
    canonical_req = f"GET\n/\n{canonical_qs}\n{canonical_hdrs}\n{signed_hdrs}\n{payload_hash}"
    cred_scope = f"{date_stamp}/{reg}/ec2/aws4_request"
    str_to_sign = f"AWS4-HMAC-SHA256\n{amz_date}\n{cred_scope}\n{hashlib.sha256(canonical_req.encode('utf-8')).hexdigest()}"

    k_date = _sigv4_sign(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _sigv4_sign(k_date, reg)
    k_service = _sigv4_sign(k_region, "ec2")
    k_signing = _sigv4_sign(k_service, "aws4_request")
    sig = hmac.new(k_signing, str_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    auth = f"AWS4-HMAC-SHA256 Credential={access_key}/{cred_scope}, SignedHeaders={signed_hdrs}, Signature={sig}"
    _, xml_text = _http_req(
        f"https://{host}/?{canonical_qs}",
        headers={"x-amz-date": amz_date, "Authorization": auth},
        timeout=12.0,
    )
    return ET.fromstring(xml_text)


def _strip_ns(el: ET.Element, tag: str) -> str:
    for ch in el:
        if ch.tag.endswith("}" + tag) or ch.tag == tag:
            return (ch.text or "").strip()
    return ""


def _iter_tag(root: ET.Element, tag: str):
    for el in root.iter():
        if el.tag.endswith("}" + tag) or el.tag == tag:
            yield el


def fetch_aws_overview(cfg: dict[str, Any], local_cidrs: list[str] | None = None) -> dict[str, Any]:
    if not cfg.get("enabled"):
        return {"enabled": False, "configured": False}
    ak = str(cfg.get("accessKey") or "").strip()
    sk = str(cfg.get("secretKey") or "").strip()
    reg = str(cfg.get("region") or "eu-north-1").strip()
    if not ak or not sk:
        return {"enabled": True, "configured": False, "error": "AWS Access Key ID and Secret Access Key are required"}

    local_nets = []
    for c in (local_cidrs or []):
        try:
            n = ipaddress.ip_network(str(c).strip(), strict=False)
            if isinstance(n, ipaddress.IPv4Network):
                local_nets.append(n)
        except Exception:
            pass

    vpcs: list[dict[str, Any]] = []
    vpns: list[dict[str, Any]] = []
    ec2s: list[dict[str, Any]] = []
    errors: list[str] = []

    try:
        r = _aws_ec2_query(ak, sk, reg, "DescribeVpcs")
        for item in _iter_tag(r, "item"):
            vid = _strip_ns(item, "vpcId")
            cidr = _strip_ns(item, "cidrBlock")
            if not vid:
                continue
            ov = []
            try:
                net = ipaddress.ip_network(cidr, strict=False)
                for ln in local_nets:
                    if isinstance(net, ipaddress.IPv4Network) and net.overlaps(ln):
                        ov.append(f"{cidr} ↔ {ln}")
            except Exception:
                pass
            vpcs.append({
                "id": vid,
                "cidr": cidr,
                "state": _strip_ns(item, "state"),
                "overlaps": ov,
                "consoleUrl": f"https://{reg}.console.aws.amazon.com/vpc/home?region={reg}#VpcDetails:VpcId={vid}",
            })
    except Exception as e:
        errors.append(f"VPCs: {e}")

    try:
        r = _aws_ec2_query(ak, sk, reg, "DescribeVpnConnections")
        for item in _iter_tag(r, "item"):
            vpn_id = _strip_ns(item, "vpnConnectionId")
            if not vpn_id:
                continue
            vpns.append({
                "id": vpn_id,
                "state": _strip_ns(item, "state"),
                "type": _strip_ns(item, "type") or "ipsec.1",
                "consoleUrl": f"https://{reg}.console.aws.amazon.com/vpc/home?region={reg}#VpnConnectionDetails:VpnConnectionId={vpn_id}",
            })
    except Exception as e:
        errors.append(f"VPNs: {e}")

    try:
        r = _aws_ec2_query(ak, sk, reg, "DescribeInstances")
        for item in _iter_tag(r, "item"):
            iid = _strip_ns(item, "instanceId")
            if not iid:
                continue
            st_el = next((c for c in item if c.tag.endswith("instanceState")), None)
            state = _strip_ns(st_el, "name") if st_el is not None else ""
            ec2s.append({
                "id": iid,
                "type": _strip_ns(item, "instanceType"),
                "state": state,
                "running": state.lower() == "running",
                "privateIp": _strip_ns(item, "privateIpAddress"),
                "publicIp": _strip_ns(item, "ipAddress"),
                "consoleUrl": f"https://{reg}.console.aws.amazon.com/ec2/home?region={reg}#InstanceDetails:instanceId={iid}",
            })
    except Exception as e:
        errors.append(f"EC2: {e}")

    return {
        "ok": True,
        "enabled": True,
        "configured": True,
        "region": reg,
        "vpcs": vpcs[:20],
        "vpns": vpns[:20],
        "ec2s": ec2s[:25],
        "summary": {
            "vpcs": len(vpcs),
            "vpns": len(vpns),
            "vpnsUp": sum(1 for v in vpns if v["state"].lower() == "available"),
            "ec2s": len(ec2s),
            "ec2Running": sum(1 for e in ec2s if e["running"]),
            "overlaps": sum(len(v["overlaps"]) for v in vpcs),
        },
        "errors": errors,
        "fetchedAt": int(time.time()),
    }


# ── 2. Cloudflare Tunnels (Zero Trust) & DNS Zones ──────────────────────────

def fetch_cloudflare_overview(cfg: dict[str, Any]) -> dict[str, Any]:
    if not cfg.get("enabled"):
        return {"enabled": False, "configured": False}
    token = str(cfg.get("apiToken") or "").strip()
    acct = str(cfg.get("accountId") or "").strip()
    if not token:
        return {"enabled": True, "configured": False, "error": "Cloudflare API Token is required"}

    hdrs = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    tunnels: list[dict[str, Any]] = []
    zones: list[dict[str, Any]] = []
    errors: list[str] = []

    if acct:
        try:
            _, raw = _http_req(f"https://api.cloudflare.com/client/v4/accounts/{urllib.parse.quote(acct)}/cfd_tunnel?is_deleted=false", headers=hdrs)
            j = json.loads(raw)
            for tun in (j.get("result") or []):
                conns = tun.get("connections") or []
                tunnels.append({
                    "id": tun.get("id") or "",
                    "name": tun.get("name") or "",
                    "status": tun.get("status") or "unknown",
                    "healthy": str(tun.get("status") or "").lower() == "healthy",
                    "connectors": len(conns),
                    "dashUrl": f"https://one.dash.cloudflare.com/{acct}/networks/tunnels",
                })
        except Exception as e:
            errors.append(f"Tunnels: {e}")

    try:
        _, raw = _http_req("https://api.cloudflare.com/client/v4/zones?per_page=25", headers=hdrs)
        j = json.loads(raw)
        for z in (j.get("result") or []):
            zones.append({
                "id": z.get("id") or "",
                "name": z.get("name") or "",
                "status": z.get("status") or "",
                "plan": (z.get("plan") or {}).get("name") or "",
                "dashUrl": f"https://dash.cloudflare.com/{acct or '_'}/{z.get('name') or ''}",
            })
    except Exception as e:
        errors.append(f"Zones: {e}")

    return {
        "ok": True,
        "enabled": True,
        "configured": True,
        "tunnels": tunnels[:20],
        "zones": zones[:25],
        "summary": {
            "tunnels": len(tunnels),
            "tunnelsHealthy": sum(1 for t in tunnels if t["healthy"]),
            "zones": len(zones),
        },
        "errors": errors,
        "fetchedAt": int(time.time()),
    }


def get_cloud_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    aws = (saved or {}).get("aws") or {}
    cf = (saved or {}).get("cloudflare") or {}
    return {
        "aws": {
            "enabled": bool(aws.get("enabled", False)),
            "region": str(aws.get("region") or "eu-north-1"),
            "accessKey": str(aws.get("accessKey") or ""),
            "hasSecret": bool(aws.get("secretKey")),
        },
        "cloudflare": {
            "enabled": bool(cf.get("enabled", False)),
            "accountId": str(cf.get("accountId") or ""),
            "hasToken": bool(cf.get("apiToken")),
        },
    }


def save_cloud_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    if isinstance(body.get("aws"), dict):
        a_in = body["aws"]
        a_cur = dict(saved.get("aws") or {})
        if "enabled" in a_in:
            a_cur["enabled"] = bool(a_in["enabled"])
        if "region" in a_in:
            a_cur["region"] = str(a_in["region"] or "eu-north-1").strip()[:40]
        if "accessKey" in a_in:
            a_cur["accessKey"] = str(a_in["accessKey"] or "").strip()[:80]
        if a_in.get("secretKey"):
            a_cur["secretKey"] = str(a_in["secretKey"]).strip()
        saved["aws"] = a_cur
    if isinstance(body.get("cloudflare"), dict):
        c_in = body["cloudflare"]
        c_cur = dict(saved.get("cloudflare") or {})
        if "enabled" in c_in:
            c_cur["enabled"] = bool(c_in["enabled"])
        if "accountId" in c_in:
            c_cur["accountId"] = str(c_in["accountId"] or "").strip()[:80]
        if c_in.get("apiToken"):
            c_cur["apiToken"] = str(c_in["apiToken"]).strip()
        saved["cloudflare"] = c_cur
    return get_cloud_public_config(saved)


# ── 3. Public IPv4 / IPv6, ASN & ISP Change Monitor ─────────────────────────

def check_public_ip(data_dir: Path) -> dict[str, Any]:
    hist_path = data_dir / "public-ip-history.json"
    ipv4 = ""
    ipv6 = ""
    asn = ""
    org = ""
    country = ""
    city = ""
    rdns = ""

    try:
        _, raw = _http_req("https://ipinfo.io/json", timeout=6.0)
        j = json.loads(raw)
        ipv4 = str(j.get("ip") or "")
        org = str(j.get("org") or "")
        if org.startswith("AS"):
            asn = org.split(" ", 1)[0]
        country = str(j.get("country") or "")
        city = str(j.get("city") or "")
    except Exception:
        try:
            _, raw = _http_req("https://api.ipify.org?format=json", timeout=5.0)
            ipv4 = str(json.loads(raw).get("ip") or "")
        except Exception:
            pass

    try:
        _, raw6 = _http_req("https://api6.ipify.org?format=json", timeout=4.0)
        cand6 = str(json.loads(raw6).get("ip") or "")
        if ":" in cand6:
            ipv6 = cand6
    except Exception:
        pass

    if ipv4:
        try:
            rdns = socket.gethostbyaddr(ipv4)[0]
        except Exception:
            rdns = ""

    history: list[dict[str, Any]] = []
    try:
        if hist_path.exists():
            history = json.loads(hist_path.read_text(encoding="utf-8"))
            if not isinstance(history, list):
                history = []
    except Exception:
        history = []

    changed = False
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if ipv4 and (not history or history[0].get("ipv4") != ipv4 or history[0].get("ipv6") != ipv6):
        changed = bool(history)
        history.insert(0, {"ts": now_iso, "ipv4": ipv4, "ipv6": ipv6, "org": org, "rdns": rdns})
        history = history[:40]
        try:
            hist_path.write_text(json.dumps(history, indent=2), encoding="utf-8")
        except Exception:
            pass

    return {
        "ok": bool(ipv4 or ipv6),
        "ipv4": ipv4,
        "ipv6": ipv6,
        "asn": asn,
        "org": org,
        "location": ", ".join(x for x in (city, country) if x),
        "rdns": rdns,
        "changed": changed,
        "history": history[:15],
        "checkedAt": now_iso,
    }


# ── 4. Smart Plug Power-Cycle Automation (Shelly / Home Assistant) ──────────

def power_cycle_plug(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    kind = str(body.get("kind") or "shelly").strip().lower()
    target = str(body.get("target") or "").strip()
    delay = max(2, min(30, int(body.get("delaySec") or 5)))
    if not target:
        raise ValueError("Smart plug IP or Home Assistant entity_id is required")

    if kind == "shelly":
        # Try Shelly Gen2 RPC first, then Gen1 REST relay timer
        try:
            _, raw = _http_req(
                f"http://{target}/rpc/Switch.Set?id=0&on=false&toggle_after={delay}",
                timeout=6.0,
            )
            return {"ok": True, "kind": "shelly-gen2", "target": target, "delaySec": delay, "reply": raw[:160]}
        except Exception:
            _, raw = _http_req(f"http://{target}/relay/0?turn=off&timer={delay}", timeout=6.0)
            return {"ok": True, "kind": "shelly-gen1", "target": target, "delaySec": delay, "reply": raw[:160]}

    if kind == "ha":
        ha = (saved or {}).get("homeAssistant") or {}
        ha_url = str(ha.get("url") or "").rstrip("/")
        ha_tok = str(ha.get("token") or "").strip()
        if not ha_url or not ha_tok:
            raise ValueError("Home Assistant URL & Long-Lived Access Token must be configured in Settings → Smart Home")
        hdrs = {"Authorization": f"Bearer {ha_tok}", "Content-Type": "application/json"}
        payload = json.dumps({"entity_id": target}).encode("utf-8")
        _http_req(f"{ha_url}/api/services/switch/turn_off", method="POST", headers=hdrs, body=payload, timeout=6.0, verify_ssl=False)
        time.sleep(min(delay, 10))
        _http_req(f"{ha_url}/api/services/switch/turn_on", method="POST", headers=hdrs, body=payload, timeout=6.0, verify_ssl=False)
        return {"ok": True, "kind": "home-assistant", "target": target, "delaySec": min(delay, 10)}

    raise ValueError(f"Unsupported smart plug kind: {kind}")


# ============================================================================
# Z9 Control Center v3.5.0 — Tailscale / Headscale / NetBird Live VPN Mesh,
#   OIDC / SSO Discovery & PKCE Helper, and Speedtest / Fiber / Audit Digest.
#   Zero external runtime dependencies (Python 3.12 stdlib only).
# ============================================================================


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = 10.0,
    verify_ssl: bool = True,
) -> dict[str, Any]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    ctx = _ssl_ctx(verify_ssl) if url.startswith("https://") else None
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:240]
        raise RuntimeError(f"HTTP {e.code}: {detail}") from e


# ── 1. OIDC / SSO (Authentik / Authelia / Keycloak / Microsoft Entra ID) ────

_OIDC_STATES: dict[str, dict[str, Any]] = {}


def get_oidc_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    o = (saved or {}).get("oidc") or {}
    return {
        "enabled": bool(o.get("enabled", False)),
        "providerPreset": str(o.get("providerPreset") or "custom"),
        "issuerUrl": str(o.get("issuerUrl") or ""),
        "clientId": str(o.get("clientId") or ""),
        "hasSecret": bool(o.get("clientSecret")),
        "scopes": str(o.get("scopes") or ""),
        "allowedDomain": str(o.get("allowedDomain") or ""),
        "adminEmails": str(o.get("adminEmails") or ""),
        "engineerEmails": str(o.get("engineerEmails") or ""),
        "adminGroup": str(o.get("adminGroup") or ""),
        "engineerGroup": str(o.get("engineerGroup") or ""),
        "operatorGroup": str(o.get("operatorGroup") or ""),
    }


def save_oidc_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    o = dict((saved or {}).get("oidc") or {})
    for k in (
        "providerPreset", "issuerUrl", "clientId", "scopes",
        "allowedDomain", "adminEmails", "engineerEmails",
        "adminGroup", "engineerGroup", "operatorGroup",
    ):
        if k in body:
            o[k] = str(body.get(k) or "").strip()
    if "enabled" in body:
        o["enabled"] = bool(body.get("enabled"))
    if body.get("clientSecret"):
        o["clientSecret"] = str(body.get("clientSecret")).strip()
    saved["oidc"] = o
    return get_oidc_public_config(saved)


def build_oidc_authorize_url(saved: dict[str, Any], redirect_uri: str, step_up_user: str = "", step_up_group: str = "", step_up_ticket: str = "") -> str:
    """Sign-in URL. With step_up_user it is a re-authentication for a sensitive action: the provider must
    ask for the credentials again (prompt=login, max_age=0), and the callback only accepts the same user."""
    o = (saved or {}).get("oidc") or {}
    if not o.get("enabled"):
        raise ValueError("OIDC / SSO is disabled")
    issuer = str(o.get("issuerUrl") or "").rstrip("/")
    cid = str(o.get("clientId") or "").strip()
    if not issuer or not cid:
        raise ValueError("OIDC Issuer URL and Client ID are required")

    disc = _http_json(f"{issuer}/.well-known/openid-configuration", verify_ssl=False)
    auth_ep = disc.get("authorization_endpoint")
    token_ep = disc.get("token_endpoint")
    userinfo_ep = disc.get("userinfo_endpoint")
    if not auth_ep or not token_ep:
        raise RuntimeError("OIDC discovery document missing authorization_endpoint or token_endpoint")

    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    _OIDC_STATES[state] = {
        "verifier": verifier,
        "redirectUri": redirect_uri,
        "tokenEndpoint": token_ep,
        "userinfoEndpoint": userinfo_ep,
        "createdAt": time.time(),
    }
    if step_up_user:
        _OIDC_STATES[state]["stepUpUser"] = step_up_user
        _OIDC_STATES[state]["stepUpGroup"] = step_up_group or "ugrp_admins"
        _OIDC_STATES[state]["stepUpTicket"] = step_up_ticket
    # Prune stale states > 15m
    now = time.time()
    for k in [k for k, v in _OIDC_STATES.items() if now - v["createdAt"] > 900]:
        _OIDC_STATES.pop(k, None)

    params = {
        "response_type": "code",
        "client_id": cid,
        "redirect_uri": redirect_uri,
        "scope": str(o.get("scopes") or ("openid profile email" if "accounts.google.com" in issuer else "openid profile email groups")),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if step_up_user:
        params["prompt"] = "login"
        params["max_age"] = "0"
        params["login_hint"] = step_up_user
    allowed_dom = str(o.get("allowedDomain") or "").strip().lstrip("@").lower()
    if allowed_dom and "accounts.google.com" in issuer:
        params["hd"] = allowed_dom
    qs = urllib.parse.urlencode(params)
    return f"{auth_ep}{'&' if '?' in auth_ep else '?'}{qs}"


def complete_oidc_callback(saved: dict[str, Any], code: str, state: str) -> dict[str, Any]:
    st = _OIDC_STATES.pop(state, None)
    if not st:
        raise ValueError("Invalid or expired OIDC state")
    o = (saved or {}).get("oidc") or {}
    form = {
        "grant_type": "authorization_code",
        "client_id": str(o.get("clientId") or ""),
        "code": code,
        "redirect_uri": st["redirectUri"],
        "code_verifier": st["verifier"],
    }
    if o.get("clientSecret"):
        form["client_secret"] = str(o["clientSecret"])

    tok_res = _http_json(
        st["tokenEndpoint"],
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
        body=urllib.parse.urlencode(form).encode("utf-8"),
        verify_ssl=False,
    )
    claims: dict[str, Any] = {}
    id_tok = str(tok_res.get("id_token") or "")
    if id_tok.count(".") >= 2:
        try:
            b64 = id_tok.split(".")[1]
            b64 += "=" * (-len(b64) % 4)
            claims = json.loads(base64.urlsafe_b64decode(b64).decode("utf-8"))
        except Exception:
            claims = {}

    access_tok = str(tok_res.get("access_token") or "")
    if access_tok and st.get("userinfoEndpoint"):
        try:
            ui = _http_json(
                st["userinfoEndpoint"],
                headers={"Authorization": f"Bearer {access_tok}", "Accept": "application/json"},
                verify_ssl=False,
            )
            claims.update(ui)
        except Exception:
            pass

    username = str(
        claims.get("preferred_username")
        or claims.get("email")
        or claims.get("sub")
        or ""
    ).strip()
    if not username:
        raise RuntimeError("OIDC provider did not return preferred_username or email")
    email = str(claims.get("email") or "").strip().lower()
    allowed_dom = str(o.get("allowedDomain") or "").strip().lstrip("@").lower()
    if allowed_dom:
        hd = str(claims.get("hd") or "").strip().lower()
        email_dom = email.split("@", 1)[1] if "@" in email else ""
        if hd != allowed_dom and email_dom != allowed_dom:
            raise ValueError(f"Email domain is not allowed (required: @{allowed_dom})")

    display_name = str(claims.get("name") or username).strip()
    raw_groups = claims.get("groups") or claims.get("roles") or []
    if isinstance(raw_groups, str):
        raw_groups = [raw_groups]
    idp_groups = {str(g).strip() for g in raw_groups}
    admin_emails = {e.strip().lower() for e in str(o.get("adminEmails") or "").split(",") if e.strip()}
    eng_emails = {e.strip().lower() for e in str(o.get("engineerEmails") or "").split(",") if e.strip()}

    mapped_group = "Viewers"
    if (email and email in admin_emails) or str(o.get("adminGroup") or "Administrators") in idp_groups:
        mapped_group = "Administrators"
    elif (email and email in eng_emails) or str(o.get("engineerGroup") or "Network Engineers") in idp_groups:
        mapped_group = "Network Engineers"
    elif str(o.get("operatorGroup") or "Operators") in idp_groups:
        mapped_group = "Operators"

    out = {"username": username, "displayName": display_name, "groupName": mapped_group}
    if st.get("stepUpUser"):
        out["stepUpUser"] = st["stepUpUser"]
        out["stepUpGroup"] = st.get("stepUpGroup") or "ugrp_admins"
        out["stepUpTicket"] = st.get("stepUpTicket") or ""
        out["stepUpStartedAt"] = st["createdAt"]
        try:
            out["authTime"] = float(claims.get("auth_time")) if claims.get("auth_time") is not None else None
        except (TypeError, ValueError):
            out["authTime"] = None
    return out


# ── 2. Tailscale / Headscale / NetBird Live VPN Mesh ────────────────────────

def get_vpn_mesh_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    v = (saved or {}).get("vpnMesh") or {}
    return {
        "enabled": bool(v.get("enabled", False)),
        "provider": str(v.get("provider") or "tailscale"),  # tailscale | headscale | netbird
        "baseUrl": str(v.get("baseUrl") or ""),
        "tailnet": str(v.get("tailnet") or "-"),
        "hasToken": bool(v.get("apiToken")),
    }


def save_vpn_mesh_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    v = dict((saved or {}).get("vpnMesh") or {})
    if "enabled" in body:
        v["enabled"] = bool(body.get("enabled"))
    if "provider" in body:
        p = str(body.get("provider") or "tailscale").strip().lower()
        v["provider"] = p if p in ("tailscale", "headscale", "netbird") else "tailscale"
    if "baseUrl" in body:
        v["baseUrl"] = str(body.get("baseUrl") or "").strip().rstrip("/")
    if "tailnet" in body:
        v["tailnet"] = str(body.get("tailnet") or "-").strip() or "-"
    if body.get("apiToken"):
        v["apiToken"] = str(body.get("apiToken")).strip()
    saved["vpnMesh"] = v
    return get_vpn_mesh_public_config(saved)


def fetch_vpn_mesh_peers(saved: dict[str, Any]) -> dict[str, Any]:
    v = (saved or {}).get("vpnMesh") or {}
    if not v.get("enabled"):
        return {"enabled": False, "configured": False}
    tok = str(v.get("apiToken") or "").strip()
    prov = str(v.get("provider") or "tailscale").lower()
    if not tok:
        return {"enabled": True, "configured": False, "error": "VPN Mesh API token is required"}

    peers: list[dict[str, Any]] = []
    if prov == "tailscale":
        tn = urllib.parse.quote(str(v.get("tailnet") or "-"))
        data = _http_json(
            f"https://api.tailscale.com/api/v2/tailnet/{tn}/devices",
            headers={"Authorization": f"Bearer {tok}", "Accept": "application/json"},
        )
        for d in (data.get("devices") or []):
            ips = d.get("addresses") or []
            last_seen = str(d.get("lastSeen") or "")
            peers.append({
                "id": str(d.get("id") or ""),
                "name": str(d.get("hostname") or d.get("name") or ""),
                "ip": str(ips[0]) if ips else "",
                "os": str(d.get("os") or ""),
                "online": bool(d.get("connectedToControl", False)),
                "exitNode": bool(d.get("isExitNode") or d.get("advertisedRoutes")),
                "expires": str(d.get("expires") or "")[:10],
                "lastSeen": last_seen[:19],
            })
    elif prov == "headscale":
        base = str(v.get("baseUrl") or "").rstrip("/")
        if not base:
            raise ValueError("Headscale Base URL is required")
        data = _http_json(
            f"{base}/api/v1/node",
            headers={"Authorization": f"Bearer {tok}", "Accept": "application/json"},
            verify_ssl=False,
        )
        for d in (data.get("nodes") or data.get("machines") or []):
            ips = d.get("ipAddresses") or []
            peers.append({
                "id": str(d.get("id") or ""),
                "name": str(d.get("givenName") or d.get("name") or ""),
                "ip": str(ips[0]) if ips else "",
                "os": "",
                "online": bool(d.get("online", False)),
                "exitNode": False,
                "expires": str(d.get("expiry") or "")[:10],
                "lastSeen": str(d.get("lastSeen") or "")[:19],
            })
    elif prov == "netbird":
        base = (str(v.get("baseUrl") or "").rstrip("/")) or "https://api.netbird.io"
        req = urllib.request.Request(
            f"{base}/api/peers",
            headers={"Authorization": f"Token {tok}", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10.0, context=_ssl_ctx(False)) as resp:
            arr = json.loads(resp.read().decode("utf-8", errors="replace"))
        if isinstance(arr, list):
            for d in arr:
                peers.append({
                    "id": str(d.get("id") or ""),
                    "name": str(d.get("name") or d.get("hostname") or ""),
                    "ip": str(d.get("ip") or ""),
                    "os": str(d.get("os") or ""),
                    "online": bool(d.get("connected", False)),
                    "exitNode": False,
                    "expires": "",
                    "lastSeen": str(d.get("last_seen") or "")[:19],
                })

    return {
        "ok": True,
        "enabled": True,
        "configured": True,
        "provider": prov,
        "peers": peers[:80],
        "onlineCount": sum(1 for p in peers if p["online"]),
        "total": len(peers),
        "fetchedAt": int(time.time()),
    }


# ── 3. Digest Preview (Speedtest + Fiber ONT Optical + Audit Log) ───────────

def build_v35_digest_summary(saved: dict[str, Any], topo: dict[str, Any]) -> dict[str, Any]:
    meta = (topo or {}).get("meta") or {}
    speed_hist = meta.get("speedtestHistory") or []
    latest_speed = speed_hist[-1] if isinstance(speed_hist, list) and speed_hist else None

    fiber_summary = None
    if (saved.get("fiberOnt") or {}).get("enabled"):
        try:
            from fiber_ont_client import fetch_fiber_overview
            fiber_summary = fetch_fiber_overview(saved)
        except Exception:
            fiber_summary = None

    audit_rows = []
    if (saved.get("businessMode") or {}).get("enabled"):
        try:
            from business_mode import list_sessions_and_audit
            audit_rows = (list_sessions_and_audit(saved).get("audit") or [])[:10]
        except Exception:
            audit_rows = []

    return {
        "ok": True,
        "latestSpeedtest": latest_speed,
        "speedtestCount": len(speed_hist) if isinstance(speed_hist, list) else 0,
        "fiberOnt": fiber_summary,
        "recentAudit": audit_rows,
        "generatedAt": int(time.time()),
    }


# ============================================================================
# Z9 Control Center v3.7.0 — Zero-Dependency TOTP 2FA (RFC 6238) &
#   Docker / Proxmox VE Quick-Actions (Start / Stop / Restart).
#   Pure Python 3.12 stdlib only.
# ============================================================================


# ── 1. Zero-Dependency RFC 6238 TOTP 2FA ────────────────────────────────────

def generate_totp_secret(num_bytes: int = 20) -> str:
    return base64.b32encode(secrets.token_bytes(num_bytes)).decode("ascii").rstrip("=")


def _totp_at(secret: str, counter: int, digits: int = 6) -> str:
    norm = secret.strip().replace(" ", "").upper()
    norm += "=" * (-len(norm) % 8)
    key = base64.b32decode(norm, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(code_int % (10 ** digits)).zfill(digits)


def verify_totp(secret: str, code: str, window: int = 1, period: int = 30) -> bool:
    clean = "".join(ch for ch in str(code or "") if ch.isdigit())
    if len(clean) != 6 or not secret:
        return False
    now_step = int(time.time() // period)
    for delta in range(-window, window + 1):
        try:
            if hmac.compare_digest(_totp_at(secret, now_step + delta), clean):
                return True
        except Exception:
            return False
    return False


def build_otpauth_uri(username: str, secret: str, issuer: str = "Z9 Control Center") -> str:
    label = urllib.parse.quote(f"{issuer}:{username}")
    q_iss = urllib.parse.quote(issuer)
    return f"otpauth://totp/{label}?secret={secret}&issuer={q_iss}&algorithm=SHA1&digits=6&period=30"


def _totp_store(saved: dict[str, Any]) -> dict[str, dict[str, Any]]:
    bm = saved.setdefault("businessMode", {})
    if not isinstance(bm, dict):
        bm = {}
        saved["businessMode"] = bm
    st = bm.setdefault("totpUsers", {})
    if not isinstance(st, dict):
        st = {}
        bm["totpUsers"] = st
    return st


def get_user_totp_status(saved: dict[str, Any], username: str) -> dict[str, Any]:
    u = str(username or "").strip().lower()
    rec = _totp_store(saved).get(u) or {}
    return {"username": username, "enabled": bool(rec.get("enabled", False)), "hasPending": bool(rec.get("pendingSecret"))}


def is_user_totp_enabled(saved: dict[str, Any], username: str) -> bool:
    u = str(username or "").strip().lower()
    rec = ((saved or {}).get("businessMode") or {}).get("totpUsers", {}).get(u) or {}
    return bool(rec.get("enabled") and rec.get("secret"))


def verify_user_totp_login(saved: dict[str, Any], username: str, code: str) -> bool:
    u = str(username or "").strip().lower()
    rec = ((saved or {}).get("businessMode") or {}).get("totpUsers", {}).get(u) or {}
    if not rec.get("enabled") or not rec.get("secret"):
        return True
    return verify_totp(str(rec["secret"]), code)


def setup_user_totp(saved: dict[str, Any], username: str) -> dict[str, Any]:
    u = str(username or "").strip().lower()
    if not u:
        raise ValueError("Username is required for TOTP setup")
    secret = generate_totp_secret()
    store = _totp_store(saved)
    rec = dict(store.get(u) or {})
    rec["pendingSecret"] = secret
    store[u] = rec
    uri = build_otpauth_uri(username, secret)
    return {"ok": True, "username": username, "secret": secret, "otpauthUri": uri}


def enable_user_totp(saved: dict[str, Any], username: str, code: str) -> dict[str, Any]:
    u = str(username or "").strip().lower()
    store = _totp_store(saved)
    rec = dict(store.get(u) or {})
    secret = str(rec.get("pendingSecret") or rec.get("secret") or "")
    if not secret:
        raise ValueError("Run TOTP setup first")
    if not verify_totp(secret, code):
        raise ValueError("Invalid 6-digit TOTP verification code")
    rec["secret"] = secret
    rec["enabled"] = True
    rec.pop("pendingSecret", None)
    store[u] = rec
    return {"ok": True, "enabled": True, "username": username}


def disable_user_totp(saved: dict[str, Any], username: str) -> dict[str, Any]:
    u = str(username or "").strip().lower()
    store = _totp_store(saved)
    store.pop(u, None)
    return {"ok": True, "enabled": False, "username": username}


# ── 2. Docker & Proxmox VE Quick-Actions ────────────────────────────────────

class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, sock_path: str, timeout: float = 12.0):
        super().__init__("localhost", timeout=timeout)
        self._sock_path = sock_path

    def connect(self) -> None:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect(self._sock_path)
        self.sock = s


def run_docker_quick_action(
    container_id: str,
    action: str,
    host: str = "",
    port: int = 2375,
    sock_path: str = "/var/run/docker.sock",
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    if act not in ("start", "stop", "restart"):
        raise ValueError("Action must be start, stop, or restart")
    cid = urllib.parse.quote(str(container_id or "").strip(), safe="")
    if not cid:
        raise ValueError("Container ID or name is required")
    path = f"/containers/{cid}/{act}"
    if host and host not in ("unix", "local", "localhost-sock"):
        conn: http.client.HTTPConnection = http.client.HTTPConnection(host, int(port or 2375), timeout=15)
    else:
        if not hasattr(socket, "AF_UNIX"):
            raise RuntimeError("Local Docker Unix socket is not available on Windows; specify Docker TCP host:2375.")
        conn = _UnixHTTPConnection(sock_path, timeout=15)
    try:
        conn.request("POST", path, headers={"Host": "docker"})
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", errors="replace")
        if resp.status not in (200, 204, 304):
            raise RuntimeError(f"Docker HTTP {resp.status}: {body[:200]}")
        return {"ok": True, "target": "docker", "container": container_id, "action": act, "status": resp.status}
    finally:
        conn.close()


def run_proxmox_quick_action(
    saved: dict[str, Any],
    node: str,
    vmtype: str,
    vmid: str | int,
    action: str,
    override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    if act not in ("start", "stop", "reboot", "shutdown"):
        raise ValueError("Action must be start, stop, shutdown, or reboot")
    vt = str(vmtype or "qemu").strip().lower()
    if vt not in ("qemu", "lxc"):
        raise ValueError("vmtype must be qemu or lxc")
    pve = dict((saved or {}).get("proxmox") or {})
    if override:
        pve.update({k: v for k, v in override.items() if v})
    host = str(pve.get("host") or "").strip()
    port = int(pve.get("port") or 8006)
    tok_id = str(pve.get("tokenId") or "").strip()
    tok_sec = str(pve.get("tokenSecret") or "").strip()
    if not host or not tok_id or not tok_sec:
        raise ValueError("Proxmox VE host and API Token (tokenId + tokenSecret) must be configured")
    url = f"https://{host}:{port}/api2/json/nodes/{urllib.parse.quote(str(node))}/{vt}/{urllib.parse.quote(str(vmid))}/status/{act}"
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(
        url,
        data=b"",
        method="POST",
        headers={
            "Authorization": f"PVEAPIToken={tok_id}={tok_sec}",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            j = json.loads(raw) if raw.strip() else {}
            return {"ok": True, "target": "proxmox", "node": node, "vmtype": vt, "vmid": vmid, "action": act, "upid": j.get("data")}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:220]
        raise RuntimeError(f"Proxmox HTTP {exc.code}: {detail}") from exc


# ============================================================================
# Z9 Control Center v3.8.0 — Remote Site Agent Receiver, Alert Routing + Quiet Hours
#   (Slack / Microsoft Teams / Ntfy / Gotify), IPAM Pro (Utilization, Next Free IP,
#   NetBox CSV Export/Import), Continuous Ping & Jitter Matrix, and Network Change Feed.
#   Zero external runtime dependencies (Python 3.12 stdlib only).
# ============================================================================


# ── 1. Remote Site Agent Receiver & Script Generator ─────────────────────────

_AGENTS_LOCK = threading.Lock()
_AGENTS_STATE: dict[str, dict[str, Any]] = {}


def generate_agent_script(server_url: str, site_name: str = "Branch-Office") -> str:
    srv = (server_url or "http://your-lannoc-host:8765").rstrip("/")
    site = site_name or "Branch-Office"
    srv_lit = json.dumps(srv)
    site_lit = json.dumps(site)
    srv_doc = srv.replace('"""', "").replace("\n", "").replace("\r", "")
    site_doc = site.replace('"""', "").replace("\n", "").replace("\r", "")
    return f'''#!/usr/bin/env python3
"""
Z9 Control Center Lightweight Remote Site Agent (Zero Dependencies — Python 3.8+)
Run on any remote Raspberry Pi, branch Linux box, or cloud VM behind NAT:
  LANNOC_URL="{srv_doc}" LANNOC_API_KEY="lm_..." LANNOC_SITE="{site_doc}" python3 lannoc-agent.py
"""
import json, os, platform, re, socket, ssl, subprocess, time, urllib.request

SERVER = os.environ.get("LANNOC_URL", {srv_lit}).rstrip("/")
API_KEY = os.environ.get("LANNOC_API_KEY", "")
SITE = os.environ.get("LANNOC_SITE", {site_lit})
INTERVAL = max(15, int(os.environ.get("LANNOC_INTERVAL", "60")))

def read_arp():
    hosts = []
    try:
        out = subprocess.check_output(["ip", "neigh"], text=True, timeout=5)
        for ln in out.splitlines():
            m = re.match(r"^(\\d+\\.\\d+\\.\\d+\\.\\d+)\\s+dev\\s+\\S+\\s+lladdr\\s+([0-9a-f:]+)\\s+(\\S+)", ln, re.I)
            if m and m.group(3).upper() not in ("FAILED", "INCOMPLETE"):
                hosts.append({{"ip": m.group(1), "mac": m.group(2).upper(), "online": True}})
    except Exception:
        pass
    return hosts

def host_metrics():
    load1 = os.getloadavg()[0] if hasattr(os, "getloadavg") else 0.0
    return {{"hostname": socket.gethostname(), "os": platform.platform()[:60], "load1": round(load1, 2)}}

def push_once():
    payload = json.dumps({{
        "site": SITE,
        "agent": host_metrics(),
        "hosts": read_arp(),
        "ts": time.time(),
    }}).encode("utf-8")
    req = urllib.request.Request(
        f"{{SERVER}}/api/v38/agent/report",
        data=payload,
        headers={{"Content-Type": "application/json", "X-Api-Key": API_KEY}},
        method="POST",
    )
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with urllib.request.urlopen(req, timeout=15, context=ctx if SERVER.startswith("https://") else None) as r:
        print(f"[lannoc-agent] pushed site={{SITE}} -> HTTP {{r.status}}")

if __name__ == "__main__":
    if not API_KEY:
        print("Set LANNOC_API_KEY (create a Static API Key in Z9 Control Center Settings -> Security)")
    while True:
        try:
            push_once()
        except Exception as exc:
            print("[lannoc-agent] error:", exc)
        time.sleep(INTERVAL)
'''


def ingest_agent_report(body: dict[str, Any], topology: dict[str, Any], ip_addr: str = "") -> dict[str, Any]:
    site = str(body.get("site") or "").strip()[:48]
    id_site = site or "Remote Site"  # ids and keys stay as they were for existing maps
    agent = body.get("agent") if isinstance(body.get("agent"), dict) else {}
    hosts = body.get("hosts") if isinstance(body.get("hosts"), list) else []
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    key = f"{id_site}:{agent.get('hostname') or ip_addr}"
    with _AGENTS_LOCK:
        _AGENTS_STATE[key] = {
            "site": site,
            "hostname": str(agent.get("hostname") or "agent"),
            "os": str(agent.get("os") or ""),
            "load1": agent.get("load1"),
            "sourceIp": ip_addr,
            "hostCount": len(hosts),
            "lastSeen": now_iso,
            "lastTs": time.time(),
        }
    nodes = topology.setdefault("nodes", [])
    by_mac = {str(n.get("mac") or "").upper(): n for n in nodes if n.get("mac")}
    by_ip = {str(n.get("ip") or ""): n for n in nodes if n.get("ip")}
    added = 0
    updated = 0
    for h in hosts[:120]:
        if not isinstance(h, dict):
            continue
        hip = str(h.get("ip") or "").strip()
        hmac_s = str(h.get("mac") or "").strip().upper()
        if not hip:
            continue
        existing = (by_mac.get(hmac_s) if hmac_s else None) or by_ip.get(hip)
        if existing:
            existing["online"] = bool(h.get("online", True))
            updated += 1
        else:
            nid = f"agent-{id_site.lower().replace(' ', '-')}-{hip.replace('.', '-')}"
            nodes.append({
                "id": nid,
                "label": str(h.get("hostname") or hip),
                "name": str(h.get("hostname") or hip),
                "ip": hip,
                "ips": [hip],
                "mac": hmac_s,
                "room": site,
                "category": "compute",
                "online": bool(h.get("online", True)),
                "notes": f"Discovered by remote site agent ({id_site})",
                "x": 160 + (len(nodes) % 8) * 140,
                "y": 140 + (len(nodes) // 8) * 90,
            })
            added += 1
    return {"ok": True, "site": site, "added": added, "updated": updated, "reported": len(hosts)}


def list_remote_agents() -> list[dict[str, Any]]:
    now = time.time()
    with _AGENTS_LOCK:
        out = []
        for a in _AGENTS_STATE.values():
            item = dict(a)
            item["online"] = (now - float(a.get("lastTs") or 0)) < 300
            out.append(item)
        return sorted(out, key=lambda x: x.get("lastSeen") or "", reverse=True)


# ── 2. Alert Routing, Quiet Hours & Native Presets (Slack/Teams/Ntfy/Gotify) ─

DEFAULT_ROUTING: dict[str, Any] = {
    "enabled": False,
    "preset": "slack",          # slack | teams | ntfy | gotify | discord | generic
    "url": "",
    "token": "",                # optional Bearer / Gotify X-Gotify-Key / Ntfy token
    "quietEnabled": False,
    "quietStart": "22:00",
    "quietEnd": "07:00",
    "bypassCritical": True,
    "events": {
        "outage": True,
        "unknownMac": True,
        "sslExpiry": True,
        "drift": True,
    },
}


def get_alert_routing_config(saved: dict[str, Any], mask_secret: bool = True) -> dict[str, Any]:
    raw = (saved or {}).get("alertRouting") if isinstance((saved or {}).get("alertRouting"), dict) else {}
    cfg = dict(DEFAULT_ROUTING)
    cfg.update(raw)
    ev = dict(DEFAULT_ROUTING["events"])
    if isinstance(raw.get("events"), dict):
        ev.update(raw["events"])
    cfg["events"] = ev
    cfg["hasToken"] = bool(cfg.get("token"))
    if mask_secret:
        cfg["token"] = ""
    return cfg


def save_alert_routing_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = get_alert_routing_config(saved, mask_secret=False)
    for k in ("preset", "url", "quietStart", "quietEnd"):
        if k in body and isinstance(body[k], str):
            cur[k] = body[k].strip()
    if cur["preset"] not in ("slack", "teams", "ntfy", "gotify", "discord", "generic"):
        cur["preset"] = "slack"
    for bk in ("enabled", "quietEnabled", "bypassCritical"):
        if bk in body:
            cur[bk] = bool(body[bk])
    if isinstance(body.get("events"), dict):
        for ek in ("outage", "unknownMac", "sslExpiry", "drift"):
            if ek in body["events"]:
                cur["events"][ek] = bool(body["events"][ek])
    tok = str(body.get("token") or "").strip()
    if tok:
        cur["token"] = tok
    saved["alertRouting"] = cur
    return get_alert_routing_config(saved, mask_secret=True)


def is_in_quiet_hours(cfg: dict[str, Any], now_dt: datetime.datetime | None = None) -> bool:
    if not cfg.get("quietEnabled"):
        return False
    now = now_dt or datetime.datetime.now()
    try:
        sh, sm = [int(x) for x in str(cfg.get("quietStart") or "22:00").split(":")]
        eh, em = [int(x) for x in str(cfg.get("quietEnd") or "07:00").split(":")]
    except Exception:
        return False
    cur_m = now.hour * 60 + now.minute
    s_m = sh * 60 + sm
    e_m = eh * 60 + em
    if s_m <= e_m:
        return s_m <= cur_m < e_m
    return cur_m >= s_m or cur_m < e_m


def send_routed_alert(saved: dict[str, Any], title: str, message: str, *, severity: str = "info", override: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = get_alert_routing_config(saved, mask_secret=False)
    if override:
        for k in ("preset", "url", "quietEnabled", "quietStart", "quietEnd", "bypassCritical"):
            if k in override and override[k] is not None:
                cfg[k] = override[k]
        if override.get("token"):
            cfg["token"] = str(override["token"]).strip()
    if not override and is_in_quiet_hours(cfg):
        if severity != "critical" or not cfg.get("bypassCritical", True):
            return {"ok": True, "suppressed": True, "reason": "quiet_hours"}

    url = str(cfg.get("url") or "").strip()
    if not url:
        raise ValueError("Webhook / Server URL is required")
    preset = cfg.get("preset") or "slack"
    tok = str(cfg.get("token") or "").strip()
    hdrs: dict[str, str] = {"User-Agent": "LAN-NOC-Alerts/3.8"}

    if preset == "slack":
        data = json.dumps({"text": f"*{title}*\n{message}"}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    elif preset == "teams":
        data = json.dumps({
            "@type": "MessageCard",
            "@context": "https://schema.org/extensions",
            "summary": title,
            "themeColor": "EF4444" if severity == "critical" else "38BDF8",
            "title": title,
            "text": message,
        }).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    elif preset == "ntfy":
        data = message.encode("utf-8")
        hdrs["Title"] = title
        hdrs["Priority"] = "high" if severity == "critical" else "default"
        if tok:
            hdrs["Authorization"] = f"Bearer {tok}"
    elif preset == "gotify":
        data = json.dumps({"title": title, "message": message, "priority": 8 if severity == "critical" else 5}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
        if tok:
            hdrs["X-Gotify-Key"] = tok
    elif preset == "discord":
        data = json.dumps({"content": f"**{title}**\n{message}"}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    else:
        data = json.dumps({"title": title, "message": message, "severity": severity}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
        if tok:
            hdrs["Authorization"] = f"Bearer {tok}"

    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
    ctx = ssl.create_default_context() if url.startswith("https://") else None
    with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
        return {"ok": True, "preset": preset, "status": resp.status}


# ── 3. IPAM Pro (Utilization, Next Free IP, Conflicts & NetBox CSV) ──────────

def _node_ips(n: dict[str, Any]) -> list[str]:
    ips = [str(x).strip() for x in (n.get("ips") or []) if x]
    prim = str(n.get("ip") or "").strip()
    if prim and prim not in ips:
        ips.insert(0, prim)
    return ips


def _configured_networks(topology: dict[str, Any]) -> list[Any]:
    meta = (topology or {}).get("meta") or {}
    out: list[Any] = []
    for raw in [x.get("cidr") if isinstance(x, dict) else x for x in (meta.get("networks") or [])] + [meta.get("subnet")]:
        try:
            net = ipaddress.ip_network(str(raw or "").strip(), strict=False)
        except ValueError:
            continue
        if net.version == 4 and net.prefixlen >= 8 and net not in out:
            out.append(net)
    return out


def _dhcp_pool(topology: dict[str, Any]) -> tuple[int, int] | None:
    pool = (((topology or {}).get("meta") or {}).get("router") or {}).get("dhcpPool")
    if not isinstance(pool, dict):
        return None
    try:
        lo, hi = ipaddress.IPv4Address(str(pool.get("start")).strip()), ipaddress.IPv4Address(str(pool.get("end")).strip())
        return int(min(lo, hi)), int(max(lo, hi))
    except ValueError:
        return None


def build_ipam_pro_summary(topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    nets = _configured_networks(topology)
    pool = _dhcp_pool(topology)
    subnets: dict[str, dict[str, Any]] = {}
    ip_to_online_nodes: dict[str, list[tuple[str, str, str]]] = {}
    mac_to_nodes: dict[str, dict[str, str]] = {}

    def net_for(addr: ipaddress.IPv4Address) -> Any:
        best = None
        for net in nets:
            if addr in net and (best is None or net.prefixlen > best.prefixlen):
                best = net
        # not in a configured network: assume a /24 (as before)
        return best or ipaddress.IPv4Network(f"{addr}/24", strict=False)

    for n in nodes:
        nid = str(n.get("id") or "")
        lbl = str(n.get("label") or n.get("name") or nid or "?")
        raw_mac = str(n.get("mac") or "").strip().upper()
        single_macs = [m.strip() for m in re.split(r"[/,\s]+", raw_mac) if re.match(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$", m.strip())]
        ips = _node_ips(n)
        primary_ip = ips[0] if ips else ""
        if primary_ip:
            try:
                ipaddress.IPv4Address(primary_ip)
                if n.get("online") or n.get("dhcpStatic"):
                    ip_to_online_nodes.setdefault(primary_ip, []).append((nid or lbl, lbl, single_macs[0] if single_macs else ""))
            except ValueError:
                pass
            for sm in single_macs:
                mac_to_nodes.setdefault(sm, {})[nid or lbl] = primary_ip
        for ip_s in ips:
            try:
                addr = ipaddress.IPv4Address(ip_s)
            except ValueError:
                continue
            net = net_for(addr)
            s = subnets.setdefault(str(net), {"net": net, "used": set(), "online": 0, "static": 0})
            s["used"].add(int(addr))
            if n.get("online"):
                s["online"] += 1
            if n.get("dhcpStatic"):
                s["static"] += 1

    conflicts = []
    for ip, entries in ip_to_online_nodes.items():
        ids = list(dict.fromkeys(e[0] for e in entries))
        macs = {e[2] for e in entries}
        # Two or more devices on one IP is a conflict unless every record carries the same MAC (one device
        # listed twice). It used to be hidden whenever only one of the two had a MAC.
        if len(ids) > 1 and not (len(macs) == 1 and "" not in macs):
            conflicts.append({"ip": ip, "devices": list(dict.fromkeys(e[1] for e in entries))})

    mac_flaps = [
        {"mac": m, "ips": sorted(set(node_ips.values()))}
        for m, node_ips in mac_to_nodes.items()
        if len(node_ips) > 1 and len(set(node_ips.values())) > 1
    ]

    for net in nets:  # configured but still empty networks are worth listing too
        subnets.setdefault(str(net), {"net": net, "used": set(), "online": 0, "static": 0})

    subnet_list = []
    for cidr, info in sorted(subnets.items(), key=lambda kv: (int(kv[1]["net"].network_address), kv[1]["net"].prefixlen)):
        net = info["net"]
        if net.prefixlen >= 31:
            first, last = int(net.network_address), int(net.broadcast_address)
        else:
            first, last = int(net.network_address) + 1, int(net.broadcast_address) - 1
        size = max(0, last - first + 1)
        used = {u for u in info["used"] if first <= u <= last}
        next_free = None
        for v in range(first, last + 1):
            if v in used or (pool and pool[0] <= v <= pool[1]):
                continue  # skip addresses in use and the DHCP pool (the router hands those out)
            if net.prefixlen < 31 and v == first:
                continue  # usually the gateway
            next_free = str(ipaddress.IPv4Address(v))
            break
        subnet_list.append({
            "cidr": cidr,
            "size": size,
            "used": len(used),
            "free": max(0, size - len(used)),
            "pct": round((len(used) / size) * 100.0, 1) if size else 0.0,
            "online": info["online"],
            "static": info["static"],
            "nextFreeIp": next_free,
        })

    return {
        "ok": True,
        "subnets": subnet_list,
        "conflicts": conflicts[:20],
        "macFlaps": mac_flaps[:20],
    }


def export_netbox_csv(topology: dict[str, Any]) -> str:
    """NetBox IP-address import columns. Role / tenant were filled with our category and room, which NetBox rejects
    (its IP roles are loopback, vip, ...); every address got /24; only the first IPv4 was exported."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["address", "status", "dns_name", "description"])
    nets = _configured_networks(topology)
    for n in (topology or {}).get("nodes") or []:
        name = str(n.get("label") or n.get("name") or "")
        desc = str(n.get("notes") or n.get("vendor") or "")
        for ip_s in _node_ips(n):
            try:
                addr = ipaddress.ip_address(ip_s)
            except ValueError:
                continue
            if addr.version == 4:
                plen = max((nt.prefixlen for nt in nets if addr in nt), default=24)
            else:
                plen = 64
            w.writerow([f"{addr}/{plen}", "active", name, desc])
    return buf.getvalue()


def import_netbox_csv(csv_text: str, topology: dict[str, Any]) -> dict[str, Any]:
    reader = csv.DictReader(io.StringIO(csv_text or ""))
    # NetBox and spreadsheets differ in header case and spacing ("Address", "DNS name"): normalise them
    norm = lambda k: re.sub(r"[^a-z0-9]", "", str(k or "").lower())
    nodes = topology.setdefault("nodes", [])
    # Nodes keep their addresses in "ips"; matching on "ip" only turned every row into a duplicate node.
    by_ip: dict[str, dict[str, Any]] = {}
    for n in nodes:
        for ip_s in _node_ips(n):
            by_ip.setdefault(ip_s, n)
    added = updated = skipped = 0
    seen_address_column = False
    for raw_row in reader:
        row = {norm(k): (v or "").strip() for k, v in raw_row.items() if k}
        raw_addr = row.get("address") or row.get("ipaddress") or row.get("ip") or ""
        if raw_addr:
            seen_address_column = True
        ip_s = raw_addr.split("/", 1)[0].strip()
        try:
            ip_s = str(ipaddress.ip_address(ip_s))
        except ValueError:
            skipped += 1
            continue
        name = row.get("dnsname") or row.get("name") or row.get("hostname") or ip_s
        desc = row.get("description") or row.get("notes") or ""
        if ip_s in by_ip:
            node = by_ip[ip_s]
            changed = False
            if desc and not node.get("notes"):
                node["notes"] = desc
                changed = True
            if name and name != ip_s and not node.get("label"):
                node["label"] = name
                changed = True
            updated += 1 if changed else 0
        else:
            nodes.append({
                "id": f"csv-{re.sub(r'[^0-9a-fA-F]', '-', ip_s)}",
                "label": name,
                "name": name,
                "ips": [ip_s],
                "room": row.get("room") or row.get("site") or "Imported",
                "category": "unknown",
                # the CSV's status says nothing about whether the device is reachable now
                "notes": desc,
                "x": 140 + (len(nodes) % 8) * 140,
                "y": 120 + (len(nodes) // 8) * 90,
            })
            by_ip[ip_s] = nodes[-1]
            added += 1
    if not seen_address_column and (added + updated) == 0:
        return {"ok": False, "error": "No address column found: the CSV needs an 'address' (or 'ip') column.", "added": 0, "updated": 0}
    return {"ok": True, "added": added, "updated": updated, "skipped": skipped}


# ── 4. Continuous Ping & Jitter Matrix ───────────────────────────────────────

_PING_HISTORY: dict[str, list[float | None]] = {}


def _probe_target(ip_s: str, timeout: float = 1.5) -> float | None:
    is_win = platform.system().lower().startswith("win")
    cmd = ["ping", "-n", "1", "-w", str(int(timeout * 1000)), ip_s] if is_win else ["ping", "-c", "1", "-W", str(max(1, int(timeout))), ip_s]
    try:
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 1.0)
        if proc.returncode == 0:
            m = re.search(r"time[=<]\s*([\d.]+)\s*ms", proc.stdout, re.I)
            return round(float(m.group(1)), 1) if m else round((time.perf_counter() - t0) * 1000.0, 1)
    except Exception:
        pass
    # TCP fallback on 443/80/53
    for port in (443, 80, 53):
        try:
            t0 = time.perf_counter()
            with socket.create_connection((ip_s, port), timeout=timeout):
                return round((time.perf_counter() - t0) * 1000.0, 1)
        except Exception:
            continue
    return None


def run_ping_matrix(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    custom = ((saved or {}).get("pingMatrix") or {}).get("targets") or []
    targets: list[tuple[str, str]] = []
    seen: set[str] = set()
    for t_item in custom:
        if isinstance(t_item, dict) and t_item.get("ip"):
            ip_s = str(t_item["ip"]).strip()
            if ip_s not in seen:
                seen.add(ip_s)
                targets.append((str(t_item.get("label") or ip_s), ip_s))
    # Auto-seed from critical/router/switch nodes + 1.1.1.1 & 8.8.8.8
    for n in (topology or {}).get("nodes") or []:
        if len(targets) >= 10:
            break
        if n.get("critical") or n.get("category") in ("router", "modem", "switch"):
            ip_s = str(n.get("ip") or ((n.get("ips") or [""])[0])).strip()
            if ip_s and ip_s not in seen:
                seen.add(ip_s)
                targets.append((str(n.get("label") or n.get("name") or ip_s), ip_s))
    for lbl, ip_s in (("Cloudflare DNS", "1.1.1.1"), ("Google DNS", "8.8.8.8")):
        if ip_s not in seen and len(targets) < 12:
            seen.add(ip_s)
            targets.append((lbl, ip_s))

    rows = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, max(1, len(targets)))) as ex:
        futs = {ex.submit(_probe_target, ip_s): (lbl, ip_s) for lbl, ip_s in targets}
        for fut in concurrent.futures.as_completed(futs):
            lbl, ip_s = futs[fut]
            ms = fut.result()
            hist = _PING_HISTORY.setdefault(ip_s, [])
            hist.append(ms)
            if len(hist) > 12:
                del hist[:-12]
            ok_vals = [v for v in hist if v is not None]
            loss_pct = round(100.0 * (len(hist) - len(ok_vals)) / max(1, len(hist)), 1)
            avg_ms = round(sum(ok_vals) / len(ok_vals), 1) if ok_vals else None
            jitter = round(sum(abs(ok_vals[i] - ok_vals[i - 1]) for i in range(1, len(ok_vals))) / max(1, len(ok_vals) - 1), 1) if len(ok_vals) >= 2 else 0.0
            rows.append({
                "label": lbl,
                "ip": ip_s,
                "ms": ms,
                "avgMs": avg_ms,
                "jitterMs": jitter,
                "lossPct": loss_pct,
                "history": list(hist),
            })
    rows.sort(key=lambda r: (r["ms"] is None, r["label"].lower()))
    return {"ok": True, "targets": rows, "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S")}


# ── 5. Visual Network Change Feed ("What Changed?") ──────────────────────────

def build_network_change_feed(data_dir: pathlib.Path, days: int = 30, query: str = "") -> dict[str, Any]:
    cutoff = time.time() - max(1, int(days or 30)) * 86400
    q = str(query or "").strip().lower()
    events: list[dict[str, Any]] = []

    # 1. topology-changes.json / history.json
    for fname in ("topology-changes.json", "history.json"):
        p = data_dir / fname
        if not p.is_file():
            continue
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        items = raw if isinstance(raw, list) else (raw.get("events") or raw.get("changes") or [])
        for it in items:
            if not isinstance(it, dict):
                continue
            ts_val = it.get("ts") or it.get("timestamp") or ""
            ts_num = float(ts_val) if isinstance(ts_val, (int, float)) else 0.0
            if ts_num and ts_num < cutoff:
                continue
            msg = str(it.get("message") or it.get("summary") or it.get("detail") or it.get("event") or "").strip()
            kind = str(it.get("type") or it.get("kind") or it.get("action") or "change").strip()
            node_id = str(it.get("nodeId") or it.get("id") or "").strip()
            label = str(it.get("label") or it.get("device") or it.get("name") or "").strip()
            if not msg and not label:
                continue
            hay = f"{kind} {label} {msg}".lower()
            if q and q not in hay:
                continue
            ts_str = (
                datetime.datetime.fromtimestamp(ts_num, tz=datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
                if ts_num else str(ts_val)[:19]
            )
            events.append({
                "ts": ts_str,
                "kind": kind,
                "nodeId": node_id,
                "label": label,
                "message": msg or kind,
            })

    events.sort(key=lambda e: e.get("ts") or "", reverse=True)
    return {"ok": True, "total": len(events), "events": events[:200]}


# ============================================================================
# Z9 Control Center v3.9.0 — LLDP/CDP Auto-Wiring, Standalone /status Page + Uptime Kuma Sync,
#   Oxidized-Lite Config Diff Viewer, BGP/OSPF & Multi-Cloud Tunnel Overlay,
#   and Interactive Patch-Panel & QR Cable Label Matrix.
#   Zero external runtime dependencies (Python 3.12 stdlib only).
# ============================================================================


# ── 1. LLDP / CDP Neighbor Auto-Wiring ───────────────────────────────────────

def discover_lldp_cdp_links(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    """Probe SNMP LLDP-MIB / CISCO-CDP-MIB on switches/routers and infer missing physical links."""
    nodes = (topology or {}).get("nodes") or []
    links = (topology or {}).get("links") or []
    existing_pairs = set()
    for lk in links:
        a, b = str(lk.get("from") or lk.get("source") or ""), str(lk.get("to") or lk.get("target") or "")
        if a and b:
            existing_pairs.add(tuple(sorted((a, b))))

    by_name: dict[str, dict[str, Any]] = {}
    by_ip: dict[str, dict[str, Any]] = {}
    by_mac: dict[str, dict[str, Any]] = {}
    for n in nodes:
        for nm in (n.get("label"), n.get("name"), n.get("hostname"), n.get("id")):
            if nm:
                by_name[str(nm).strip().lower()] = n
        for ip_s in ([n.get("ip")] + list(n.get("ips") or [])):
            if ip_s:
                by_ip[str(ip_s).strip()] = n
        if n.get("mac"):
            by_mac[str(n["mac"]).strip().upper()] = n

    community = str(((saved or {}).get("snmp") or {}).get("community") or "public")
    discovered: list[dict[str, Any]] = []
    probed = 0

    try:
        from snmp_client import snmp_walk  # optional zero-dep stdlib module in repo
    except Exception:
        snmp_walk = None

    # 1a. Active SNMP LLDP-MIB walk on switches/routers
    if snmp_walk:
        infra = [n for n in nodes if n.get("category") in ("switch", "router", "ap", "unmanaged_switch") and (n.get("ip") or (n.get("ips") or []))]
        for sw in infra[:12]:
            ip_s = str(sw.get("ip") or (sw.get("ips") or [""])[0]).strip()
            if not ip_s:
                continue
            probed += 1
            try:
                # lldpRemSysName = 1.0.8802.1.1.2.1.4.1.1.9
                rem_names = snmp_walk(ip_s, community, "1.0.8802.1.1.2.1.4.1.1.9", timeout=1.2) or []
                for oid, val in rem_names:
                    v = str(val or "").strip()
                    target = by_name.get(v.lower()) or by_name.get(v.split(".")[0].lower()) or by_ip.get(v)
                    if target and target.get("id") != sw.get("id"):
                        pair = tuple(sorted((str(sw["id"]), str(target["id"]))))
                        parts = str(oid).split(".")
                        local_port = f"Port {parts[-2]}" if len(parts) >= 2 and parts[-2].isdigit() else ""
                        discovered.append({
                            "srcId": str(sw["id"]),
                            "srcLabel": str(sw.get("label") or sw.get("name") or sw["id"]),
                            "dstId": str(target["id"]),
                            "dstLabel": str(target.get("label") or target.get("name") or target["id"]),
                            "srcPort": local_port,
                            "protocol": "LLDP",
                            "alreadyExists": pair in existing_pairs,
                        })
            except Exception:
                pass

    # 1b. Topology uplink/parent metadata heuristic (unwired nodes sharing uplinkId or switchPort)
    for n in nodes:
        nid = str(n.get("id") or "")
        up = str(n.get("uplinkId") or n.get("parentId") or "").strip()
        if nid and up and up != nid:
            dst = next((x for x in nodes if str(x.get("id")) == up), None)
            if dst:
                pair = tuple(sorted((nid, up)))
                if pair not in existing_pairs:
                    discovered.append({
                        "srcId": up,
                        "srcLabel": str(dst.get("label") or dst.get("name") or up),
                        "dstId": nid,
                        "dstLabel": str(n.get("label") or n.get("name") or nid),
                        "srcPort": str(n.get("switchPort") or ""),
                        "protocol": "Metadata",
                        "alreadyExists": False,
                    })

    # Deduplicate
    seen_p = set()
    unique = []
    for d in discovered:
        k = (d["srcId"], d["dstId"])
        if k not in seen_p:
            seen_p.add(k)
            unique.append(d)

    return {"ok": True, "probedSwitches": probed, "links": unique}


def apply_discovered_links(topology: dict[str, Any], to_add: list[dict[str, Any]]) -> dict[str, Any]:
    links = topology.setdefault("links", [])
    existing = {tuple(sorted((str(lk.get("from") or ""), str(lk.get("to") or "")))) for lk in links}
    added = 0
    for item in to_add or []:
        src = str(item.get("srcId") or "").strip()
        dst = str(item.get("dstId") or "").strip()
        if not src or not dst or src == dst:
            continue
        pair = tuple(sorted((src, dst)))
        if pair in existing:
            continue
        lk: dict[str, Any] = {
            "from": src,
            "to": dst,
            "type": "ethernet",
            "label": f"{item.get('protocol', 'LLDP')} {item.get('srcPort', '')}".strip(),
        }
        if item.get("srcPort"):
            lk["srcPort"] = str(item["srcPort"])
        links.append(lk)
        existing.add(pair)
        added += 1
    return {"ok": True, "added": added, "totalLinks": len(links)}


# ── 2. Built-in /status Page & Uptime Kuma Sync ──────────────────────────────

def get_status_page_config(saved: dict[str, Any]) -> dict[str, Any]:
    sp = (saved or {}).get("statusPage") or {}
    fm = str(sp.get("filterMode") or "all").strip().lower()
    if fm not in ("all", "online_only", "offline_only", "critical_only", "custom"):
        fm = "all"
    try:
        max_dev = max(1, min(500, int(sp.get("maxDevices", 100))))
    except Exception:
        max_dev = 100
    inc = [str(x).strip() for x in (sp.get("includeIds") or []) if str(x).strip()]
    exc = [str(x).strip() for x in (sp.get("excludeIds") or []) if str(x).strip()]
    return {
        "enabled": bool(sp.get("enabled", True)),
        "publicAccess": bool(sp.get("publicAccess", True)),
        "title": str(sp.get("title") or "Z9 Control Center System Status"),
        "kumaEnabled": bool(sp.get("kumaEnabled", False)),
        "kumaUrl": str(sp.get("kumaUrl") or ""),
        "kumaSlug": str(sp.get("kumaSlug") or ""),
        "filterMode": fm,
        "showOnline": bool(sp.get("showOnline", True)),
        "showOffline": bool(sp.get("showOffline", True)),
        "showIps": bool(sp.get("showIps", False)),
        "maxDevices": max_dev,
        "includeIds": inc,
        "excludeIds": exc,
    }


def save_status_page_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    sp = dict((saved or {}).get("statusPage") or {})
    for bk in ("enabled", "publicAccess", "kumaEnabled", "showOnline", "showOffline", "showIps"):
        if bk in body:
            sp[bk] = bool(body[bk])
    for sk in ("title", "kumaUrl", "kumaSlug"):
        if sk in body and isinstance(body[sk], str):
            sp[sk] = body[sk].strip()
    if "filterMode" in body:
        fm = str(body.get("filterMode") or "all").strip().lower()
        if fm in ("all", "online_only", "offline_only", "critical_only", "custom"):
            sp["filterMode"] = fm
    if "maxDevices" in body:
        try:
            sp["maxDevices"] = max(1, min(500, int(body.get("maxDevices", 100))))
        except Exception:
            pass
    for lk in ("includeIds", "excludeIds"):
        if lk in body and isinstance(body[lk], list):
            sp[lk] = [str(x).strip() for x in body[lk] if str(x).strip()][:500]
    saved["statusPage"] = sp
    return get_status_page_config(saved)


def fetch_uptime_kuma(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = get_status_page_config(saved)
    if not cfg.get("kumaEnabled"):
        return {"ok": True, "enabled": False, "monitors": []}
    base = str(cfg.get("kumaUrl") or "").rstrip("/")
    slug = str(cfg.get("kumaSlug") or "").strip("/")
    if not base or not slug:
        return {"ok": True, "enabled": True, "configured": False, "monitors": []}
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req1 = urllib.request.Request(f"{base}/api/status-page/{urllib.parse.quote(slug)}", headers={"Accept": "application/json"})
    req2 = urllib.request.Request(f"{base}/api/status-page/heartbeat/{urllib.parse.quote(slug)}", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req1, timeout=10, context=ctx if base.startswith("https://") else None) as r1:
        meta = json.loads(r1.read().decode("utf-8", errors="replace"))
    with urllib.request.urlopen(req2, timeout=10, context=ctx if base.startswith("https://") else None) as r2:
        hb = json.loads(r2.read().decode("utf-8", errors="replace"))
    hb_list = hb.get("heartbeatList") or {}
    uptime_list = hb.get("uptimeList") or {}
    monitors = []
    for grp in meta.get("publicGroupList") or []:
        for m in grp.get("monitorList") or []:
            mid = str(m.get("id"))
            beats = hb_list.get(mid) or []
            last = beats[-1] if beats else {}
            up24 = uptime_list.get(f"{mid}_24")
            monitors.append({
                "id": mid,
                "name": m.get("name") or f"Monitor #{mid}",
                "group": grp.get("name") or "",
                "up": int(last.get("status", 0)) == 1 if last else None,
                "pingMs": last.get("ping"),
                "uptime24Pct": round(float(up24) * 100.0, 2) if up24 is not None else None,
            })
    return {"ok": True, "enabled": True, "configured": True, "monitors": monitors}


def build_status_page_data(saved: dict[str, Any], topology: dict[str, Any], data_dir: pathlib.Path) -> dict[str, Any]:
    cfg = get_status_page_config(saved)
    nodes = (topology or {}).get("nodes") or []
    critical = [n for n in nodes if n.get("critical") or n.get("category") in ("router", "modem", "switch", "server")]
    if not critical:
        critical = nodes[:20]
    items = []
    down_cnt = 0
    for n in critical[:30]:
        up = bool(n.get("online"))
        if not up:
            down_cnt += 1
        items.append({
            "name": str(n.get("label") or n.get("name") or n.get("id") or "?"),
            "category": str(n.get("category") or "device"),
            "room": str(n.get("room") or ""),
            "online": up,
            "pingMs": n.get("pingMs"),
        })
    kuma_monitors = []
    if cfg.get("kumaEnabled"):
        try:
            kuma_monitors = fetch_uptime_kuma(saved).get("monitors") or []
        except Exception:
            pass
    incidents = []
    inc_path = data_dir / "incidents.json"
    if inc_path.is_file():
        try:
            raw_inc = json.loads(inc_path.read_text(encoding="utf-8"))
            if isinstance(raw_inc, list):
                incidents = raw_inc[:5]
        except Exception:
            pass
    return {
        "ok": True,
        "title": cfg["title"],
        "overall": "degraded" if down_cnt > 0 else "operational",
        "onlineCount": len(items) - down_cnt,
        "totalCount": len(items),
        "services": items,
        "kumaMonitors": kuma_monitors,
        "incidents": incidents,
        "updatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }


def render_status_page_html(data: dict[str, Any]) -> str:
    title = html.escape(str(data.get("title") or "Z9 Control Center System Status"))
    ok = data.get("overall") == "operational"
    banner_bg = "rgba(34,197,94,0.14)" if ok else "rgba(239,68,68,0.14)"
    banner_col = "#4ade80" if ok else "#f87171"
    banner_txt = "All Systems Operational" if ok else f"Partial Outage ({data.get('totalCount', 0) - data.get('onlineCount', 0)} down)"
    rows = []
    for s in data.get("services") or []:
        st_col = "#22c55e" if s["online"] else "#ef4444"
        st_txt = "Operational" if s["online"] else "Offline"
        ms_txt = f"{s['pingMs']} ms" if s.get("pingMs") is not None else ""
        rows.append(
            f'<div class="row"><div><b>{html.escape(s["name"])}</b> <span class="muted">{html.escape(s["room"])}</span></div>'
            f'<div class="right"><span class="muted">{html.escape(ms_txt)}</span><span class="pill" style="color:{st_col};border-color:{st_col}">● {st_txt}</span></div></div>'
        )
    for km in data.get("kumaMonitors") or []:
        st_col = "#22c55e" if km.get("up") else "#ef4444"
        up_s = f"{km['uptime24Pct']}%" if km.get("uptime24Pct") is not None else ""
        rows.append(
            f'<div class="row"><div><b>{html.escape(str(km.get("name")))}</b> <span class="muted">Uptime Kuma</span></div>'
            f'<div class="right"><span class="muted">{html.escape(up_s)}</span><span class="pill" style="color:{st_col};border-color:{st_col}">● {"Up" if km.get("up") else "Down"}</span></div></div>'
        )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="30">
<title>{title}</title>
<style>
  body{{margin:0;background:#0f1115;color:#e5e7eb;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}}
  .wrap{{max-width:780px;margin:32px auto;padding:0 16px}}
  .banner{{padding:16px 20px;border-radius:12px;background:{banner_bg};border:1px solid {banner_col};color:{banner_col};font-weight:700;font-size:17px;display:flex;justify-content:space-between;align-items:center}}
  .card{{margin-top:16px;background:#161922;border:1px solid #262b38;border-radius:12px;overflow:hidden}}
  .row{{display:flex;justify-content:space-between;align-items:center;padding:11px 16px;border-bottom:1px solid #262b38;font-size:13.5px}}
  .row:last-child{{border-bottom:none}}
  .right{{display:flex;align-items:center;gap:10px}}
  .muted{{color:#94a3b8;font-size:12px}}
  .pill{{font-size:11.5px;padding:2px 9px;border-radius:999px;border:1px solid;font-weight:600}}
  .foot{{margin-top:14px;text-align:center;color:#64748b;font-size:12px}}
</style></head><body><div class="wrap">
  <h1 style="margin:0 0 14px;font-size:22px">🗺️ {title}</h1>
  <div class="banner"><span>{banner_txt}</span><span style="font-size:13px">{data.get('onlineCount',0)} / {data.get('totalCount',0)} online</span></div>
  <div class="card">{''.join(rows) or '<div class="row"><span class="muted">No monitored services yet.</span></div>'}</div>
  <div class="foot">Powered by Z9 Control Center · Updated {html.escape(str(data.get('updatedAt') or ''))} · Auto-refreshes every 30s</div>
</div></body></html>"""


# ── 3. Oxidized-Lite Config Diff Viewer ──────────────────────────────────────

def _migrate_config_backups_json(data_dir: pathlib.Path) -> None:
    """One-time move of config_backups.json (pasted snapshots) into the shared config backup store.

    The file is kept as config_backups.json.migrated, never deleted."""
    src = data_dir / "config_backups.json"
    if not src.is_file():
        return
    try:
        raw = json.loads(src.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"[config-backup] config_backups.json not moved, unreadable: {exc}", flush=True)
        return
    moved = 0
    if isinstance(raw, dict):
        for did, snaps in raw.items():
            if not isinstance(snaps, list):
                continue
            for snap in reversed(snaps):  # stored newest first; save oldest first
                if not isinstance(snap, dict):
                    continue
                text = str(snap.get("config") or snap.get("content") or "")
                if text.strip():
                    res = _cfgstore.save_snapshot(data_dir, str(did), text, ts=str(snap.get("ts") or "") or None)
                    moved += 1 if res.get("ok") else 0
    src.replace(data_dir / "config_backups.json.migrated")
    print(f"[config-backup] moved {moved} snapshot(s) from config_backups.json", flush=True)


_cfgstore.register_migration(_migrate_config_backups_json)


def list_and_diff_configs(data_dir: pathlib.Path, device_id: str = "", idx_a: int = 1, idx_b: int = 0) -> dict[str, Any]:
    devices = [{"id": d["deviceId"], "count": d["count"]} for d in _cfgstore.list_devices(data_dir)]
    if not device_id and devices:
        device_id = devices[0]["id"]
    snaps = _cfgstore.list_snapshots(data_dir, device_id) if device_id else []  # newest first, like before
    diff_lines: list[str] = []
    if len(snaps) >= 2:
        a = snaps[min(max(0, idx_a), len(snaps) - 1)]
        b = snaps[min(max(0, idx_b), len(snaps) - 1)]
        diff_lines = _cfgstore.unified_diff(
            _cfgstore.read_snapshot(data_dir, device_id, a["id"]) or "",
            _cfgstore.read_snapshot(data_dir, device_id, b["id"]) or "",
            a["ts"] or f"snap-{idx_a}",
            b["ts"] or f"snap-{idx_b}",
        )[:400]
    elif len(snaps) == 1:
        text = _cfgstore.read_snapshot(data_dir, device_id, snaps[0]["id"]) or ""
        diff_lines = [f"  {ln}" for ln in text.splitlines()[:120]]
    return {
        "ok": True,
        "devices": devices,
        "deviceId": device_id,
        "snapshots": [{"idx": i, "ts": s["ts"] or f"#{i}", "size": s["bytes"]} for i, s in enumerate(snaps[:20])],
        "diff": diff_lines,
    }


def save_manual_config_snapshot(data_dir: pathlib.Path, device_id: str, content: str) -> dict[str, Any]:
    did = str(device_id or "").strip()
    if not did or not content.strip():
        raise ValueError("Device name/ID and config text are required")
    if not _cfgstore.device_dir_name(did):
        raise ValueError("Device name must contain letters or digits")
    res = _cfgstore.save_snapshot(data_dir, did, content)
    if not res.get("ok"):
        raise ValueError(res.get("error") or "Snapshot not saved")
    return {"ok": True, "deviceId": did, "count": len(_cfgstore.list_snapshots(data_dir, did))}


# ── 4. BGP / OSPF & Multi-Cloud VPN Tunnel Summary ───────────────────────────

def build_routing_tunnels_overview(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    tunnels: list[dict[str, Any]] = []
    # Check configured cloud & VPN integrations
    az = (saved or {}).get("azure") or {}
    if az.get("enabled"):
        tunnels.append({"provider": "Azure", "name": "Azure S2S VPN / ExpressRoute", "state": "configured", "detail": az.get("subscriptionId") or "Subscription"})
    gcp = (saved or {}).get("gcp") or {}
    if gcp.get("enabled"):
        tunnels.append({"provider": "GCP", "name": "Google Cloud VPN", "state": "configured", "detail": gcp.get("projectId") or "Project"})
    v33 = (saved or {}).get("v33Cloud") or {}
    if (v33.get("aws") or {}).get("enabled"):
        tunnels.append({"provider": "AWS", "name": "AWS Site-to-Site VPN", "state": "configured", "detail": (v33.get("aws") or {}).get("region") or "eu-north-1"})
    if (v33.get("cloudflare") or {}).get("enabled"):
        tunnels.append({"provider": "Cloudflare", "name": "Cloudflare Zero Trust Tunnels", "state": "configured", "detail": "cloudflared"})
    vpn = (saved or {}).get("vpnMesh") or {}
    if vpn.get("enabled"):
        tunnels.append({"provider": str(vpn.get("provider") or "Tailscale").title(), "name": "Live VPN Mesh", "state": "configured", "detail": vpn.get("tailnet") or "Mesh"})
    fw = (saved or {}).get("routerFirewall") or {}
    if fw.get("enabled"):
        tunnels.append({"provider": str(fw.get("platform") or "Router").upper(), "name": f"BGP/OSPF Gateway ({fw.get('host') or ''})", "state": "configured", "detail": "Active API"})

    # Also include any topology links marked as vpn / wan / bgp
    for lk in (topology or {}).get("links") or []:
        ltype = str(lk.get("type") or "").lower()
        if any(k in ltype for k in ("vpn", "wan", "bgp", "ospf", "tunnel")):
            tunnels.append({
                "provider": ltype.upper(),
                "name": f"{lk.get('from', '?')} ↔ {lk.get('to', '?')}",
                "state": "up",
                "detail": str(lk.get("label") or ""),
            })
    return {"ok": True, "tunnels": tunnels[:30]}


# ── 5. Interactive Patch-Panel & QR Cable Label Matrix ───────────────────────

def build_port_matrix(topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    links = (topology or {}).get("links") or []
    by_id = {str(n.get("id")): n for n in nodes if n.get("id")}
    rows: list[dict[str, Any]] = []
    # Cables only: Wi-Fi, mesh backhaul, virtual and Zigbee/Matter links are not something you label.
    wireless = ("wifi", "wireless", "wlan", "backhaul", "mesh", "virtual", "vpn", "zigbee", "matter", "thread", "bluetooth", "ble", "zwave", "z-wave")
    import hashlib as _hl
    for lk in links:
        if str(lk.get("type") or "ethernet").strip().lower() in wireless:
            continue
        src_id = str(lk.get("from") or lk.get("source") or "")
        dst_id = str(lk.get("to") or lk.get("target") or "")
        sn = by_id.get(src_id) or {}
        dn = by_id.get(dst_id) or {}
        # Stable id: it was the link's position in the list, so adding or removing a link renumbered printed labels.
        ends = sorted([f"{src_id}:{lk.get('srcPort') or ''}", f"{dst_id}:{lk.get('dstPort') or ''}"])
        cable_id = str(lk.get("cableId") or "").strip() or "CBL-" + _hl.sha1("|".join(ends).encode("utf-8")).hexdigest()[:6].upper()
        rows.append({
            "cableId": cable_id,
            "srcId": src_id,
            "srcName": str(sn.get("label") or sn.get("name") or src_id),
            "srcPort": str(lk.get("srcPort") or "—"),
            "dstId": dst_id,
            "dstName": str(dn.get("label") or dn.get("name") or dst_id),
            "dstPort": str(lk.get("dstPort") or "—"),
            "dstIp": str(dn.get("ip") or ((dn.get("ips") or [""])[0])),
            "type": str(lk.get("type") or "ethernet"),
            "vlan": str(lk.get("vlan") or dn.get("vlan") or ""),
            "online": dn.get("online") if isinstance(dn.get("online"), bool) else None,
        })
    rows.sort(key=lambda r: (r["srcName"].lower(), r["srcPort"], r["dstName"].lower()))
    return {"ok": True, "rows": rows}


def qr_svg(text: str, px: int = 84) -> str:
    """A real, scannable QR code (byte mode, ECC L) as SVG with the standard 4-module quiet zone."""
    from lannoc_guest_wifi import encode_qr_matrix
    m = encode_qr_matrix(str(text or ""))
    n = len(m) + 8
    cells = "".join(f'<rect x="{c + 4}" y="{r + 4}" width="1" height="1"/>' for r, row in enumerate(m) for c, dark in enumerate(row) if dark)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{px}" height="{px}" viewBox="0 0 {n} {n}" shape-rendering="crispEdges">'
            f'<rect width="{n}" height="{n}" fill="#fff"/><g fill="#000">{cells}</g></svg>')


# ============================================================================
# Z9 Control Center v4.0 — Smart Network Health Advisor, Attack Surface Grader,
#   Visual CIDR/VLAN Planner, Executive NOC Report, Planned Maintenance Windows,
#   UPS/Power Outage Simulator, Split-DNS Diagnostics Studio,
#   MSP Hardware Asset Register, and Self-Healing Automation Rules.
#   Zero external runtime dependencies (Python 3.12 stdlib only).
# ============================================================================


RISKY_PORTS = {
    23: "Telnet (cleartext)",
    445: "SMB exposed",
    3389: "RDP exposed",
    2375: "Unauthenticated Docker API",
    5900: "VNC exposed",
}


# ── 1 & 5. Smart Network Health Advisor & Attack Surface Audit ───────────────

def build_health_advisor(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    links = (topology or {}).get("links") or []
    findings: list[dict[str, Any]] = []
    risky_nodes: list[dict[str, Any]] = []
    score = 100

    # Link degree map for SPOF detection
    deg: dict[str, int] = {}
    for lk in links:
        a, b = str(lk.get("from") or ""), str(lk.get("to") or "")
        if a:
            deg[a] = deg.get(a, 0) + 1
        if b:
            deg[b] = deg.get(b, 0) + 1

    ip_seen: dict[str, list[str]] = {}
    for n in nodes:
        nid = str(n.get("id") or "")
        lbl = str(n.get("label") or n.get("name") or nid)
        ip_s = str(n.get("ip") or ((n.get("ips") or [""])[0])).strip()
        if ip_s and (n.get("online") or n.get("dhcpStatic")):
            ip_seen.setdefault(ip_s, []).append(lbl)

        node_risks: list[str] = []
        if n.get("unapproved"):
            score -= 6
            node_risks.append("Unapproved MAC")
            findings.append({
                "severity": "warn",
                "category": "Security",
                "title": f"Unapproved device: {lbl}",
                "detail": f"MAC {n.get('mac') or '?'} ({ip_s or 'no IP'}) has not been approved yet.",
                "nodeId": nid,
            })

        if n.get("critical") and not n.get("online"):
            score -= 12
            findings.append({
                "severity": "high",
                "category": "Availability",
                "title": f"Critical device offline: {lbl}",
                "detail": f"{ip_s or nid} is marked critical and currently unreachable.",
                "nodeId": nid,
            })

        # Risky open ports
        # Scans store open ports in "ports"; older data used "openPorts".
        ports = sorted({int(p) for p in list(n.get("ports") or []) + list(n.get("openPorts") or []) if str(p).isdigit()})
        for p in ports:
            if p in RISKY_PORTS:
                score -= 5
                node_risks.append(f":{p} {RISKY_PORTS[p]}")
                findings.append({
                    "severity": "high" if p in (23, 2375) else "warn",
                    "category": "Attack Surface",
                    "title": f"Risky port :{p} on {lbl}",
                    "detail": f"{RISKY_PORTS[p]} detected on {ip_s or lbl}.",
                    "nodeId": nid,
                })

        if n.get("portForwards"):
            node_risks.append(f"{len(n['portForwards'])} WAN forward(s)")

        if n.get("category") in ("switch", "router") and deg.get(nid, 0) >= 4:
            # Single uplink heuristic
            findings.append({
                "severity": "info",
                "category": "Resilience (SPOF)",
                "title": f"Potential SPOF: {lbl} ({deg[nid]} links)",
                "detail": "Core switch/router connects 4+ devices; verify redundant uplink or UPS protection.",
                "nodeId": nid,
            })

        if node_risks:
            risky_nodes.append({"id": nid, "label": lbl, "ip": ip_s, "risks": node_risks})

    for ip_s, devs in ip_seen.items():
        if len(devs) > 1:
            score -= 8
            findings.append({
                "severity": "high",
                "category": "IPAM",
                "title": f"Duplicate IP conflict: {ip_s}",
                "detail": f"Assigned to multiple devices: {', '.join(devs[:4])}",
                "nodeId": "",
            })

    sec = (saved or {}).get("security") or {}
    bm = (saved or {}).get("businessMode") or {}
    if bm.get("enabled") and not sec.get("requireLogin"):
        score -= 5
        findings.append({
            "severity": "info",
            "category": "Security",
            "title": "Business Mode active without Private Login Gate",
            "detail": "Enable 'Require Login Screen (Private Mode)' in Settings -> Security to block unauthenticated reads.",
            "nodeId": "",
        })

    score = max(0, min(100, score))
    grade = "A+" if score >= 95 else "A" if score >= 88 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 45 else "F"
    sev_order = {"high": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda x: sev_order.get(x["severity"], 3))
    return {
        "ok": True,
        "score": score,
        "grade": grade,
        "findings": findings[:30],
        "riskyNodes": risky_nodes[:25],
    }


# ── 2. Visual CIDR / VLAN Subnet Planner ─────────────────────────────────────

def plan_cidr_subnets(supernet_str: str, new_prefix: int) -> dict[str, Any]:
    net = ipaddress.IPv4Network(str(supernet_str or "10.10.0.0/22").strip(), strict=False)
    npfx = int(new_prefix or 24)
    if npfx < net.prefixlen or npfx > 30:
        raise ValueError(f"New prefix /{npfx} must be between /{net.prefixlen} and /30")
    subs = []
    for idx, sub in enumerate(net.subnets(new_prefix=npfx)):
        if idx >= 32:
            break
        hosts = list(sub.hosts())
        gw = str(hosts[0]) if hosts else str(sub.network_address)
        dhcp_start = str(hosts[min(9, len(hosts) - 1)]) if len(hosts) > 10 else gw
        dhcp_end = str(hosts[-1]) if hosts else str(sub.broadcast_address)
        subs.append({
            "vlanSuggest": 10 * (idx + 1),
            "cidr": str(sub),
            "network": str(sub.network_address),
            "gateway": gw,
            "dhcpRange": f"{dhcp_start} – {dhcp_end}",
            "broadcast": str(sub.broadcast_address),
            "usable": len(hosts),
        })
    return {"ok": True, "supernet": str(net), "newPrefix": npfx, "subnets": subs}


# ── 3. Executive NOC Report (Printable HTML) ─────────────────────────────────

def render_executive_report_html(saved: dict[str, Any], topology: dict[str, Any]) -> str:
    nodes = (topology or {}).get("nodes") or []
    online = sum(1 for n in nodes if n.get("online"))
    adv = build_health_advisor(saved, topology)
    now_local = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M")
    # Only windows running now (the KPI used to count every window ever added, past ones included).
    maint = [w for w in list_maintenance_windows(saved)
             if (not w.get("start") or str(w["start"])[:16] <= now_local) and (not w.get("end") or str(w["end"])[:16] >= now_local)]
    assets = list_assets(topology)
    now_s = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    f_rows = "".join(
        f'<tr><td><span class="p {html.escape(f["severity"])}">{html.escape(f["severity"].upper())}</span></td>'
        f'<td>{html.escape(f["category"])}</td><td><b>{html.escape(f["title"])}</b><br><small>{html.escape(f["detail"])}</small></td></tr>'
        for f in adv["findings"][:15]
    ) or '<tr><td colspan="3">No open recommendations — network looks healthy!</td></tr>'
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Z9 Control Center Executive Report</title>
<style>
  :root{{--bg:#0b1120;--panel:#111827;--surface:#0f172a;--border:#263248;--text:#e2e8f0;--muted:#94a3b8;--accent:#38bdf8}}
  html[data-theme="light"]{{--bg:#f8fafc;--panel:#ffffff;--surface:#f1f5f9;--border:#cbd5e1;--text:#0f172a;--muted:#64748b;--accent:#0284c7}}
  html[data-theme="slate"]{{--bg:#d9e0ea;--panel:#e6ebf2;--surface:#edf1f7;--border:#bcc7d8;--text:#0f172a;--muted:#475569;--accent:#0369a1}}
  html[data-theme="paper"]{{--bg:#e8e2d5;--panel:#f2ede2;--surface:#f7f3ea;--border:#cfc6b4;--text:#1f1b16;--muted:#5c5346;--accent:#0369a1}}
  body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--text);margin:0;padding:28px;line-height:1.45}}
  .wrap{{max-width:1080px;margin:0 auto}}
  .kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin:18px 0}}
  .kpi{{border:1px solid var(--border);border-radius:12px;padding:14px 16px;background:var(--panel)}}
  .kpi .lbl{{font-size:12px;color:var(--muted);margin-bottom:4px}}
  .kpi .v{{font-size:24px;font-weight:800;color:var(--accent)}}
  .card{{border:1px solid var(--border);border-radius:12px;padding:16px;background:var(--panel)}}
  table{{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:10px}}
  th,td{{border-bottom:1px solid var(--border);padding:8px 10px;text-align:left}}
  th{{background:var(--surface);color:var(--muted);font-weight:700}}
  .p{{font-size:10px;font-weight:700;padding:2px 7px;border-radius:99px}}
  .high{{background:rgba(239,68,68,.16);color:#f87171;border:1px solid rgba(239,68,68,.4)}}
  .warn{{background:rgba(245,158,11,.16);color:#fbbf24;border:1px solid rgba(245,158,11,.4)}}
  .info{{background:rgba(56,189,248,.16);color:#38bdf8;border:1px solid rgba(56,189,248,.4)}}
  .btn{{padding:7px 14px;font-size:13px;font-weight:600;cursor:pointer;border-radius:8px;border:1px solid var(--accent);background:var(--accent);color:#0b1120}}
  @media print{{:root{{--bg:#ffffff;--panel:#ffffff;--surface:#f1f5f9;--border:#cbd5e1;--text:#0f172a;--muted:#475569;--accent:#0284c7}}.np{{display:none}}body{{padding:12px}}}}
</style>
<script>
  try {{
    const th = localStorage.getItem("lanmap_theme_v1") || localStorage.getItem("theme");
    if (["light", "slate", "paper"].includes(th)) document.documentElement.setAttribute("data-theme", th);
    const custom = JSON.parse(localStorage.getItem("lanmap_custom_theme_v1") || "null");
    if (custom && typeof custom === "object") {{
      for (const [k, v] of Object.entries(custom)) if (v) document.documentElement.style.setProperty(k, v);
    }}
  }} catch (_) {{}}
</script></head><body>
  <div class="wrap">
    <div class="np" style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px">
      <span style="font-size:12px;color:var(--muted)">Z9 Control Center</span>
      <button class="btn" onclick="window.print()">🖨 Print / Save as PDF</button>
    </div>
    <h1 style="margin:0">🗺️ Z9 Control Center — Executive Network Health Report</h1>
    <div style="color:var(--muted);font-size:13px;margin-top:4px">Generated {now_s}</div>
    <div class="kpis">
      <div class="kpi"><div class="lbl">Security &amp; Health Grade</div><div class="v">{html.escape(adv['grade'])} ({adv['score']}/100)</div></div>
      <div class="kpi"><div class="lbl">Devices Online</div><div class="v">{online} / {len(nodes)}</div></div>
      <div class="kpi"><div class="lbl">Active Maintenance</div><div class="v">{len(maint)}</div></div>
      <div class="kpi"><div class="lbl">Tracked Asset Value</div><div class="v">€{assets['totalCost']:.0f}</div></div>
    </div>
    <div class="card">
      <h2 style="margin:0 0 8px;font-size:16px">Top Health &amp; Security Recommendations</h2>
      <table><thead><tr><th>Severity</th><th>Category</th><th>Finding</th></tr></thead><tbody>{f_rows}</tbody></table>
    </div>
  </div>
</body></html>"""


# ── 4. Planned Maintenance Windows ───────────────────────────────────────────

def list_maintenance_windows(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v40Maintenance")
    return list(arr) if isinstance(arr, list) else []


def add_maintenance_window(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    target = str(body.get("target") or "").strip()
    if not target:
        raise ValueError("Target device or room is required")
    item = {
        "id": secrets.token_hex(6),
        "target": target,
        "start": str(body.get("start") or "").strip(),
        "end": str(body.get("end") or "").strip(),
        "reason": str(body.get("reason") or "Planned maintenance").strip()[:120],
        "suppressAlerts": bool(body.get("suppressAlerts", True)),
        "excludeSla": bool(body.get("excludeSla", True)),
    }
    arr = list_maintenance_windows(saved)
    arr.insert(0, item)
    saved["v40Maintenance"] = arr[:40]
    return item


def delete_maintenance_window(saved: dict[str, Any], win_id: str) -> list[dict[str, Any]]:
    arr = [w for w in list_maintenance_windows(saved) if str(w.get("id")) != str(win_id)]
    saved["v40Maintenance"] = arr
    return arr


# ── 6. UPS / Power Outage Simulator ──────────────────────────────────────────

def simulate_power_outage(saved: dict[str, Any], topology: dict[str, Any], battery_wh: float = 450.0) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    racks = ((saved or {}).get("v24Rack") or {}).get("cabinets") or []
    watts_by_node: dict[str, float] = {}
    for cab in racks:
        for sl in cab.get("slots") or []:
            if sl.get("nodeId"):
                watts_by_node[str(sl["nodeId"])] = watts_by_node.get(str(sl["nodeId"]), 0.0) + float(sl.get("watts") or 15.0)

    protected = []
    unprotected = []
    total_ups_watts = 0.0
    for n in nodes:
        nid = str(n.get("id") or "")
        lbl = str(n.get("label") or n.get("name") or nid)
        cat = str(n.get("category") or "")
        on_ups = bool(n.get("upsProtected") or n.get("critical") or cat in ("router", "modem", "switch", "ups"))
        w = watts_by_node.get(nid, 25.0 if cat in ("server", "nas") else 12.0)
        if on_ups:
            total_ups_watts += w
            protected.append({"id": nid, "label": lbl, "watts": round(w, 1)})
        else:
            unprotected.append({"id": nid, "label": lbl, "watts": round(w, 1)})

    est_min = round((float(battery_wh or 450.0) * 0.85 / max(5.0, total_ups_watts)) * 60.0, 1)
    return {
        "ok": True,
        "batteryWh": float(battery_wh or 450.0),
        "protectedLoadW": round(total_ups_watts, 1),
        "estRuntimeMin": est_min,
        "protectedCount": len(protected),
        "unprotectedCount": len(unprotected),
        "protected": protected[:30],
        "unprotected": unprotected[:30],
    }


# ── 7. Split-DNS & Resolver Diagnostics Studio (Pure UDP DNS) ────────────────

def _udp_dns_a_query(domain: str, resolver_ip: str, timeout: float = 2.0) -> list[str]:
    txid = secrets.randbelow(65535)
    header = struct.pack(">HHHHHH", txid, 0x0100, 1, 0, 0, 0)
    qname = b"".join(bytes([len(p)]) + p.encode("ascii", errors="ignore") for p in domain.strip(".").split(".") if p) + b"\x00"
    packet = header + qname + struct.pack(">HH", 1, 1)  # QTYPE=A, QCLASS=IN
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(packet, (resolver_ip, 53))
        data, _ = sock.recvfrom(1024)
    finally:
        sock.close()
    if len(data) < 12:
        return []
    ancount = struct.unpack(">H", data[6:8])[0]
    idx = 12
    while idx < len(data) and data[idx] != 0:
        idx += data[idx] + 1
    idx += 5  # null + QTYPE + QCLASS
    ips: list[str] = []
    for _ in range(ancount):
        if idx + 12 > len(data):
            break
        if (data[idx] & 0xC0) == 0xC0:
            idx += 2
        else:
            while idx < len(data) and data[idx] != 0:
                idx += data[idx] + 1
            idx += 1
        if idx + 10 > len(data):
            break
        rtype, _rclass, _ttl, rdlen = struct.unpack(">HHIH", data[idx:idx + 10])
        idx += 10
        if rtype == 1 and rdlen == 4 and idx + 4 <= len(data):
            ips.append(socket.inet_ntoa(data[idx:idx + 4]))
        idx += rdlen
    return ips


def run_split_dns_check(domain: str) -> dict[str, Any]:
    dom = str(domain or "").strip()
    if not dom:
        raise ValueError("Hostname / domain is required")
    local_ips: list[str] = []
    try:
        local_ips = sorted({ai[4][0] for ai in socket.getaddrinfo(dom, None, socket.AF_INET)})
    except Exception:
        pass
    cf_ips = []
    gg_ips = []
    try:
        cf_ips = sorted(set(_udp_dns_a_query(dom, "1.1.1.1")))
    except Exception:
        pass
    try:
        gg_ips = sorted(set(_udp_dns_a_query(dom, "8.8.8.8")))
    except Exception:
        pass
    sinkholed = any(ip in ("0.0.0.0", "127.0.0.1") for ip in local_ips)
    split_detected = bool(local_ips and cf_ips and set(local_ips) != set(cf_ips))
    return {
        "ok": True,
        "domain": dom,
        "local": local_ips,
        "cloudflare": cf_ips,
        "google": gg_ips,
        "sinkholed": sinkholed,
        "splitDns": split_detected,
    }


# ── 8. MSP Hardware Asset Register ───────────────────────────────────────────

def list_assets(topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    rows = []
    total_cost = 0.0
    for n in nodes:
        meta = n.get("asset") if isinstance(n.get("asset"), dict) else {}
        cost = float(meta.get("cost") or 0.0)
        total_cost += cost
        rows.append({
            "id": str(n.get("id") or ""),
            "label": str(n.get("label") or n.get("name") or n.get("id") or "?"),
            "vendor": str(n.get("vendor") or ""),
            "room": str(n.get("room") or ""),
            "serial": str(meta.get("serial") or ""),
            "purchaseDate": str(meta.get("purchaseDate") or ""),
            "warrantyEnd": str(meta.get("warrantyEnd") or ""),
            "cost": cost,
        })
    return {"ok": True, "totalCost": round(total_cost, 2), "assets": rows}


def update_node_asset(topology: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    nid = str(body.get("nodeId") or "").strip()
    node = next((n for n in (topology or {}).get("nodes") or [] if str(n.get("id")) == nid), None)
    if not node:
        raise ValueError("Device not found in topology")
    node["asset"] = {
        "serial": str(body.get("serial") or "").strip()[:64],
        "purchaseDate": str(body.get("purchaseDate") or "").strip()[:20],
        "warrantyEnd": str(body.get("warrantyEnd") or "").strip()[:20],
        "cost": max(0.0, float(body.get("cost") or 0.0)),
    }
    return {"ok": True, "nodeId": nid, "asset": node["asset"]}


def export_assets_csv(topology: dict[str, Any]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Device", "Vendor", "Location", "Serial", "Purchase Date", "Warranty End", "Cost (EUR)"])
    for r in list_assets(topology)["assets"]:
        w.writerow([r["label"], r["vendor"], r["room"], r["serial"], r["purchaseDate"], r["warrantyEnd"], r["cost"]])
    return buf.getvalue()


# ── 9. Self-Healing Automation Rules ─────────────────────────────────────────

def list_self_heal_rules(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v40SelfHeal")
    return list(arr) if isinstance(arr, list) else []


def save_self_heal_rule(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    target = str(body.get("target") or "").strip()
    action = str(body.get("action") or "alert").strip()
    if not target:
        raise ValueError("Monitored device / target is required")
    rule = {
        "id": str(body.get("id") or secrets.token_hex(6)),
        "enabled": bool(body.get("enabled", True)),
        "target": target,
        "offlineMin": max(1, int(body.get("offlineMin") or 2)),
        "action": action,
        "actionTarget": str(body.get("actionTarget") or "").strip(),
        "cooldownMin": max(5, int(body.get("cooldownMin") or 15)),
    }
    arr = [r for r in list_self_heal_rules(saved) if r.get("id") != rule["id"]]
    arr.insert(0, rule)
    saved["v40SelfHeal"] = arr[:30]
    return rule


_SELF_HEAL_OFFLINE_SINCE: dict[str, float] = {}


def due_self_heal_rules(saved: dict[str, Any], topology: dict[str, Any]) -> list[str]:
    """Rule ids whose device has been offline for offlineMin minutes and whose cooldown has passed.
    Called by the background loop; the rules used to run only from the Run button."""
    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)]
    due: list[str] = []
    now = time.time()
    for r in list_self_heal_rules(saved):
        rid = str(r.get("id") or "")
        if not r.get("enabled", True) or not rid:
            continue
        tgt = str(r.get("target") or "").strip().lower()
        node = next((n for n in nodes if tgt in (str(n.get("ip") or "").lower(), str(n.get("id") or "").lower(), str(n.get("label") or "").lower())), None)
        off = bool(node) and (node.get("online") is False or str(node.get("status") or "").lower() == "offline")
        if not off:
            _SELF_HEAL_OFFLINE_SINCE.pop(rid, None)
            continue
        since = _SELF_HEAL_OFFLINE_SINCE.setdefault(rid, now)
        if now - since < max(1, int(r.get("offlineMin") or 2)) * 60:
            continue
        last = str(r.get("lastRun") or "")
        try:
            last_ts = calendar.timegm(time.strptime(last, "%Y-%m-%dT%H:%M:%SZ")) if last else 0.0
        except ValueError:
            last_ts = 0.0
        if now - last_ts < max(5, int(r.get("cooldownMin") or 15)) * 60:
            continue
        due.append(rid)
    return due


def delete_self_heal_rule(saved: dict[str, Any], rule_id: str) -> list[dict[str, Any]]:
    arr = [r for r in list_self_heal_rules(saved) if str(r.get("id")) != str(rule_id)]
    saved["v40SelfHeal"] = arr
    return arr


def execute_self_heal_rule(
    saved: dict[str, Any],
    topology: dict[str, Any],
    data_dir: Any,
    rule_id: str,
) -> dict[str, Any]:
    """Execute a Self-Healing Automation Rule (Ansible Playbook, Semaphore/AWX Template, etc.)."""
    from pathlib import Path
    rules = list_self_heal_rules(saved)
    rule = next((r for r in rules if str(r.get("id")) == str(rule_id)), None)
    if not rule:
        raise ValueError("Self-healing rule not found")

    action = str(rule.get("action") or "alert").strip().lower()
    action_target = str(rule.get("actionTarget") or "").strip()
    target = str(rule.get("target") or "").strip()
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    result: dict[str, Any]
    if action == "ansible_playbook":
        if not action_target:
            raise ValueError("Playbook filename is required (e.g. ping-all.yml)")
        from lannoc_ansible import run_playbook_async
        res = run_playbook_async(Path(data_dir), topology, action_target, limit_target=target)
        if not res.get("ok"):
            raise RuntimeError(res.get("error") or "Failed to launch Ansible playbook")
        job = res.get("job") or {}
        result = {"ok": True, "action": action, "message": f"Ansible playbook {action_target} started (Job {job.get('id', '?')})", "job": job}
    elif action == "ansible_semaphore":
        if not action_target:
            raise ValueError("Semaphore / AWX Template ID is required")
        from lannoc_ansible import trigger_bridge_template
        res = trigger_bridge_template(saved, action_target)
        result = {"ok": True, "action": action, "message": f"Triggered {res.get('provider', 'Semaphore/AWX')} template #{action_target}", "bridge": res}
    elif action == "power_cycle":
        # These four used to answer "queued" without doing anything.
        from lannoc_ops_features import power_cycle_plug
        plug = action_target or target
        kind = "home-assistant" if plug.startswith("switch.") else "shelly"
        res = power_cycle_plug(saved, {"kind": kind, "target": plug, "delaySec": 10})
        result = {"ok": bool(res.get("ok")), "action": action, "message": f"Power-cycled smart plug '{plug}'", "plug": res}
    elif action == "docker_restart":
        # "container" (local Docker socket) or "container@host[:port]" (Docker TCP API)
        cont, _, host = (action_target or "").partition("@")
        if not cont.strip():
            raise ValueError("Container name is required (container or container@docker-host:2375)")
        h, _, prt = host.partition(":")
        from lannoc_ops_features import run_docker_quick_action
        res = run_docker_quick_action(cont.strip(), "restart", host=h.strip(), port=int(prt or 2375))
        result = {"ok": bool(res.get("ok")), "action": action, "message": f"Restarted Docker container '{cont.strip()}'", "docker": res}
    elif action == "proxmox_reboot":
        # "node/vmid" or "node/qemu|lxc/vmid"
        parts = [p for p in (action_target or "").split("/") if p.strip()]
        if len(parts) not in (2, 3):
            raise ValueError("Proxmox target must be node/vmid or node/lxc/vmid (e.g. pve1/105)")
        node, vt, vmid = (parts[0], "qemu", parts[1]) if len(parts) == 2 else (parts[0], parts[1], parts[2])
        from lannoc_ops_features import run_proxmox_quick_action
        res = run_proxmox_quick_action(saved, node, vt, vmid, "reboot")
        result = {"ok": bool(res.get("ok")), "action": action, "message": f"Rebooted Proxmox {vt} {vmid} on {node}", "proxmox": res}
    else:
        from lannoc_ops_features import send_routed_alert
        res = send_routed_alert(saved, "Self-healing rule", f"{target} has been offline for {rule.get('offlineMin')}+ minutes", severity="critical")
        result = {"ok": bool(res.get("ok")), "action": "alert", "message": f"Routed alert sent for '{target}'", "alert": res}

    rule["lastRun"] = now_iso
    saved["v40SelfHeal"] = rules
    return result
