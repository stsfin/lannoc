"""Z9 Control Center: the golden baseline of the map (/api/baseline): save the map as the baseline, or compare with it.
Sign-in and the admin check run in serve_map before the router."""
from __future__ import annotations

from typing import Any

from lannoc_baseline import baseline_path, diff_golden_baseline, save_golden_baseline


def _route_baseline(req: Any) -> None:
    action = str(req.body(allow_empty=True).get("action") or "diff").strip().lower()
    run = save_golden_baseline if action == "save" else diff_golden_baseline
    req.send(200, run(baseline_path(req.topology_path()), req.topology()))


ROUTES = [
    ("POST", "/api/baseline", _route_baseline, None),
]
