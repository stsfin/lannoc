"""Which devices are due for replacement and what that costs."""
from __future__ import annotations

import datetime as _dt
import re
from typing import Any


def build_tco_forecast(saved: dict[str, Any], topology: dict[str, Any], dates: dict[str, dict[str, str]] | None = None) -> dict[str, Any]:
    """What the devices in the asset register cost to replace, in the year their warranty ends. One that has ended counts now."""
    from z9_asset_register import list_assets
    from z9_currency import get_server_currency_info
    cur_year = _dt.datetime.now().year
    years = {cur_year + i: 0.0 for i in range(3)}
    rows, undated = [], []
    for a in list_assets(topology, saved=saved, dates=dates)["assets"]:
        if a["cost"] <= 0 and not a["warrantyEnd"]:
            continue
        m = re.match(r"(20\d{2})", a["warrantyEnd"])
        if not m:
            undated.append(a)
            continue
        yr = max(cur_year, int(m.group(1)))
        if yr in years:
            years[yr] = round(years[yr] + a["cost"], 2)
        rows.append({"nodeId": a["id"], "name": a["label"], "eol": a["warrantyEnd"], "cost": a["cost"], "serial": a["serial"]})

    rows.sort(key=lambda x: x["eol"])
    return {
        "ok": True,
        **get_server_currency_info(saved=saved),
        "total3YearEur": round(sum(years.values()), 2),
        "assetCount": len(rows) + len(undated),
        "undatedCount": len(undated),
        "undatedEur": round(sum(a["cost"] for a in undated), 2),
        "byYear": [{"year": y, "eur": years[y]} for y in sorted(years)],
        "items": rows[:20],
    }


def _route_tco_forecast(req: Any) -> None:
    from z9_asset_register import maker_dates
    req.send(200, build_tco_forecast(req.settings(), req.topology(), maker_dates(req.data_dir)))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v50/tco-forecast",       _route_tco_forecast,          None),
]
