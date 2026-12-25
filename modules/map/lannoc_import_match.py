"""Matches the rows of an imported table to the devices on the map."""
from __future__ import annotations

import csv
import difflib
import io
import json
import re
from typing import Any

from lannoc_common import clean_mac, first_node_ip, KeyedError, node_ips, node_macs

COLUMN_SYNONYMS: dict[str, tuple[str, ...]] = {
    "mac": ("mac", "macaddress", "macaddr", "hwaddr", "ethernet", "physicaladdress"),
    "ip": ("ip", "ips", "ipaddr", "ipaddress", "ipv4", "primaryip", "address"),
    "serial": ("serial", "sn", "serialno", "serialnumber", "servicetag"),
    "vendor": ("vendor", "manufacturer", "make", "brand"),
    "room": ("room", "location", "site", "rack", "floor"),
    "name": ("name", "hostname", "host", "label", "computer", "title", "asset", "device"),
}
IMPORT_ROWS = 50


def _column_map(columns: list[str]) -> dict[str, str]:
    """Which column holds what: whole names first ("Host"), then names with the word in them ("Primary IP"). Each kind once."""
    out: dict[str, str] = {}
    for whole in (True, False):
        for col in columns:
            words = re.findall(r"[a-z0-9]+", re.sub(r"(?<=[a-z0-9])(?=[A-Z][a-z])|(?<=[a-z])(?=[A-Z])", " ", col).lower())
            asked = {"".join(words)} if whole else set(words)
            kind = next((k for k, syns in COLUMN_SYNONYMS.items() if k not in out.values() and asked & set(syns)), "")
            if kind and col not in out:
                out[col] = kind
    return out


def _import_rows(txt: str) -> list[dict[str, Any]]:
    bad = KeyedError("fzErrRows", "Z9 could not read the rows. Paste CSV with a header row, or a JSON list of objects.")
    if txt[:1] in "[{":
        try:
            parsed = json.loads(txt)
        except ValueError:
            raise bad from None
        rows = parsed if isinstance(parsed, list) else [parsed]
    else:
        head = txt.splitlines()[0]
        sep = max(",;\t|", key=head.count)  # a spreadsheet in Finnish or German saves CSV with semicolons
        rows = [{k: v for k, v in r.items() if k} for r in csv.DictReader(io.StringIO(txt), delimiter=sep)]
    rows = [r for r in rows if isinstance(r, dict)]
    if not rows:
        raise bad
    return rows


def ai_fuzzy_match_import(saved: dict[str, Any], topology: dict[str, Any], raw_text: str) -> dict[str, Any]:
    txt = str(raw_text or "").strip().lstrip("\ufeff")
    if not txt:
        raise KeyedError("errFillIn", "Fill in the field first.")
    rows = _import_rows(txt)
    col_map = _column_map(list(dict.fromkeys(str(k) for r in rows for k in r)))
    nodes = [n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict)]
    matches: list[dict[str, Any]] = []
    for row in rows[:IMPORT_ROWS]:
        mapped = {col_map.get(str(k), str(k)): str(v if v is not None else "").strip() for k, v in row.items()}
        r_name, r_ip, r_mac = mapped.get("name", "").lower(), mapped.get("ip", "").split("/")[0], clean_mac(mapped.get("mac"))
        best, node, how = 0.0, None, "none"
        for n in nodes:
            name = str(n.get("label") or n.get("id") or "").strip().lower()
            alike = difflib.SequenceMatcher(None, r_name, name).ratio() if r_name and name else 0.0
            score, why = ((1.0, "mac") if r_mac and r_mac in node_macs(n) else (0.96, "ip") if r_ip and r_ip in node_ips(n)
                          else (round(alike * 0.92, 2), "name") if alike > 0.55 else (0.0, ""))
            if score > best:
                best, node, how = score, n, why
        matches.append({
            "imported": mapped,
            "matchedNodeId": str(node.get("id") or "") if node else "",
            "matchedLabel": str(node.get("label") or node.get("id") or "") if node else "",
            "matchedIp": first_node_ip(node) if node else "",
            "confidencePct": int(round(best * 100)),
            "matchedBy": how,
        })
    return {"ok": True, "columnMap": col_map, "rowCount": len(matches), "total": len(rows), "matches": matches}


def _route_ai_fuzzy_match(req: Any) -> None:
    body = req.body(allow_empty=True)
    cur = req.settings()
    req.send(200, ai_fuzzy_match_import(cur, req.topology(), str(body.get("rawText") or "")))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("POST", "/api/v51/ai/fuzzy-match",      _route_ai_fuzzy_match,        None),
]
