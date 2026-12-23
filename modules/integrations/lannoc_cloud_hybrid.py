"""Cloud & Hybrid (AWS SigV4, Cloudflare Tunnels/DNS), Public IP monitor, and Smart Plug power cycling.
Extracted from modules/automation/lannoc_ops_features.py.
"""
from __future__ import annotations

import concurrent.futures
import datetime
import hashlib
import hmac
import ipaddress
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from lannoc_client_sync import ask_device_json, not_this_service
from lannoc_common import KeyedError, Remembered, ip_or_blank, open_url, service_refused, to_float, write_json
from lannoc_router import error_answer

_overview = Remembered(60)
_REGION = re.compile(r"[a-z]{2}(-[a-z]+)+-\d{1,2}")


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


def _ask(service: str, url: str, headers: dict[str, str], detail: Any) -> str:
    """The answer of a cloud API; detail(text) finds the reason in the answer of a refusal."""
    try:
        with open_url(urllib.request.Request(url, headers=headers), 12) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="replace")
        try:
            why = detail(text)
        except Exception:
            why = exc.reason
        raise service_refused(service, exc.code, why) from exc


# ── 1. AWS Signature V4 (EC2 / VPC / Site-to-Site VPN — Zero boto3) ─────────

def _region(value: Any) -> str:
    """The region goes into the host name the signed request is sent to."""
    region = str(value or "").strip().lower() or "eu-north-1"
    if not _REGION.fullmatch(region):
        raise KeyedError("awsErrRegion", "That is not an AWS region. Write it like eu-north-1.")
    return region


def _sigv4_sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _aws_ec2_query(access_key: str, secret_key: str, region: str, action: str) -> ET.Element:
    reg = _region(region)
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
    return ET.fromstring(_ask("AWS", f"https://{host}/?{canonical_qs}", {"x-amz-date": amz_date, "Authorization": auth},
                              lambda text: next(_iter_tag(ET.fromstring(text), "Message")).text))


def _strip_ns(el: ET.Element, tag: str) -> str:
    for ch in el:
        if ch.tag.endswith("}" + tag) or ch.tag == tag:
            return (ch.text or "").strip()
    return ""


def _iter_tag(root: ET.Element, tag: str):
    for el in root.iter():
        if el.tag.endswith("}" + tag) or el.tag == tag:
            yield el


def _child(el: ET.Element, tag: str) -> list[ET.Element]:
    """The items of a list right under el."""
    return [item for ch in el if ch.tag.rsplit("}", 1)[-1] == tag for item in ch if item.tag.rsplit("}", 1)[-1] == "item"]


def _name_tag(el: ET.Element) -> str:
    return next((_strip_ns(tag, "value") for tag in _child(el, "tagSet") if _strip_ns(tag, "key") == "Name"), "")


def fetch_aws_overview(cfg: dict[str, Any], local_cidrs: list[str] | None = None) -> dict[str, Any]:
    if not cfg.get("enabled"):
        return {"enabled": False, "configured": False}
    ak = str(cfg.get("accessKey") or "").strip()
    sk = str(cfg.get("secretKey") or "").strip()
    reg = _region(cfg.get("region"))
    if not ak or not sk:
        return {"enabled": True, "configured": False}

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
    errors: list[dict[str, str]] = []

    def failed(part: str, exc: Exception) -> None:
        errors.append({**error_answer(exc, f"aws {part}"), "part": part})

    try:
        r = _aws_ec2_query(ak, sk, reg, "DescribeVpcs")
        for item in _iter_tag(r, "item"):
            vid = _strip_ns(item, "vpcId")
            if not vid:
                continue
            cidrs = [_strip_ns(a, "cidrBlock") for a in _child(item, "cidrBlockAssociationSet")
                     if next((_strip_ns(c, "state") for c in a if c.tag.endswith("cidrBlockState")), "associated") == "associated"]
            cidrs = list(dict.fromkeys(c for c in (_strip_ns(item, "cidrBlock"), *cidrs) if c))
            ov = [f"{c} ↔ {ln}" for c in cidrs for ln in local_nets if ipaddress.ip_network(c, strict=False).overlaps(ln)]
            vpcs.append({
                "id": vid,
                "name": _name_tag(item),
                "cidr": ", ".join(cidrs),
                "state": _strip_ns(item, "state"),
                "overlaps": ov,
                "consoleUrl": f"https://{reg}.console.aws.amazon.com/vpc/home?region={reg}#VpcDetails:VpcId={vid}",
            })
    except Exception as e:
        failed("vpcs", e)

    try:
        r = _aws_ec2_query(ak, sk, reg, "DescribeVpnConnections")
        for item in _iter_tag(r, "item"):
            vpn_id = _strip_ns(item, "vpnConnectionId")
            if not vpn_id or _strip_ns(item, "state") == "deleted":  # AWS lists a deleted one for a while
                continue
            tunnels = _child(item, "vgwTelemetry")
            vpns.append({
                "id": vpn_id,
                "name": _name_tag(item),
                "state": _strip_ns(item, "state"),
                # "available" only says that the connection exists; whether it carries traffic is in its two tunnels.
                "tunnels": len(tunnels),
                "tunnelsUp": sum(1 for x in tunnels if _strip_ns(x, "status").upper() == "UP"),
                "type": _strip_ns(item, "type") or "ipsec.1",
                "consoleUrl": f"https://{reg}.console.aws.amazon.com/vpc/home?region={reg}#VpnConnectionDetails:VpnConnectionId={vpn_id}",
            })
    except Exception as e:
        failed("vpns", e)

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
                "name": _name_tag(item),
                "type": _strip_ns(item, "instanceType"),
                "state": state,
                "running": state.lower() == "running",
                "privateIp": _strip_ns(item, "privateIpAddress"),
                "publicIp": _strip_ns(item, "ipAddress"),
                "consoleUrl": f"https://{reg}.console.aws.amazon.com/ec2/home?region={reg}#InstanceDetails:instanceId={iid}",
            })
    except Exception as e:
        failed("ec2s", e)

    return {
        "ok": True,
        "enabled": True,
        "configured": True,
        "region": reg,
        "vpcs": vpcs,
        "vpns": vpns,
        "ec2s": ec2s,
        "summary": {
            "vpcs": len(vpcs),
            "vpns": len(vpns),
            "vpnsUp": sum(1 for v in vpns if v["tunnelsUp"]),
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
        return {"enabled": True, "configured": False}

    hdrs = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    tunnels: list[dict[str, Any]] = []
    zones: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    def failed(part: str, exc: Exception) -> None:
        errors.append({**error_answer(exc, f"cloudflare {part}"), "part": part})

    def every(path: str, per_page: int) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for page in range(1, 51):
            url = f"https://api.cloudflare.com/client/v4/{path}{'&' if '?' in path else '?'}per_page={per_page}&page={page}"
            j = json.loads(_ask("Cloudflare", url, hdrs, lambda text: json.loads(text)["errors"][0]["message"]))
            got = j.get("result") or []
            rows += got
            if len(got) < per_page:
                break
        return rows

    if acct:
        try:
            for tun in every(f"accounts/{urllib.parse.quote(acct, safe='')}/cfd_tunnel?is_deleted=false", 100):
                # One connector (cloudflared) opens several connections.
                conns = {c.get("client_id") or i for i, c in enumerate(tun.get("connections") or [])}
                tunnels.append({
                    "id": tun.get("id") or "",
                    "name": tun.get("name") or "",
                    "status": tun.get("status") or "unknown",
                    "healthy": str(tun.get("status") or "").lower() == "healthy",
                    "connectors": len(conns),
                    "dashUrl": f"https://one.dash.cloudflare.com/{urllib.parse.quote(acct, safe='')}/networks/tunnels",
                })
        except Exception as e:
            failed("tunnels", e)

    try:
        for z in every("zones", 50):
            zones.append({
                "id": z.get("id") or "",
                "name": z.get("name") or "",
                "status": z.get("status") or "",
                "plan": (z.get("plan") or {}).get("name") or "",
                "dashUrl": f"https://dash.cloudflare.com/{acct or '_'}/{z.get('name') or ''}",
            })
    except Exception as e:
        failed("zones", e)

    return {
        "ok": True,
        "enabled": True,
        "configured": True,
        "needsAccount": not acct,
        "tunnels": tunnels,
        "zones": zones,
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
            a_cur["region"] = _region(a_in["region"])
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
        ipv4, ipv6 = ip_or_blank(j.get("ip"), 4), ip_or_blank(j.get("ip"), 6)
        org = str(j.get("org") or "")
        if org.startswith("AS"):
            asn = org.split(" ", 1)[0]
        country = str(j.get("country") or "")
        city = str(j.get("city") or "")
    except Exception:
        pass
    if not ipv4:
        try:
            _, raw = _http_req("https://api.ipify.org?format=json", timeout=5.0)
            ipv4 = ip_or_blank(json.loads(raw).get("ip"), 4)
        except Exception:
            pass

    try:
        _, raw6 = _http_req("https://api6.ipify.org?format=json", timeout=4.0)
        ipv6 = ip_or_blank(json.loads(raw6).get("ip"), 6) or ipv6
    except Exception:
        pass

    if ipv4 or ipv6:
        try:
            rdns = socket.gethostbyaddr(ipv4 or ipv6)[0]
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
            write_json(hist_path, history)
        except OSError:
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

_PLUG_HOST = re.compile(r"(?=[a-zA-Z0-9])[a-zA-Z0-9.-]{1,253}(:\d{1,5})?")


def _cycle_shelly(target: str, delay: int) -> dict[str, Any]:
    """The plug switches itself on again. It is asked first which generation it is, so that the command goes out only once."""
    if not _PLUG_HOST.fullmatch(target):
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")

    def ask(path: str) -> dict[str, Any]:
        out = ask_device_json("Shelly", urllib.request.Request(f"http://{target}{path}"), 6.0,
                              refused=lambda: KeyedError("plugErrLocked", "The Shelly plug asks for a password. Z9 Control Center cannot switch a plug that is protected with one."))
        if not isinstance(out, dict):
            raise not_this_service("Shelly")
        return out

    about = ask("/shelly")
    if not ("gen" in about or "type" in about):
        raise not_this_service("Shelly")
    new = int(to_float(about.get("gen")) or 1) >= 2
    ask(f"/rpc/Switch.Set?id=0&on=false&toggle_after={delay}" if new else f"/relay/0?turn=off&timer={delay}")
    return {"ok": True, "kind": "shelly-gen2" if new else "shelly-gen1", "target": target, "delaySec": delay}


def _cycle_ha(saved: dict[str, Any], target: str, delay: int) -> dict[str, Any]:
    from lannoc_dns_ha_truenas import ha_url_and_token  # here: it is imported by files of this area
    if not re.fullmatch(r"(switch|light|input_boolean)\.[a-z0-9_]+", target):
        raise KeyedError("plugErrEntity", "Give the entity of a switch in Home Assistant, for example switch.modem_plug.")
    url, token = ha_url_and_token(saved or {})
    if not url or not token:
        raise KeyedError("errSetUpFirst", "Home Assistant is not set up. Save its address and sign-in details in Settings first.", {"service": "Home Assistant"})

    def call(service: str) -> None:
        req = urllib.request.Request(f"{url}/api/services/{target.partition('.')[0]}/{service}", method="POST", data=json.dumps({"entity_id": target}).encode("utf-8"),
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        ask_device_json("Home Assistant", req, 6.0, refused=lambda: KeyedError("errTokenRefused", "Home Assistant refused the token. Create or copy a new one and save it in Settings.", {"service": "Home Assistant"}))

    call("turn_off")
    time.sleep(delay)
    for left in (3, 2, 1, 0):  # what hangs on the plug stays off until this gets through
        try:
            call("turn_on")
            break
        except KeyedError as exc:
            if not left:
                raise KeyedError("plugErrStaysOff", f"{target} was switched off, but switching it on again failed: {exc} Switch it on by hand.", {"target": target, "detail": str(exc)}) from exc
            time.sleep(2)
    return {"ok": True, "kind": "home-assistant", "target": target, "delaySec": delay}


def power_cycle_plug(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    kind, target = str(body.get("kind") or "shelly").strip().lower(), str(body.get("target") or "").strip()
    delay = max(2, min(30, int(to_float(body.get("delaySec")) or 5)))
    if kind == "shelly":
        return _cycle_shelly(target, delay)
    if kind == "ha":
        return _cycle_ha(saved, target, delay)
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
    aws, cf, cidrs = saved.get("aws") or {}, saved.get("cloudflare") or {}, _local_cidrs(req)

    def both() -> dict[str, Any]:
        jobs = {"aws": lambda: fetch_aws_overview(aws, local_cidrs=cidrs), "cloudflare": lambda: fetch_cloudflare_overview(cf)}
        out: dict[str, Any] = {"ok": True}
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            for name, job in {n: pool.submit(j) for n, j in jobs.items()}.items():
                try:
                    out[name] = job.result()
                except Exception as exc:
                    out[name] = {"enabled": True, "configured": True, **error_answer(exc, name)}
        return out
    req.send(200, _overview.get((aws, cf, cidrs), both, req.query("fresh") == "1"))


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
