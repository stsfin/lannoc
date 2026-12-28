"""The ports where Z9 waits for others: syslog, SNMP traps, NetFlow and decoy ports. They listen on IPv4, and on IPv6 too
while "Enable IPv6 Support" is on. An IPv6 address can often be reached from the internet, so nothing opens there unasked."""
from __future__ import annotations

import socket
import threading
import time
from typing import Any, Callable

from z9_common import ipv6_literal

ANYONE = "0.0.0.0"
_ipv6 = False
_again: dict[str, Callable[[], Any]] = {}  # receiver -> starts it once more as it runs now
_restarting = threading.Lock()
MAX_SENDERS = 20  # new IPv6 senders in a minute that get an alert: one computer may take a new address for every packet
_heard: dict[str, float] = {}
_heard_lock = threading.Lock()


def ipv6_on() -> bool:
    return _ipv6


def running(name: str, start_again: Callable[[], Any] | None) -> None:
    """A receiver tells how it is started again when the switch changes; None: it was stopped."""
    if start_again:
        _again[name] = start_again
    else:
        _again.pop(name, None)


def _restart() -> None:
    with _restarting:
        for name, start in list(_again.items()):
            try:
                start()
            except Exception as exc:  # the others still have to follow
                print(f"[listen] {name} could not be started again: {exc}", flush=True)


def follow(on: bool) -> threading.Thread | None:
    """The switch of the settings. In a thread of its own: the caller holds the lock of the settings, which receivers read."""
    global _ipv6
    if on == _ipv6:
        return None
    _ipv6 = on
    if not _again:
        return None
    th = threading.Thread(target=_restart, daemon=True, name="z9-listen-restart")
    th.start()
    return th


def open_port(kind: int, port: int, prepare: Callable[[socket.socket], Any], host: str = ANYONE) -> socket.socket:
    """A bound socket. prepare sets its options before that. OSError when the port is taken."""
    sock = None
    if _ipv6 and host == ANYONE:
        try:
            sock = socket.socket(socket.AF_INET6, kind)
            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            host = "::"
        except OSError:  # this system has no IPv6
            if sock:
                sock.close()
            sock = None
    sock = sock or socket.socket(socket.AF_INET, kind)
    try:
        prepare(sock)
        sock.bind((host, port))
    except (OSError, OverflowError):
        sock.close()
        raise
    return sock


def close(sock: socket.socket, waiting: threading.Thread | None = None) -> None:
    """On Linux, close() alone leaves the port with the thread that waits on it, which then swallows what still comes."""
    for step in (lambda: sock.shutdown(socket.SHUT_RDWR), sock.close):
        try:
            step()
        except OSError:  # "not connected" is said for UDP, but the waiting thread mostly wakes up all the same
            pass
    # Where it does not, it keeps the port until its timeout, and Linux gives it the IPv4 packets of the next listener.
    if waiting and waiting is not threading.current_thread():
        waiting.join(2)


def worth_an_alert(source: str) -> bool:
    """False for an IPv6 sender when there were too many different ones in the last minute."""
    if ":" not in source:
        return True
    now = time.monotonic()
    with _heard_lock:
        for ip in [ip for ip, at in _heard.items() if now - at >= 60]:
            del _heard[ip]
        if source not in _heard and len(_heard) >= MAX_SENDERS:
            return False
        _heard.setdefault(source, now)
    return True


def sender(addr: Any) -> str:
    """Who sent it. IPv4 comes to an IPv6 socket as ::ffff:192.0.2.1, and fe80:: addresses with the network adapter."""
    ip = str(addr[0]).split("%", 1)[0] if addr else ""
    return ip[7:] if ip.lower().startswith("::ffff:") and "." in ip else ipv6_literal(ip) or ip
