"""IPv6 in a scan: which devices of the map answer over IPv6, and which addresses they have. Only with "Enable IPv6 Support" on.

A /64 has too many addresses to try one after the other. So everybody on the network is called at once (ff02::1), and the
neighbour table of the system then says which address belongs to which MAC address."""
from __future__ import annotations

import concurrent.futures
import ipaddress
import re
import subprocess
import sys
from typing import Any, Callable

from z9_common import clean_mac, node_macs
from z9_ping_matrix import icmp_ms

MAX_ADDRESSES = 512   # of all devices together, in one scan
MAX_PER_DEVICE = 8    # phones and laptops make themselves a new address every day


def is_on(settings: dict[str, Any]) -> bool:
    prefs = settings.get("uiPreferences")
    return isinstance(prefs, dict) and prefs.get("ipv6Enabled") is True


def forget(topo: dict[str, Any]) -> None:
    """The switch is off: what the scans found goes away. The addresses that were typed stay."""
    for n in topo.get("nodes") or []:
        if isinstance(n, dict):
            n.pop("ipv6Found", None)
            n.pop("ipv6SeenAt", None)


def _run(cmd: list[str], timeout: float = 5.0) -> str:
    """What the program prints, "" when this system does not have it."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout or ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _address(text: Any) -> str:
    """An IPv6 address that other networks could reach too, in its short form. "" for anything else, also fe80::."""
    try:
        ip = ipaddress.IPv6Address(str(text or "").strip().split("%", 1)[0].split("/", 1)[0])
    except ValueError:
        return ""
    return "" if ip.is_link_local or ip.is_multicast or ip.is_loopback or ip.is_unspecified or ip.ipv4_mapped else str(ip)


def _own_on_windows(text: str) -> list[tuple[str, str]]:
    """The words of ipconfig are translated. But every adapter starts at the left edge, and only its fe80:: address has the
    number of the adapter behind it."""
    found: list[tuple[str, str]] = []
    for block in re.split(r"\n(?=\S)", text.replace("\r", "")):
        number = re.search(r"\bfe80:[0-9a-f:]*%(\d+)", block, re.I)
        if number:
            words = [line.rsplit(" ", 1)[-1] for line in block.splitlines()[1:]]
            found += [(ip, number[1]) for ip in map(_address, words) if ip]
    return found


def own_addresses(platform: str = sys.platform) -> list[tuple[str, str]]:
    """(address, network adapter) of this server. Windows has numbers for the adapters."""
    if platform == "win32":
        return _own_on_windows(_run(["ipconfig"]))
    out, found, adapter = _run(["ifconfig"] if platform == "darwin" else ["ip", "-6", "-o", "addr", "show"]), [], ""
    for line in out.splitlines():
        if platform == "darwin":
            if m := re.match(r"(\S+): ", line):
                adapter = m[1]
            m = re.search(r"\binet6 (\S+)", line)
        else:
            if m := re.match(r"\d+:\s+(\S+?)(?:@\S+)?\s", line):
                adapter = m[1]
            m = re.search(r"\binet6 (\S+)", line)
        if m and adapter and _address(m[1]):
            found.append((_address(m[1]), adapter))
    return found


def call_everybody(platform: str = sys.platform) -> None:
    """Every device that hears this answers to the address it came from, and so lands in the neighbour table with its own
    address in the same network."""
    how = {"darwin": ["ping6", "-c", "2", "-S"], "win32": ["ping", "-6", "-n", "2", "-w", "1000", "-S"]}.get(platform, ["ping", "-6", "-c", "2", "-W", "1", "-I"])
    calls = [[*how, ip, f"ff02::1%{dev}"] for ip, dev in own_addresses(platform)[:8]]
    if calls:
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(calls)) as pool:
            list(pool.map(_run, calls))


def parse_neighbours(text: str) -> dict[str, str]:
    """address -> MAC, from "ip -6 neigh show" (Linux), "ndp -an" (macOS) or "netsh interface ipv6 show neighbors" (Windows).
    The words for the state are translated on Windows, so only the two addresses in a line count."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        words = line.split()
        ip = _address(words[0]) if words else ""
        if not ip or words[-1] in ("FAILED", "INCOMPLETE"):
            continue
        for w in words[1:]:
            parts = re.split(r"[:-]", w)
            mac = clean_mac(":".join(p.zfill(2) for p in parts)) if len(parts) == 6 else ""  # macOS writes 0:1c:42:0:0:8
            if mac:
                out[ip] = mac
                break
    return out


def neighbours(platform: str = sys.platform) -> dict[str, str]:
    return parse_neighbours(_run({"win32": ["netsh", "interface", "ipv6", "show", "neighbors"], "darwin": ["ndp", "-an"]}.get(platform, ["ip", "-6", "neigh", "show"])))


def _typed(node: dict[str, Any]) -> list[str]:
    raw = node.get("ipv6")
    return [a for a in map(_address, [*(raw if isinstance(raw, list) else [raw]), *(node.get("ips") or [])]) if a]


def _tell_new(new: list[dict[str, Any]], by_mac: dict[str, list[str]], answered: dict[str, float], now_iso: str, maker: Callable[[str], tuple[str, Any]]) -> None:
    """Devices that are not on the map: their IPv6 addresses, and an entry of their own for those without IPv4."""
    listed = {d["mac"]: d for d in new if d.get("mac")}
    for mac, ips in by_mac.items():
        here = [ip for ip in ips if ip in answered][:MAX_PER_DEVICE]
        if not here:
            continue
        if mac not in listed:
            vendor, info = maker(mac)
            listed[mac] = {"mac": mac, "ips": [], "vendor": vendor, "randomized": mac[1] in "26AE", "hostname": "",
                           "pingMs": int(round(min(answered[ip] for ip in here))), "seenAt": now_iso, **({} if info is None else {"macInfo": info})}
            new.append(listed[mac])
        listed[mac]["ipv6"] = here


def sync_on_scan(topo: dict[str, Any], now_iso: str, new: list[dict[str, Any]], maker: Callable[[str], tuple[str, Any]]) -> set[str]:
    """Pings the IPv6 addresses of the devices and writes down new ones. Gives the ids of the devices that answered, and adds
    the devices nobody knows to new. maker: (name, details) of who made a network card."""
    call_everybody()
    by_mac: dict[str, list[str]] = {}
    for ip, mac in neighbours().items():
        by_mac.setdefault(mac, []).append(ip)
    nodes = [n for n in topo.get("nodes") or [] if isinstance(n, dict) and n.get("id")]
    ask: dict[str, list[str]] = {}
    known: set[str] = set()
    for n in nodes:
        heard = [ip for mac in node_macs(n) for ip in by_mac.get(mac, [])]
        for mac in node_macs(n):
            known.add(mac)
        ask[n["id"]] = list(dict.fromkeys([*_typed(n), *heard, *(a for a in map(_address, n.get("ipv6Found") or []) if a)]))
    typed_ones = {ip for ips in ask.values() for ip in ips}  # an address on the map belongs to its device, also without a MAC
    strangers = {mac: ips for mac, ips in by_mac.items() if mac not in known and not typed_ones.intersection(ips)}
    todo = list(dict.fromkeys(ip for ips in [*ask.values(), *strangers.values()] for ip in ips))[:MAX_ADDRESSES]
    if not todo:
        return set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=48) as pool:
        answered = {ip: ms for ip, ms in zip(todo, pool.map(lambda ip: icmp_ms(ip, 1.0), todo)) if ms is not None}
    _tell_new(new, strangers, answered, now_iso, maker)
    seen: set[str] = set()
    for n in nodes:
        here = [ip for ip in ask[n["id"]] if ip in answered]
        if not here:
            continue
        seen.add(n["id"])
        typed = _typed(n)
        found = [ip for ip in here if ip not in typed][:MAX_PER_DEVICE]
        if found:
            n["ipv6Found"] = found
        n["ipv6SeenAt"] = n["lastSeen"] = now_iso
        if not n.get("ips"):
            n["pingMs"] = int(round(min(answered[ip] for ip in here)))
    return seen
