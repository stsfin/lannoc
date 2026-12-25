"""What Settings say about PrusaLink, TrueNAS and Windows: switched on or not, which device on the map it is, and the sign-ins."""
from __future__ import annotations

import re
from typing import Any

from lannoc_common import to_float as _to_float


def node_of_integration(nodes: Any, host_name: str, word: str) -> str | None:
    """The device on the map that an integration talks to: by its address or name, else the only device whose name or
    maker has the word in it (its address on the map may be an old one)."""
    if not host_name:
        return None
    named = []
    for node in nodes if isinstance(nodes, list) else []:
        if not isinstance(node, dict) or not node.get("id"):
            continue
        known = [*(node.get("ips") or []), node.get("ip"), node.get("hostname")]
        if host_name.lower() in {str(x).strip().lower() for x in known if x}:
            return str(node["id"])
        if word in f"{node.get('label') or ''} {node.get('vendor') or ''}".lower():
            named.append(str(node["id"]))
    return named[0] if len(named) == 1 else None


def switched_on(cfg: dict[str, Any], kind: str) -> bool:
    """Whether the card of prusa, truenas or windows is on. One that was never switched is on once it has an address."""
    return cfg.get(f"{kind}Enabled") is not False


def windows_logins(cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """{address: {host, port, user, pass}} of the Windows computers in Settings: the main one (or several, which share its
    sign-in) and the servers added below it with their own. Empty while the card is off."""
    if not switched_on(cfg, "windows"):
        return {}
    main = {"port": int(_to_float(cfg.get("windowsPort")) or 22), "user": str(cfg.get("windowsUser") or "").strip(), "pass": str(cfg.get("windowsPass") or "").strip()}
    out = {h.lower(): {"host": h, **main} for h in re.split(r"[,;\s]+", str(cfg.get("windowsHost") or "")) if h}
    for w in cfg.get("windowsServers") or []:
        host = str(w.get("host") or "").strip() if isinstance(w, dict) else ""
        if host:
            out.setdefault(host.lower(), {"host": host, "port": int(_to_float(w.get("port")) or 22), "user": str(w.get("user") or "").strip(), "pass": str(w.get("pass") or "").strip()})
    return out
