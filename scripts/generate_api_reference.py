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


def _auth_label(method: str, path: str, handler_doc: str = "") -> str:
    clean_path = path.rstrip("*")
    if method == "GET":
        if clean_path in sm.LOGIN_GATE_EXEMPT_GET_PATHS or any(clean_path.startswith(p) for p in sm.LOGIN_GATE_EXEMPT_GET_PREFIXES):
            return "Public / own token"
        return "Sign-in (if login gate on)"
    # POST
    if clean_path in sm.LOGIN_GATE_EXEMPT_POST_PATHS or any(clean_path.startswith(p) for p in sm.LOGIN_GATE_EXEMPT_POST_PREFIXES):
        return "Own token / webhook"
    if clean_path in sm.DEVICE_POWER_POST_PATHS:
        return "Admin PIN / `devices:power`"
    if clean_path in sm.MAP_WRITE_POST_PATHS:
        return "Admin PIN / `map:write`"
    if clean_path in sm.ADMIN_PROTECTED_POST_PATHS or any(clean_path.startswith(p) for p in getattr(sm, "ADMIN_PROTECTED_POST_PREFIXES", ())):
        return "Admin PIN / RBAC"
    if "step-up" in handler_doc.lower() or "confirmed_actor" in handler_doc.lower():
        return "Admin + Step-Up"
    return "Sign-in / role permission"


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

    for method, path in all_api:
        r = router_map.get((method, path))
        if r is not None:
            mod_name = getattr(r.handler, "__module__", "router")
            mod_switch = r.module or "always"
            doc = inspect.getdoc(r.handler) or ""
            auth = _auth_label(method, path, doc)
            desc = _human_desc(method, path, r.handler)
        else:
            mod_name = "serve_map"
            mod_switch = "always"
            auth = _auth_label(method, path)
            desc = _human_desc(method, path, None)
        grouped[mod_name].append((method, path, mod_switch, auth, desc))

    lines: list[str] = [
        "# HTTP API reference",
        "",
        "Generated list of every `/api/...` route served by Z9 Control Center, grouped by the Python module that owns it.",
        "",
        f"- **Total `/api/...` routes**: {len(all_api)}",
        "- **Authentication**: when an Admin PIN or Business Mode is enabled, send `X-LanMap-Token` (session token), `X-Admin-Pin` (Admin PIN), or `Authorization: Bearer <token>`. Risky actions also require a fresh Step-Up token (`X-LanMap-StepUp-Token`).",
        "- **Regenerate**: run `py -3 scripts/generate_api_reference.py` after adding or changing routes.",
        "",
    ]

    for mod_name in sorted(grouped.keys()):
        rows = grouped[mod_name]
        lines.append(f"## `{mod_name}` ({len(rows)})")
        lines.append("")
        lines.append("| Method | Path | Module | Auth | Description |")
        lines.append("|---|---|---|---|---|")
        for method, path, mod_switch, auth, desc in rows:
            lines.append(f"| `{method}` | `{path}` | `{mod_switch}` | {auth} | {desc} |")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


if __name__ == "__main__":
    md = build_api_reference_markdown()
    OUT_PATH.write_text(md, encoding="utf-8", newline="\n")
    print(f"Wrote {OUT_PATH} ({len(md.splitlines())} lines)")
