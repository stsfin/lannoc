"""The speed test of Z9 Companion, made by this server (/api/v64/android-companion/speedtest).

It is the same test as under *Stats*, with the same history: it measures the internet line of the server, not the phone's connection."""
from __future__ import annotations

from typing import Any

from z9_companion_scan import map_reader
from z9_speedtest_tracker import SOURCE
from z9_wan_speedtest import run_speedtest


def _route_run(req: Any) -> None:
    """Measure the internet line of the server for a paired phone."""
    if not map_reader(req, admin=True):
        return
    res = run_speedtest(req.data_dir, source="companion", saved_settings=req.settings())
    if not res.get("ok"):  # 200: some proxies replace the text of an error by a page of their own
        req.send(200, {"ok": False, "error_key": str(res.get("error_key") or ""), "error": str(res.get("error") or "")})
        return
    rec = res["result"]
    req.send(200, {"ok": True, "source": SOURCE if rec.get("source") == SOURCE else "z9",
                   "downMbps": rec.get("down_mbps"), "upMbps": rec.get("up_mbps"), "latencyMs": rec.get("idle_ms")})


# HTTP routes (modules/core/z9_router.py). "public": it checks the token of the phone
ROUTES = [("POST", "/api/v64/android-companion/speedtest", _route_run, None, "public")]
