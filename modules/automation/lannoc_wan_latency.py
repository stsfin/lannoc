#!/usr/bin/env python3
"""
Rolling 120-sample gateway/WAN/DNS latency & jitter monitor for Z9 Control Center.
Extracted from modules/automation/lannoc_ops.py (zero-dependency Python 3.12 stdlib).
"""

from __future__ import annotations

import collections
import concurrent.futures
import socket
import threading
import time
from typing import Any, Callable

from lannoc_common import local_now_iso as _now_iso
from lannoc_diagnostics import run_ping_burst, validate_ipv4


class WanLatencyMonitor:
    """Thread-safe rolling 120-sample monitor for gateway ping, WAN ping, and DNS timing."""

    WAN_TARGET = "1.1.1.1"
    DNS_TEST_HOST = "cloudflare.com"
    FRESH_SECONDS = 300

    def __init__(
        self,
        enabled_getter: Callable[[], bool],
        gateway_getter: Callable[[], str],
        max_samples: int = 120,
    ) -> None:
        self._enabled_getter = enabled_getter
        self._gateway_getter = gateway_getter
        self._history: collections.deque[dict[str, Any]] = collections.deque(maxlen=max(1, int(max_samples)))
        self._sampled_at = 0.0
        self._data_lock = threading.Lock()
        self._sample_lock = threading.Lock()

    @staticmethod
    def _measure_dns(host: str) -> float | None:
        t0 = time.monotonic()
        try:
            socket.getaddrinfo(host, 443)
            return round((time.monotonic() - t0) * 1000.0, 2)
        except OSError:
            return None

    @staticmethod
    def _safe_ping_3(ip: str) -> dict[str, Any]:
        try:
            return run_ping_burst(ip, count=3, timeout_sec=1, interval_sec=0.2)
        except Exception:  # not measured, which is not the same as all lost
            return {"avgMs": None, "jitterMs": None, "lossPct": None}

    def sample_now(self) -> dict[str, Any]:
        with self._sample_lock:
            gw_raw = ""
            try:
                gw_raw = self._gateway_getter() or ""
            except Exception:
                gw_raw = ""
            try:
                gw_ip = validate_ipv4(gw_raw)
            except ValueError:
                gw_ip = ""

            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                fut_gw = pool.submit(self._safe_ping_3, gw_ip) if gw_ip else None
                fut_wan = pool.submit(self._safe_ping_3, self.WAN_TARGET)
                fut_dns = pool.submit(self._measure_dns, self.DNS_TEST_HOST)
                gw_res = fut_gw.result() if fut_gw else {}
                wan_res = fut_wan.result()
                dns_ms = fut_dns.result()

            sample = {
                "ts": _now_iso(),
                "gwIp": gw_ip,
                "gwMs": gw_res.get("avgMs"),
                "gwLossPct": gw_res.get("lossPct"),
                "wanTarget": self.WAN_TARGET,
                "wanMs": wan_res.get("avgMs"),
                "wanJitterMs": wan_res.get("jitterMs"),
                "wanLossPct": wan_res.get("lossPct"),
                "dnsMs": dns_ms,
            }
            with self._data_lock:
                self._history.append(sample)
                self._sampled_at = time.monotonic()
            return dict(sample)

    def snapshot(self) -> dict[str, Any]:
        """The latest sample with `internetMs` and `lossPct` keys, or {} when it is too old to stand for now."""
        with self._data_lock:
            fresh = self._history and time.monotonic() - self._sampled_at < self.FRESH_SECONDS
            current = dict(self._history[-1]) if fresh else None
        if not current:
            return {}
        return {
            **current,
            "internetMs": current.get("wanMs"),
            "lossPct": current.get("wanLossPct"),
        }

    def get_status(self, refresh: bool = False) -> dict[str, Any]:
        enabled = bool(self._enabled_getter())
        with self._data_lock:
            has_current = len(self._history) > 0
        if refresh or (enabled and not has_current):
            self.sample_now()

        with self._data_lock:
            hist = [dict(s) for s in self._history]
            current = dict(hist[-1]) if hist else None
        return {
            "ok": True,
            "enabled": enabled,
            "current": current,
            "history": hist,
        }


def _route_status(req: Any) -> None:
    try:
        req.send(200, req.service("wan_latency").get_status(refresh=req.query("refresh").strip().lower() in ("1", "true", "yes", "on")))
    except Exception as exc:
        req.service("log")(f"WAN latency error: {exc}")
        req.send(500, {"ok": False, "error": str(exc)})


ROUTES = [
    ("GET", "/api/wan-latency", _route_status, None),
]
