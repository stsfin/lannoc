"""Feature router: sends API requests to the feature that owns them.

A feature module declares its routes in a ROUTES list:

    ROUTES = [
        # method, path, handler, module switch (or None for always on)
        ("GET",  "/api/v87/dns/state",     route_state,     "dns_zones"),
        ("POST", "/api/v87/dns/zone/save", route_zone_save, "dns_zones"),
    ]

A path that ends in "*" matches every path starting with what comes before it.
A handler takes one argument, a Request, and answers through it.

serve_map.py calls Router.dispatch() after its login, admin-PIN and permission gates, so those
gates still apply to every route here exactly as before. What the router adds is the module
switch: a route whose module is switched off answers 403 with error_key "moduleDisabled".

See docs/MODULE-LAYOUT.md (section 5) and docs/MODULE-SPLIT-PLAN.md.
"""
from __future__ import annotations

import re
import sys
import traceback
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any, Callable, Iterable

from z9_common import KeyedError

METHODS = ("GET", "POST")


# What int("abc") and float("abc") say.
_NOT_A_NUMBER = re.compile(r"invalid literal for int|could not convert string to float|cannot convert float|int\(\) argument|float\(\) argument")
# A path on this server. Not the path of a web address: "https://nas.example/data/x" may stay.
_OS_PATH_RE = re.compile(r"(?<!\w)[A-Za-z]:\\|(?<![\w.:/\]-])/(?:etc|var|home|root|tmp|usr|opt|app|data|Users|Windows)/")
_SERVER_FAULT_MSG = {"ok": False, "error_key": "errServerLog", "error": "The server could not process this request. The server log has the details."}


def error_answer(exc: Exception, where: str) -> dict[str, Any]:
    """What the caller gets when a handler raised. Call it inside the except block."""
    if callable(getattr(exc, "refusal", None)):  # KeyedError, NumberError
        return exc.refusal()
    if isinstance(exc, (ValueError, TypeError, OverflowError)) and _NOT_A_NUMBER.match(str(exc)):
        return {"ok": False, "error_key": "errNotANumber", "error": "A number in the request is not valid."}
    if isinstance(exc, (TypeError, AttributeError, KeyError, IndexError)):  # Python's own words help nobody but the log
        print(f"[{where}] {traceback.format_exc()}", file=sys.stderr, flush=True)
        return dict(_SERVER_FAULT_MSG)
    msg = str(exc)
    if _OS_PATH_RE.search(msg):
        print(f"[{where}] {traceback.format_exc()}", file=sys.stderr, flush=True)
        return dict(_SERVER_FAULT_MSG)
    return {"ok": False, "error": msg}


@dataclass(frozen=True)
class Route:
    method: str
    path: str  # without the trailing "*" for prefix routes
    handler: Callable[["Request"], None]
    module: str | None
    prefix: bool
    feature: str  # the module that declared it, for error messages and the route inventory
    perm: str | None = None  # optional permission declared right next to the route (e.g. "admin", "map:write", "public")


class Request:
    """What a feature handler gets: the request and the ways to answer it.

    Features use this instead of touching the HTTP handler or serve_map directly."""

    def __init__(self, http: Any, method: str, path: str, qs: dict[str, list[str]], data_dir: Path,
                 services: dict[str, Callable[..., Any]]) -> None:
        self.http = http
        self.method = method
        self.path = path
        self.qs = qs
        self.data_dir = data_dir
        self._services = services
        self._sent = False

    @property
    def headers(self) -> Any:
        return self.http.headers

    def body(self, allow_empty: bool = False) -> dict[str, Any]:
        """The JSON body; raises on a malformed, non-object, or (unless allow_empty) missing body."""
        data = self.http._read_json_body(allow_empty=allow_empty)
        if data is None and allow_empty:
            return {}
        if not isinstance(data, dict):
            raise KeyedError("errJsonObject", "Request body must be a JSON object.")
        return data

    def send(self, status: int, payload: Any) -> None:
        if self._sent:
            return
        self._sent = True
        self.http._send_json(status, payload)

    def send_result(self, res: dict[str, Any], fail_status: int = HTTPStatus.BAD_REQUEST) -> None:
        """200 when res["ok"] is true, otherwise fail_status."""
        self.send(HTTPStatus.OK if res.get("ok") else fail_status, res)

    def send_bytes(self, status: int, content_type: str, data: bytes, headers: dict[str, str] | None = None) -> None:
        """A non-JSON answer (HTML, PDF, images). Delegates to serve_map._send_bytes when available
        so CORS/security headers and broken-pipe handling match the rest of the server."""
        if self._sent:
            return
        self._sent = True
        if hasattr(self.http, "_send_bytes"):
            self.http._send_bytes(status, content_type, data, headers)
            return
        try:
            self.http.send_response(status)
            self.http.send_header("Content-Type", content_type)
            for k, v in (headers or {}).items():
                self.http.send_header(k, v)
            self.http.send_header("Content-Length", str(len(data)))
            self.http.send_header("Cache-Control", "no-store")
            self.http.end_headers()
            if data:
                self.http.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def query(self, name: str, default: str = "") -> str:
        """First value of a query-string parameter."""
        return str((self.qs.get(name) or [default])[0])

    def settings(self) -> dict[str, Any]:
        """The saved settings, read under serve_map's settings lock."""
        return self._services["read_settings"]()

    def update_settings(self, mutator: Callable[[dict[str, Any]], Any]) -> Any:
        """Read, mutate, and atomically write settings.json under serve_map's settings lock."""
        return self._services["update_settings"](mutator)

    def topology(self) -> dict[str, Any]:
        """Current live topology dictionary."""
        return self._services["load_topology"]()

    def topology_path(self) -> Path:
        """Path to serve_map's topology.json."""
        fn = self._services.get("topology_path")
        return fn() if fn else (self.data_dir / "topology.json")

    def service(self, name: str) -> Any:
        """Read a shared server service registered in serve_map.ROUTER."""
        if name not in self._services:
            raise KeyError(f"Unknown router service: {name!r}")
        fn = self._services[name]
        return fn() if callable(fn) else fn

    def alert_callback(self) -> Callable[..., Any] | None:
        """serve_map's alert dispatcher (kind, node_id, title, message, ts), for features that raise alerts."""
        return self._services.get("notify_alert")

    def is_admin(self) -> bool:
        """An administrator asks: a user who may change settings, an API key, or a session of an emergency code or the old Admin PIN.
        For GET answers with details."""
        check = getattr(self.http, "_report_admin_ok", None)
        return bool(check()) if check else False

    def actor(self, step_up: dict[str, Any] | None = None) -> str:
        return self.http._rmm_actor(step_up)

    def group(self, requested: str | None = None) -> str:
        """The RMM user group of the caller (serve_map._rmm_group), for features that check RMM roles. requested
        picks a role instead of the X-Z9-Rmm-Group header; the server still decides whether the caller may."""
        return self.http._rmm_group() if requested is None else self.http._rmm_group(requested)

    def step_up_available(self) -> bool:
        """True on every server that has been set up: each administrator has a PIN, a password or single sign-on to confirm with."""
        return bool(self._services["step_up_available"]())

    def step_up_needed(self) -> bool:
        """Whether this route asks for a fresh confirmation: step-up is set up, and the administrator has not switched it off for it."""
        if not self.step_up_available():
            return False
        from z9_stepup_policy import routes_without_stepup
        return self.path not in routes_without_stepup(self.data_dir)

    def pin_ok(self, pin: str) -> bool:
        """True when pin is the PIN of the account that asks, in a browser that knows it, and otherwise its password. On a server from
        before accounts, who is signed in with the Admin PIN confirms with that. The caller is signed in, perhaps with a small role,
        so guesses are limited like at the sign-in (a KeyedError)."""
        if not pin:
            return False
        from z9_account_pin import check_here, confirm_with, own_pin
        kind = confirm_with(self)
        if kind == "pin":
            check_here(self, own_pin(self), pin)
            return True
        if kind == "password":
            from z9_my_account import check_own_password
            check_own_password(self, self.settings(), self.actor(), pin)
            return True
        throttle, key = self.service("sign_in")["throttle"], "step-up:" + self.http._client_key()
        wait = throttle.begin(key)
        if wait:
            raise KeyedError("authTooManyAttempts", f"Too many attempts. Try again in {wait} s.", {"s": wait})
        ok = bool(self._services["verify_admin_pin"](str(pin)))
        if ok:
            throttle.success(key)
        return ok

    def _own_step_up(self, body: dict[str, Any]) -> dict[str, Any] | None:
        """The step-up token of the request (header or body), when it is fresh and was given to the user who asks."""
        token = str(self.headers.get("X-Z9-StepUp-Token") or body.get("step_up_token") or "")
        return self._services["verify_step_up"](token, self.actor()) if token else None

    def check_step_up(self, body: dict[str, Any], allow_pin: bool = False) -> dict[str, Any] | None:
        """The fresh step-up token of the request (header or body), or None. With allow_pin, the PIN in the
        body's "pin" also passes and gives {"pin": True}. API tokens stay closed unless allow_step_up is True."""
        api_tok = getattr(self.http, "_api_token", None)
        if isinstance(api_tok, dict):
            if api_tok.get("allow_step_up"):
                return {"operator": f"API Token: {api_tok.get('name', 'token')}", "via": "api_token"}
            return None
        stp = self._own_step_up(body)
        if stp:
            return stp
        if allow_pin and self.pin_ok(str(body.get("pin") or "")):
            return {"pin": True}
        return None

    def require_step_up(self, body: dict[str, Any], message: str, error_key: str) -> tuple[bool, dict[str, Any] | None]:
        """Checks the step-up token when this route needs one.

        Returns (True, token or None) to go on, or (False, None) after answering 403."""
        if not self.step_up_needed():
            return True, None
        stp = self.check_step_up(body)
        if not stp:
            self.send(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error_key": error_key, "error": message})
            return False, None
        return True, stp


class Router:
    def __init__(self, data_dir: Callable[[], Path], module_enabled: Callable[[Path, str], bool],
                 services: dict[str, Callable[..., Any]] | None = None,
                 enforced_modules: Iterable[str] | None = None) -> None:
        """data_dir is called per request (tests and serve_map may change DATA_DIR at runtime).

        enforced_modules: the switches that close their routes when off. None enforces every switch.
        A route may name a switch that is not enforced yet; it then stays open, as it was before."""
        self._data_dir = data_dir
        self._module_enabled = module_enabled
        self._enforced = None if enforced_modules is None else frozenset(enforced_modules)
        self._services = dict(services or {})
        self._exact: dict[tuple[str, str], Route] = {}
        self._prefix: list[Route] = []

    def add(self, feature: Any) -> None:
        """Registers every route in feature.ROUTES."""
        name = getattr(feature, "__name__", str(feature))
        for entry in getattr(feature, "ROUTES"):
            if len(entry) == 5:
                method, path, handler, module, perm = entry
            elif len(entry) == 4:
                method, path, handler, module = entry
                perm = None
            else:
                raise ValueError(f"{name}: route tuple must have 4 or 5 items, got {len(entry)}")
            method = str(method).upper()
            if method not in METHODS:
                raise ValueError(f"{name}: unsupported method {method!r} for {path}")
            if not str(path).startswith("/"):
                raise ValueError(f"{name}: path must start with '/': {path!r}")
            if not callable(handler):
                raise ValueError(f"{name}: handler for {method} {path} is not callable")
            prefix = path.endswith("*")
            route = Route(method, path[:-1] if prefix else path, handler, module, prefix, name, perm=perm)
            if prefix:
                if any(r.method == method and r.path == route.path for r in self._prefix):
                    raise ValueError(f"{name}: {method} {path} is registered twice")
                self._prefix.append(route)
                self._prefix.sort(key=lambda r: len(r.path), reverse=True)  # longest prefix wins
            else:
                key = (method, path)
                if key in self._exact:
                    raise ValueError(f"{name}: {method} {path} is already registered by {self._exact[key].feature}")
                self._exact[key] = route

    def enforces(self, module: str | None) -> bool:
        return bool(module) and (self._enforced is None or module in self._enforced)

    def permission_for(self, method: str, path: str) -> str | None:
        r = self.match(method.upper(), path)
        return r.perm if r is not None else None

    def routes(self) -> list[Route]:
        return list(self._exact.values()) + list(self._prefix)

    def match(self, method: str, path: str) -> Route | None:
        route = self._exact.get((method, path))
        if route:
            return route
        for r in self._prefix:
            if r.method == method and path.startswith(r.path):
                return r
        return None

    def dispatch(self, http: Any, method: str, path: str, qs: dict[str, list[str]] | None = None) -> bool:
        """Answers the request if a feature owns it. Returns False to fall through to the legacy chain."""
        route = self.match(method, path)
        if route is None:
            return False
        data_dir = self._data_dir()
        if self.enforces(route.module) and not self._module_enabled(data_dir, route.module):
            http._send_json(HTTPStatus.FORBIDDEN, {
                "ok": False, "module_disabled": True, "module": route.module,
                "error_key": "moduleDisabled", "error": "This module is turned off in Settings.",
            })
            return True
        req = Request(http, method, path, qs or {}, data_dir, self._services)
        try:
            route.handler(req)
        except Exception as exc:
            if req._sent:
                print(f"[{method} {path}] error after response started: {traceback.format_exc()}", file=sys.stderr, flush=True)
                return True
            answer = error_answer(exc, f"{method} {path}")
            if answer.get("error_key") == "errServerLog":
                req.send(HTTPStatus.INTERNAL_SERVER_ERROR, answer)
            else:
                theirs = answer.get("error_key") == "errNotANumber" or callable(getattr(exc, "refusal", None)) or isinstance(exc, ValueError)
                # What is left on POST are messages a feature raised on purpose, such as a device that refused the sign-in.
                req.send(HTTPStatus.BAD_REQUEST if theirs or method == "POST" else HTTPStatus.INTERNAL_SERVER_ERROR, answer)
        return True


def add_all(router: Router, features: Iterable[Any]) -> Router:
    for f in features:
        router.add(f)
    return router
