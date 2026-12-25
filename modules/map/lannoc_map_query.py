"""Finds devices on the map by a question in words."""
from __future__ import annotations

import re
from typing import Any

from lannoc_common import is_node_online, KeyedError, node_ips, node_macs
from lannoc_local_ai import _call_local_llm


def _is_down(node: dict[str, Any]) -> bool:
    """Known to be offline. A device that was never checked is neither online nor offline."""
    return not is_node_online(node) and (node.get("online") is False or str(node.get("status") or "").lower() == "offline")


_DOWN_WORDS = {"offline", "down", "unreachable", "alhaalla", "poissa"}
_UP_WORDS = {"online", "up", "päällä", "verkossa"}
_FILLER = {"show", "find", "all", "highlight", "the", "a", "an", "device", "devices", "host", "hosts", "node", "nodes", "with", "that", "are", "is", "in", "on",
           "of", "and", "me", "every", "vlan", "näytä", "etsi", "kaikki", "laite", "laitteet", "korosta", "jotka", "ovat", "ja"}
_KINDS = (("switch", "switch"), ("kytki", "switch"), ("router", "router"), ("reitit", "router"), ("tukiasem", "ap"), ("palveli", "server"), ("server", "server"),
          ("camera", "camera"), ("kamera", "camera"), ("printer", "printer"), ("tulosti", "printer"))


def _word_fits(word: str, hay: str, tokens: set[str]) -> bool:
    if word in tokens:
        return True
    forms = {word, *(word[:-n] for n in (1, 2) if word.endswith("s" if n == 1 else "es")), *(to for start, to in _KINDS if word.startswith(start))}
    return any(f in tokens or (len(f) > 3 and f in hay) for f in forms)


def ai_nl_map_query(saved: dict[str, Any], topology: dict[str, Any], query: str) -> dict[str, Any]:
    q = str(query or "").strip()
    if not q:
        raise KeyedError("errFillIn", "Fill in the field first.")
    nodes = [n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict)]
    low = q.lower().replace("access point", "ap ").replace("pois päältä", "offline")
    vlan_m = re.search(r"vlan\s*(\d+)", low)
    low = re.sub(r"vlan\s*\d+", " ", low)
    words = [w.strip(".-:") for w in re.findall(r"[\w.:-]+", low)]
    want_down, want_up = bool(_DOWN_WORDS & set(words)), bool(_UP_WORDS & set(words))
    ips = {w for w in words if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", w)}
    wanted = [w for w in words if w and w not in _FILLER | _DOWN_WORDS | _UP_WORDS | ips]

    found: list[tuple[dict[str, Any], int]] = []
    for n in nodes:
        if (want_down and not _is_down(n)) or (want_up and not want_down and not is_node_online(n)):
            continue
        if (vlan_m and str(n.get("vlan") or "") != vlan_m.group(1)) or (ips and not ips & set(node_ips(n))):
            continue
        hay = " ".join([*(str(n.get(k) or "") for k in ("id", "label", "vendor", "model", "type", "category", "room", "site", "notes")), *node_ips(n), *node_macs(n)]).lower()
        found.append((n, sum(_word_fits(w, hay, set(re.findall(r"\w+", hay)) | set(hay.split())) for w in wanted)))
    every = [n for n, hits in found if hits == len(wanted)]
    matched = every or [n for n, hits in found if hits]  # no device has all the words: those with some of them
    ids = [str(n.get("id") or "") for n in matched]

    ans, src = _call_local_llm(
        saved,
        "Reply in 1 short sentence summarizing the matched LAN devices.",
        f"Query: {q}\nMatched ({len(ids)}): {', '.join(str(n.get('label') or n.get('id')) for n in matched[:15])}",
        timeout=12,
    ) if ids else ("", "")
    return {"ok": True, "source": src, "query": q, "matchedIds": ids, "count": len(ids), "total": len(nodes), "partly": bool(ids and not every),
            "labels": [str(n.get("label") or n.get("id")) for n in matched[:15]], "summary": ans[:260]}


def _route_ai_map_query(req: Any) -> None:
    body = req.body(allow_empty=True)
    cur = req.settings()
    req.send(200, ai_nl_map_query(cur, req.topology(), str(body.get("query") or "")))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("POST", "/api/v51/ai/map-query",        _route_ai_map_query,          None),
]
