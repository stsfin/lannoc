"""Cloud & Hybrid (AWS SigV4, Cloudflare Tunnels/DNS), Public IP monitor, and Smart Plug power cycling.
Extracted from modules/automation/lannoc_ops_features.py.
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
    last = history[0] if history and isinstance(history[0], dict) else {}
    # A lookup that failed is not a changed address: an IPv6 address counts only when both are known.
    is_new = bool(ipv4) and (last.get("ipv4") != ipv4 or bool(ipv6 and last.get("ipv6") and last["ipv6"] != ipv6))
    if ipv6 and last and not is_new and not last.get("ipv6"):
        last["ipv6"] = ipv6  # saved with the next change
    if is_new:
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


# ── Routes (/api/v33/cloud: AWS and Cloudflare overview, settings) ──


def _local_cidrs(req: Any) -> list[str]:
    """The map's own subnets, so cloud networks that overlap them can be flagged."""
    local_cidrs: list[str] = []
    try:
        topo = req.topology()
        s_meta = (topo.get("meta") or {}).get("subnet")
        if s_meta:
            local_cidrs.append(str(s_meta))
        for net in (topo.get("networks") or []):
            if isinstance(net, dict) and net.get("cidr"):
                local_cidrs.append(str(net["cidr"]))
    except Exception:
        pass
    return local_cidrs


def _route_cloud_overview(req: Any) -> None:
    saved = req.settings()
    local_cidrs = _local_cidrs(req)
    req.send(200, {
        "ok": True,
        "aws": fetch_aws_overview(saved.get("aws") or {}, local_cidrs=local_cidrs),
        "cloudflare": fetch_cloudflare_overview(saved.get("cloudflare") or {}),
    })


def _route_cloud_config_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_cloud_public_config(req.settings())})


def _route_cloud_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_cloud_config(cur, body))})


def _route_public_ip(req: Any) -> None:
    req.send(200, check_public_ip(req.data_dir))


ROUTES = [
    ("GET",  "/api/v33/cloud",         _route_cloud_overview,     None),
    ("GET",  "/api/v33/cloud/config",  _route_cloud_config_get,   None),
    ("POST", "/api/v33/cloud/config",  _route_cloud_config_post,  None),
    ("GET", "/api/v33/public-ip", _route_public_ip, None),
]
