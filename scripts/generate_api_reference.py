"""Generate docs/manual/api-reference.md from live ROUTES tables and serve_map.py legacy routes.

Usage:
    py -3 scripts/generate_api_reference.py
"""
from __future__ import annotations

import inspect
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "docs" / "manual" / "api-reference.md"

sys.path.insert(0, str(ROOT / "tests"))
import _paths  # noqa: E402, F401
import route_inventory as ri  # noqa: E402
import serve_map as sm  # noqa: E402


_ADMIN = re.compile(r"\b(?:is_admin|_report_admin_ok|_administrator|_admin)\(")
_ROLE = re.compile(r"\b(?:_allowed|check_rmm_permission|rmm_permission_error|_?no_permission)\(")
_CONFIRM = re.compile(r"\b(?:require_step_up|check_step_up|confirmed_actor|_step_up|_step_up_or_pin_refused|_step_up_refused|_restart_step_up)\(")


def _auth_label(method: str, path: str, handler: Any | None = None) -> str:
    """Who may call it: from the lists in serve_map.py, and from what the handler itself checks."""
    clean = path.rstrip("*")
    try:
        code = inspect.getsource(handler) if handler else ""
    except (OSError, TypeError):
        code = ""
    if clean == "/api/auth/api-key":  # exempt from the sign-in gate because it checks the PIN session itself
        label = "Unlocked with the Admin PIN"
    elif method == "GET":
        open_to_all = clean in sm.LOGIN_GATE_EXEMPT_GET_PATHS or any(clean.startswith(p) for p in sm.LOGIN_GATE_EXEMPT_GET_PREFIXES)
        label = "No sign-in" if open_to_all else "Sign-in"
        if _ADMIN.search(code):
            label += "; administrator for all or part of it"
    elif clean in sm.LOGIN_GATE_EXEMPT_POST_PATHS or any(clean.startswith(p) for p in sm.LOGIN_GATE_EXEMPT_POST_PREFIXES):
        label = "No sign-in, or a token of its own"
    elif clean in sm.DEVICE_POWER_POST_PATHS:
        label = "Administrator, or `devices:power`"
    elif clean in sm.MAP_WRITE_POST_PATHS:
        label = "Administrator, or `map:write`"
    elif clean in sm.ADMIN_PROTECTED_POST_PATHS or any(clean.startswith(p) for p in getattr(sm, "ADMIN_PROTECTED_POST_PREFIXES", ())):
        label = "Administrator"
    else:
        label = "Administrator" if _ADMIN.search(code) else "Sign-in"
    if _ROLE.search(code):
        label += "; RMM role"
    return label + ("; confirmation" if _CONFIRM.search(code) else "")


def _human_desc(method: str, path: str, handler: Any | None = None) -> str:
    if handler is not None:
        doc = inspect.getdoc(handler) or ""
        first_line = doc.splitlines()[0].strip() if doc else ""
        if first_line and len(first_line) >= 8:
            return first_line.replace("|", "/")[:140]
        name = getattr(handler, "__name__", "")
        if name:
            cleaned = re.sub(r"^_?route_(?:v\d+_)?", "", name).replace("_", " ").strip()
            if cleaned:
                return cleaned[0].upper() + cleaned[1:]
    # Derive a clear description from the path segments
    segs = [s for s in path.strip("/").split("/") if s and s != "api" and not re.fullmatch(r"v\d+", s)]
    if not segs:
        return f"{method} API root"
    label = " ".join(s.replace("-", " ").replace("_", " ") for s in segs if s != "*")
    verb = "Read" if method == "GET" else "Update / trigger"
    return f"{verb} {label}"


def build_api_reference_markdown() -> str:
    router_map: dict[tuple[str, str], Any] = {}
    for r in sm.ROUTER.routes():
        full_path = f"{r.path}{'*' if r.prefix else ''}"
        router_map[(r.method, full_path)] = r

    grouped: dict[str, list[tuple[str, str, str, str, str]]] = defaultdict(list)
    all_api = sorted(
        (m, p)
        for line in ri.all_routes()
        for m, p in [line.split(" ", 1)]
        if p.startswith("/api/")
    )

    from z9_api_tokens import required_area_for
    for method, path in all_api:
        r = router_map.get((method, path))
        scope = required_area_for(method, path)
        if r is not None:
            mod_name = getattr(r.handler, "__module__", "router")
            mod_switch = r.module or "always"
            auth = _auth_label(method, path, r.handler)
            desc = _human_desc(method, path, r.handler)
        else:
            mod_name = "serve_map"
            mod_switch = "always"
            auth = _auth_label(method, path)
            desc = _human_desc(method, path, None)
        grouped[mod_name].append((method, path, mod_switch, scope, auth, desc))

    lines: list[str] = [
        "# HTTP API reference",
        "",
        "Generated list of every `/api/...` route served by Z9 Control Center, grouped by the Python module that owns it.",
        "",
        f"- **Total `/api/...` routes**: {len(all_api)}",
        "- **Signing in**: send the token that `POST /api/auth/unlock` or the Business Mode sign-in gives as `X-Z9-Token`, or an API key as `X-Api-Key` or `Authorization: Bearer <key>`. The older names of the headers, `X-LanMap-Token` and so on, [work too](old-names.md). Without an Admin PIN and Business Mode, every route is open.",
        "- **Sign-in** routes that read are open to everybody unless a sign-in is required in *Settings → Security*.",
        "- **Administrator**: the Admin PIN, an API key, or a Business Mode user with the permission for it.",
        "- **Confirmation**: needs a fresh confirmation too, sent as `X-Z9-StepUp-Token` (from `POST /api/v56/rmm-agent/step-up`).",
        f"- **Switch**: the module switch the route belongs to. Turned off, a module disappears from the page. Its routes only stop answering for {', '.join(f'`{x}`' for x in sorted(sm.ENFORCED_MODULE_SWITCHES))}.",
        "- **Regenerate**: run `py -3 scripts/generate_api_reference.py` after adding or changing routes.",
        "",
    ]

    for mod_name in sorted(grouped.keys()):
        rows = grouped[mod_name]
        lines.append(f"## `{mod_name}` ({len(rows)})")
        lines.append("")
        lines.append("| Method | Path | Switch | Token scope | Who | What it does |")
        lines.append("|---|---|---|---|---|---|")
        for method, path, mod_switch, scope, auth, desc in rows:
            lines.append(f"| `{method}` | `{path}` | `{mod_switch}` | `{scope}` | {auth} | {desc} |")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


if __name__ == "__main__":
    md = build_api_reference_markdown()
    OUT_PATH.write_text(md, encoding="utf-8", newline="\n")
    print(f"Wrote {OUT_PATH} ({len(md.splitlines())} lines)")
