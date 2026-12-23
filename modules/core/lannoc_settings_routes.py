"""Reading and saving the settings. What is shown (never a password or key) and how a change is applied is decided in
serve_map.py, which holds the settings and the clients that use them."""
from __future__ import annotations

from typing import Any

from lannoc_router import error_answer


# Where the devices and services are and who signs in there: for those who may change the settings.
_DETAILS = frozenset((
    "settingsPath", "host", "url", "user", "baseUrl", "clientId", "folderId", "orgId", "siteId", "webhookMasked", "telegramChatId", "apiKeyPrefix",
    "dnsBlockerUrl", "dnsBlockerUser", "prusaHost", "truenasHost", "windowsHost", "windowsUser", "lastError",
    "devices", "switches", "queries", "windowsServers", "lastProblems",
))


def _without_details(shown: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, val in shown.items():
        if key in _DETAILS:
            out[key] = [] if isinstance(val, list) else ""
        else:
            out[key] = _without_details(val) if isinstance(val, dict) and key != "uiPreferences" else val
    return out


def _route_get(req: Any) -> None:
    shown = req.service("shown_settings")()
    req.send(200, shown if req.is_admin() else {**_without_details(shown), "limited": True})  # the page asks again after a sign-in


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
