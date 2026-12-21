"""Lists every HTTP route the server answers, for tests/test_route_inventory.py.

Routes come from three places:
  - the legacy if-chain in serve_map.py: `path == "..."`, `path in ("...", ...)` and `path.startswith("...")`
    inside do_GET (GET) and _do_post_impl (POST);
  - the sub-routers in modules/rmm/lannoc_rmm_routes.py (handle_*_get / handle_*_post);
  - the ROUTES tables of features moved to the router (modules/core/lannoc_router.py).

Each route is written as "GET /api/x" or "POST /api/x", and a prefix route as "GET /api/x/*".

Regenerate the snapshot after adding or removing a route on purpose:
    py -3 tests/route_inventory.py --update
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = Path(__file__).resolve().parent / "route_inventory.txt"
SUBROUTERS = (ROOT / "modules" / "rmm" / "lannoc_rmm_routes.py",)
# Function name -> HTTP method, for the legacy chain in serve_map.py.
LEGACY_FUNCS = {"do_GET": "GET", "_do_post_impl": "POST"}


def _strings(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return [e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
    return []


def _routes_in(fn: ast.AST, method: str) -> set[str]:
    out: set[str] = set()
    for n in ast.walk(fn):
        if (isinstance(n, ast.Compare) and isinstance(n.left, ast.Name) and n.left.id == "path"
                and len(n.ops) == 1 and isinstance(n.ops[0], (ast.Eq, ast.In))):
            for s in _strings(n.comparators[0]):
                if s.startswith("/"):
                    out.add(f"{method} {s}")
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "startswith"
                and isinstance(n.func.value, ast.Name) and n.func.value.id == "path" and n.args):
            for s in _strings(n.args[0]):
                if s.startswith("/"):
                    out.add(f"{method} {s}*")
    return out


def legacy_routes() -> set[str]:
    """Routes still matched by hand in serve_map.py and the sub-routers."""
    out: set[str] = set()
    tree = ast.parse((ROOT / "serve_map.py").read_text(encoding="utf-8"))
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef) and n.name in LEGACY_FUNCS:
            out |= _routes_in(n, LEGACY_FUNCS[n.name])
    for f in SUBROUTERS:
        for n in ast.parse(f.read_text(encoding="utf-8")).body:
            if isinstance(n, ast.FunctionDef) and n.name.startswith("handle_"):
                if n.name.endswith("_get"):
                    out |= _routes_in(n, "GET")
                elif n.name.endswith("_post"):
                    out |= _routes_in(n, "POST")
    return out


def router_routes() -> set[str]:
    """Routes served by feature ROUTES tables through the router."""
    import serve_map  # noqa: WPS433 (imported late: the snapshot tool must work without it for legacy routes)
    return {f"{r.method} {r.path}{'*' if r.prefix else ''}" for r in serve_map.ROUTER.routes()}


def all_routes() -> set[str]:
    return legacy_routes() | router_routes()


def read_snapshot() -> set[str]:
    return {ln.strip() for ln in SNAPSHOT.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")}


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import _paths  # noqa: F401
    routes = sorted(all_routes())
    if "--update" in sys.argv:
        SNAPSHOT.write_text("# Every route the server answers. Regenerate: py -3 tests/route_inventory.py --update\n"
                            + "\n".join(routes) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {len(routes)} routes to {SNAPSHOT.name}")
    else:
        print("\n".join(routes))
