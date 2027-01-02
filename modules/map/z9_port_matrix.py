"""The port matrix (/api/v39/port-matrix): every cable of the map and of the cable book with both of its ends, with QR codes for the labels."""
from __future__ import annotations

from typing import Any

from z9_cable_book import read_book
from z9_cable_register import all_cables


def build_port_matrix(topology: dict[str, Any], book: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"ok": True, "rows": all_cables(topology, book or [])}


def _route_port_matrix(req: Any) -> None:
    res = build_port_matrix(req.topology(), read_book(req.data_dir))
    if req.query("qr") == "1":
        from z9_qr_code import qr_svg
        base = req.query("base")[:120]
        for r in res["rows"][:1000]:
            r["qr"] = qr_svg(base + r["open"], 72)
    req.send(200, res)


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v39/port-matrix",     _route_port_matrix,     None),
]
