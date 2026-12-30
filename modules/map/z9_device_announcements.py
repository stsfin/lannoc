"""What devices say about themselves on the local network: name, maker and model, for the network scan.

Three ways, all at once: UPnP (a search, then the description that the device offers), Bonjour and Google Cast.
Any device on the network can send anything here. So the texts are cut to a length, they only fill in what is empty,
and the server opens an address only when the device at that address has named it itself."""
from __future__ import annotations

import concurrent.futures
import html
import http.client
import ipaddress
import json
import re
import urllib.parse
from collections.abc import Callable
from typing import Any

import z9_mdns
from z9_ssdp_discovery import _local_ipv4_addresses, discover_ssdp_services

SERVICES = [f"{s}.local" for s in ("_airplay._tcp", "_googlecast._tcp", "_ipp._tcp", "_ipps._tcp", "_hap._tcp", "_smb._tcp")]
_APPLE_MODEL = re.compile(r"^(AppleTV|AudioAccessory|Macmini|MacBook|MacPro|Mac\d|iMac|iPhone|iPad)")
_NO_MAKER = re.compile(r"^(unknown( vendor)?|private / randomized mac)?$", re.IGNORECASE)
MAX_REPLY = 64 * 1024


def _clean(value: Any, limit: int = 64) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", " ", str(value or ""))).strip()[:limit].strip()


def _get(ip: str, port: int, path: str, timeout: float = 2.0) -> str:
    """Straight to the device: no proxy, no redirect, not more than 64 KB. "" when it does not answer properly."""
    conn = http.client.HTTPConnection(ip, port, timeout=timeout)
    try:
        conn.request("GET", path, headers={"Accept": "*/*", "Connection": "close"})
        res = conn.getresponse()
        return res.read(MAX_REPLY).decode("utf-8", errors="replace") if res.status == 200 else ""
    except (OSError, http.client.HTTPException, ValueError):
        return ""
    finally:
        conn.close()


def _own_address(ip: str, location: str) -> tuple[int, str] | None:
    """Port and path of a description, when it is on the device that has named it."""
    try:
        url = urllib.parse.urlsplit(location)
        if url.scheme != "http" or url.hostname != ip:
            return None
        path = (url.path or "/") + (f"?{url.query}" if url.query else "")
        return (url.port or 80, path) if re.fullmatch(r"[\x21-\x7e]+", path) else None
    except ValueError:
        return None


def _upnp_description(ip: str, location: str) -> dict[str, str]:
    where = _own_address(ip, location)
    text = _get(ip, *where) if where else ""
    root = text.split("<deviceList", 1)[0]
    said = {k: _clean(html.unescape(m[1])) if (m := re.search(rf"<{k}>\s*([^<]*?)\s*</{k}>", root)) else ""
            for k in ("deviceType", "friendlyName", "manufacturer", "modelName")}
    if "MediaServer" in said["deviceType"]:
        return {}  # a program on a computer (Plex, Windows Media Player): not the name of the computer
    name = re.sub(r"\s*[\[(-]?\s*" + re.escape(ip) + r"\s*[\])-]?\s*", " ", said["friendlyName"]).strip()
    return {"name": name, "maker": said["manufacturer"], "model": said["modelName"], "type": said["deviceType"]}


def _of_upnp(ip: str, locations: list[str]) -> dict[str, str]:
    for location in locations[:4]:
        said = _upnp_description(ip, location)
        if any(said.get(k) for k in ("name", "maker", "model")):
            kind = said.pop("type")
            said["category"] = next((c for part, c in (("MediaRenderer", "media"), ("ZonePlayer", "media"), ("InternetGatewayDevice", "router"),
                                                       ("WLANAccessPoint", "ap"), ("Printer", "iot"), ("Basic", "")) if part in kind), "")
            return said
    return {}


def _of_bonjour(service: str, name: str, txt: dict[str, str]) -> dict[str, str]:
    kind = service.split(".", 1)[0]
    if kind == "_googlecast":
        model = _clean(txt.get("md"))
        google = bool(re.match(r"(chromecast|google|nest)", model, re.IGNORECASE))
        return {"name": _clean(txt.get("fn")), "maker": "Google" if google else "", "model": model, "category": "google" if google else "media"}
    if kind == "_airplay":
        model = _clean(txt.get("model"))
        apple = bool(_APPLE_MODEL.match(model))
        computer = apple and not re.match(r"AppleTV|AudioAccessory", model)
        return {"name": _clean(name), "maker": "Apple" if apple else _clean(txt.get("manufacturer")), "model": model, "category": "pc" if computer else "media"}
    if kind in ("_ipp", "_ipps"):
        return {"name": _clean(name), "maker": _clean(txt.get("usb_mfg")), "model": _clean(txt.get("ty") or txt.get("usb_mdl")), "category": "iot"}
    if kind == "_hap":
        return {"name": _clean(name), "maker": "", "model": _clean(txt.get("md")), "category": "iot"}
    return {"name": _clean(name), "maker": "", "model": "", "category": ""}


def _of_cast(ip: str) -> dict[str, str]:
    """A Google Cast device that Bonjour did not hear: some access points hold such messages back."""
    try:
        said = json.loads(_get(ip, 8008, "/setup/eureka_info?params=name,device_info", 1.0) or "{}")
    except ValueError:
        return {}
    if not isinstance(said, dict) or not isinstance(said.get("name"), str):
        return {}
    info = said["device_info"] if isinstance(said.get("device_info"), dict) else {}
    return {**_of_bonjour("_googlecast", "", {"fn": said["name"], "md": str(info.get("model_name") or "")}), **({"maker": _clean(info["manufacturer"])} if info.get("manufacturer") else {})}


def _join(parts: list[dict[str, str]]) -> dict[str, str]:
    """The first that says something counts, for each of name, maker, model and category."""
    return {k: next((p[k] for p in parts if p.get(k)), "") for k in ("name", "maker", "model", "category")}


def hear(network: ipaddress.IPv4Network, own: set[str] | None = None) -> dict[str, dict[str, str]]:
    """{ip: {"name", "maker", "model", "category"}}. Nothing when this server is not in that network: such messages do not leave it."""
    own = {ip for ip in (_local_ipv4_addresses() if own is None else own) if ipaddress.ip_address(ip) in network}
    if not own:
        return {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=16, thread_name_prefix="heard") as pool:
        bonjour = pool.submit(z9_mdns.browse, SERVICES, 2.0, own)
        try:
            upnp = {d["ip"]: d["locations"] for d in discover_ssdp_services(2.0)}
        except Exception:  # no way to send it from this server; Bonjour may still work
            upnp = {}
        described = {ip: pool.submit(_of_upnp, ip, where) for ip, where in list(upnp.items())[:256]}
        said: dict[str, list[tuple[int, dict[str, str]]]] = {}
        for d in bonjour.result():
            rank = next((i for i, s in enumerate(("_googlecast", "_airplay", "_ipp", "", "_hap", "_smb")) if s and d["service"].startswith(s)), 9)
            said.setdefault(d["ip"], []).append((rank, _of_bonjour(d["service"], d["name"], d["txt"])))
        for ip, f in described.items():
            said.setdefault(ip, []).append((3, f.result()))
    out = {}
    for ip, parts in said.items():
        joined = _join([p for _, p in sorted(parts, key=lambda x: x[0])])
        if any(joined.values()) and ip not in own and ipaddress.ip_address(ip) in network:
            out[ip] = joined
    return out


def _maker_and_model(said: dict[str, str]) -> str:
    """For the field *Vendor / Model*. Many devices have the maker in the name of the model."""
    maker, model = said["maker"], said["model"]
    return model if maker and model.lower().startswith(maker.lower()) else f"{maker} {model}".strip()


def fill_in(heard: dict[str, dict[str, str]], nodes: list[dict[str, Any]], new_devices: list[dict[str, Any]],
            ask_cast: Callable[[str], dict[str, str]] = _of_cast) -> None:
    """Adds what was heard to the devices of a scan. What is there already stays, above all what a person wrote."""
    quiet = [ip for d in new_devices if not d.get("randomized") for ip in (d.get("ips") or [])[:1] if ip not in heard][:64]
    with concurrent.futures.ThreadPoolExecutor(max_workers=32, thread_name_prefix="cast") as pool:
        heard = {**heard, **{ip: said for ip, said in zip(quiet, pool.map(ask_cast, quiet)) if said}}
    if not heard:
        return
    for dev in new_devices:
        said = next((heard[ip] for ip in dev.get("ips") or [] if ip in heard), None)
        if not said:
            continue
        dev["hostname"] = dev.get("hostname") or said["name"]
        if _NO_MAKER.match(str(dev.get("vendor") or "")):
            dev["vendor"] = _maker_and_model(said) or dev.get("vendor") or ""
        for key in ("model", "category"):
            if said[key]:
                dev[key] = said[key]
    for node in nodes:
        ips = node.get("ips") or []
        said = heard.get(ips[0]) if ips else None
        if not said or node.get("source") == "remote-probe":  # another site may use the same addresses
            continue
        if said["model"] and not node.get("model"):
            node["model"] = said["model"]
        if _NO_MAKER.match(str(node.get("vendor") or "")):
            node["vendor"] = _maker_and_model(said) or node.get("vendor") or ""
