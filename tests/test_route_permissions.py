"""Guard test ensuring every state-changing POST route has an explicit permission or auth gate."""
from __future__ import annotations

import _paths  # noqa: F401
import inspect
import types
import unittest
from pathlib import Path

import z9_router as lr
import serve_map as sm

_IN_HANDLER_GATE_MARKERS = (
    "allowed(",
    "confirmed_actor(",
    "require_step_up(",
    "_policy_actor(",
    "_confirmed(",
    "is_admin(",
    "_may_edit",
    "_open_portal",
    "_build_scoped_report(",
    "customer_scope(",
    "authenticate_",
    "verify_",
    "pin_ok(",
    "_report_admin_ok",
    "_require_",
    "store.asking(",  # the password manager: refuses whoever has no account, its functions then check the right in the folder
)


class TestRoutePermissions(unittest.TestCase):
    def test_router_supports_5_tuple_permission_declaration(self) -> None:
        mod = types.SimpleNamespace(
            __name__="fake_perm_mod",
            ROUTES=[("POST", "/api/test/perm", lambda r: r.send(200, {"ok": True}), None, "settings:write")],
        )
        r = lr.Router(lambda: Path("."), lambda _d, _m: True)
        r.add(mod)
        self.assertEqual(r.permission_for("POST", "/api/test/perm"), "settings:write")
        self.assertIsNone(r.permission_for("GET", "/api/test/perm"))

    def test_every_routed_post_endpoint_has_permission_or_explicit_gate(self) -> None:
        unprotected: list[str] = []
        admin_exact = set(sm.ADMIN_PROTECTED_POST_PATHS) | set(sm.DEVICE_POWER_POST_PATHS) | set(sm.MAP_WRITE_POST_PATHS)
        admin_prefixes = tuple(getattr(sm, "ADMIN_PROTECTED_POST_PREFIXES", ()))
        exempt_exact = set(sm.LOGIN_GATE_EXEMPT_POST_PATHS)
        exempt_prefixes = tuple(sm.LOGIN_GATE_EXEMPT_POST_PREFIXES)

        for route in sm.ROUTER.routes():
            if route.method != "POST":
                continue
            path = route.path
            if route.perm:
                continue
            if path in admin_exact or any(path.startswith(p) for p in admin_prefixes):
                continue
            if path in exempt_exact or any(path.startswith(p) for p in exempt_prefixes):
                continue
            # Also check if handler itself enforces a permission/auth gate
            try:
                src = inspect.getsource(route.handler)
            except (OSError, TypeError):
                src = ""
            if any(m in src for m in _IN_HANDLER_GATE_MARKERS):
                continue
            unprotected.append(f"POST {path}{'*' if route.prefix else ''} ({route.feature})")

        self.assertEqual(
            unprotected,
            [],
            f"State-changing POST routes without declared permission or auth gate: {unprotected[:20]}",
        )


if __name__ == "__main__":
    unittest.main()
