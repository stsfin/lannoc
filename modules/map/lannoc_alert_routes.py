"""Z9 Control Center: map alert API routes (/api/alerts/*).

The alert history and acknowledging an alert (lannoc_history.py), sending a test alert with the settings typed in the
card, and the network digest (lannoc_alerts.py sends both). Sign-in and the admin check of the POST routes run in serve_map
before the router.
"""
from __future__ import annotations

import datetime
from typing import Any

from lannoc_ops import build_digest_summary

_TEST_KEYS = ("provider", "webhookUrl", "clearWebhookUrl", "telegramChatId", "authToken", "clearAuthToken")


def _route_history(req: Any) -> None:
    hist = req.service("history")
    req.send(200, {"ok": True, "alerts": hist.get_alerts(100), "serviceHistory": hist.get_service_history()})


def _route_digest(req: Any) -> None:
    try:
        msg = build_digest_summary(req.topology(), req.service("wan_latency").snapshot())
        now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        req.service("alerts").notify("digest", "digest", "LanMap Homelab Digest", msg, now_iso)
        req.send(200, {"ok": True, "summary": msg})
    except Exception as exc:
        req.send(200, {"ok": False, "error": str(exc)})


def _route_test(req: Any) -> None:
    body = req.http._read_json_body(allow_empty=True)
    if not isinstance(body, dict):
        req.send(400, {"ok": False, "error": "Invalid alerts JSON"})
        return
    override = body["alerts"] if isinstance(body.get("alerts"), dict) else (body if any(k in body for k in _TEST_KEYS) else None)
    ok, detail = req.service("alerts").send_test_alert(override)
    req.send(200 if ok else 400, {"ok": True, "detail": detail} if ok else {"ok": False, "error": detail})


def _route_ack(req: Any) -> None:
    try:
        aid = str(req.body(allow_empty=True).get("id") or "").strip()
        ok = req.service("history").acknowledge_alert(aid) if aid else False
        req.send(200 if ok else 404, {"ok": ok})
    except ValueError as exc:
        req.send(400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        req.send(500, {"ok": False, "error": str(exc)})


ROUTES = [
    ("GET", "/api/alerts/history", _route_history, None),
    ("POST", "/api/alerts/digest", _route_digest, None),
    ("POST", "/api/alerts/test", _route_test, None),
    ("POST", "/api/alerts/ack", _route_ack, None),
]
