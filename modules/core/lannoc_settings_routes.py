"""Reading and saving the settings. What is shown (never a password or key) and how a change is applied is decided in
serve_map.py, which holds the settings and the clients that use them."""
from __future__ import annotations

from typing import Any

from lannoc_router import error_answer


def _route_get(req: Any) -> None:
    req.send(200, req.service("shown_settings")())


def _route_save(req: Any) -> None:
    try:
        body = req.http._read_json_body(allow_empty=True)
        if not isinstance(body, dict):
            req.send(400, {"ok": False, "error": "Invalid settings JSON"})
            return
        req.send(200, req.service("save_runtime_settings")(body))
    except ValueError as exc:
        req.send(400, error_answer(exc, "POST /api/settings"))
    except Exception as exc:
        req.service("log")(f"Settings update error: {exc}")
        req.send(500, error_answer(exc, "POST /api/settings"))


ROUTES = [
    ("GET", "/api/settings", _route_get, None),
    ("POST", "/api/settings", _route_save, None),
]
