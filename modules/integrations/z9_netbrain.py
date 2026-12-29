"""NetBrain (/api/v52/netbrain/*): what an unknown device probably is, and what looks unusual on the map."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from typing import Any

from z9_common import node_ips, NumberError, to_float, url_without_secrets
from z9_local_ai import ask_model, with_role
from z9_probe_hub import _bump_and_save


def get_netbrain_config(saved: dict[str, Any]) -> dict[str, Any]:
    nb = saved.get("v52NetBrain") if isinstance(saved.get("v52NetBrain"), dict) else {}
    return {
        # On unless switched off in Settings > Local AI & Copilot (the Audit card was always shown before).
        "enabled": bool(nb.get("enabled", True)),
        "sidecarUrl": str(nb.get("sidecarUrl") or "").strip(),
        "minConfidence": int(max(30, min(99, to_float(nb.get("minConfidence")) or 60))),
    }


def save_netbrain_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = get_netbrain_config(saved)
    if "enabled" in body:
        cur["enabled"] = bool(body.get("enabled"))
    if "sidecarUrl" in body:
        cur["sidecarUrl"] = str(body.get("sidecarUrl") or "").strip().rstrip("/")
    if "minConfidence" in body:
        conf = to_float(body.get("minConfidence"))
        if conf is None:
            raise NumberError("minConfidence", 30, 99)
        cur["minConfidence"] = int(max(30, min(99, conf)))
    saved["v52NetBrain"] = cur
    return {"ok": True, "config": cur}


CATEGORIES = ("wan", "modem", "router", "ap", "switch", "unmanaged_switch", "poe_injector", "patch_panel", "server", "ups", "cluster", "pc",
              "smarthome", "google", "iot", "media", "unknown")


def _note(key: str, text: str, **params: Any) -> dict[str, Any]:
    """A reason or a finding the page shows in the user's language."""
    return {"key": key, "text": text, "params": params}


def _is_rand(node: dict[str, Any]) -> bool:
    return bool(isinstance(node.get("macInfo"), dict) and node["macInfo"].get("isRand"))


def _is_unknown(node: dict[str, Any]) -> bool:
    """Only a device nobody has given a type gets a suggestion: one the user chose stays."""
    return str(node.get("category") or "unknown").lower() == "unknown"


def _maker(node: dict[str, Any]) -> str:
    info = node.get("macInfo") if isinstance(node.get("macInfo"), dict) else {}
    return str(node.get("vendor") or info.get("company") or "")


def _open_ports(node: dict[str, Any]) -> set[int]:
    raw = node.get("ports") if isinstance(node.get("ports"), list) else []
    return {int(p) for p in (str(x.get("port") if isinstance(x, dict) else x) for x in raw) if re.fullmatch(r"[0-9]{1,5}", p)}


# Open ports, and words in the name or maker, that tell what a device is: (type, points, ports or words)
_PORT_RULES = (
    ("server", 72, {8006, 9090, 32400, 8096, 8123, 5432, 3306, 2049}),
    ("pc", 70, {3389, 5900}),
    ("iot", 82, {9100, 631}),
    ("iot", 78, {554, 8554}),
    ("media", 75, {8008, 8009}),
)
_WORD_RULES = (
    ("pc", 74, ("apple", "iphone", "ipad", "pixel", "samsung", "oneplus", "xiaomi")),
    ("iot", 85, ("espressif", "tuya", "shelly", "tasmota", "sonoff", "philips", "hue", "ikea", "prusa")),
    ("server", 84, ("raspberry", "orange pi", "rockchip", "armbian", "proxmox", "truenas", "synology", "qnap")),
    ("media", 82, ("roku", "lg", "sony", "sonos", "shield", "appletv", "playstation", "xbox", "nintendo")),
    ("network", 76, ("ubiquiti", "unifi", "zyxel", "mikrotik", "aruba", "cisco", "tp-link", "netgear")),
)


def _classify_device_local(node: dict[str, Any]) -> tuple[str, int, list[dict[str, Any]]] | None:
    """The type the built-in rules give an unknown device: (type, confidence, reasons)."""
    ports = _open_ports(node)
    info = node.get("macInfo") if isinstance(node.get("macInfo"), dict) else {}
    blob = f"{node.get('label') or ''} {node.get('vendor') or ''} {info.get('company') or ''}".lower()
    scores: dict[str, tuple[int, list[dict[str, Any]]]] = {}

    def _vote(c: str, pts: int, reason: dict[str, Any]) -> None:
        cur_p, cur_r = scores.get(c, (0, []))
        scores[c] = (cur_p + pts, cur_r + [reason])

    def _ports(found: set[int]) -> dict[str, Any]:
        shown = ", ".join(map(str, sorted(found)))
        return _note("nbWhyPorts", f"Open ports: {shown}", ports=shown)

    for cat, pts, wanted in _PORT_RULES:
        if ports & wanted:
            _vote(cat, pts, _ports(ports & wanted))
    if 22 in ports and ports & {80, 443, 445}:
        _vote("server", 45, _ports(ports & {22, 80, 443, 445}))
    for cat, pts, words in _WORD_RULES:
        word = next((w for w in words if re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z])" if len(w) < 4 else rf"(?<![a-z0-9]){re.escape(w)}", blob)), "")
        if word:
            if cat == "network":
                cat = "switch" if re.search(r"switch|(?<![a-z0-9])(gs|crs|css|xgs)\d", blob) else "ap"
            _vote(cat, pts, _note("nbWhyName", f"Name or maker: {word}", word=word))
    if _is_rand(node) and not ports:
        _vote("pc", 68, _note("nbWhyRandom", "Random MAC address, as phones and laptops use"))
    if not scores:
        return None
    cat, (pts, reasons) = max(scores.items(), key=lambda kv: kv[1][0])
    return cat, min(97, pts), reasons


def _suggestions(items: Any, by_id: dict[str, dict[str, Any]], least: int) -> list[dict[str, Any]]:
    """The answers of a sidecar or an AI that can be used: a device of this map without a type, a known type, and as sure as asked."""
    out: dict[str, dict[str, Any]] = {}
    for s in items if isinstance(items, list) else []:
        if not isinstance(s, dict):
            continue
        nid, cat, conf = str(s.get("nodeId") or ""), str(s.get("suggestedCategory") or "").strip().lower(), to_float(s.get("confidence"))
        if nid not in by_id or nid in out or cat not in CATEGORIES or cat == "unknown" or conf is None or conf < least:
            continue
        reasons = s.get("reasons") if isinstance(s.get("reasons"), list) else []
        out[nid] = _suggestion(by_id[nid], cat, int(min(100, conf)), [r if isinstance(r, dict) else _note("", str(r)[:160]) for r in reasons])
    return list(out.values())


def _suggestion(node: dict[str, Any], cat: str, conf: int, reasons: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "nodeId": str(node.get("id") or ""),
        "label": str(node.get("label") or node.get("id") or ""),
        "ip": next(iter(node_ips(node)), ""),
        "currentCategory": "unknown",
        "suggestedCategory": cat,
        "confidence": conf,
        "reasons": reasons[:3],
        "randomizedMac": _is_rand(node),
    }


def _post(url: str, payload: dict[str, Any], timeout: float) -> Any:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "Accept": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _ask_sidecar(url: str, nodes: list[dict[str, Any]]) -> dict[str, Any]:
    ext = _post(f"{url}/analyze", {"nodes": [{
        "id": n.get("id"), "label": n.get("label"), "category": n.get("category"), "ips": node_ips(n), "vendor": _maker(n),
        "ports": sorted(_open_ports(n)), "pingMs": n.get("pingMs") if n.get("online") is not False else None, "online": n.get("online"),
        "critical": bool(n.get("critical")), "isRand": _is_rand(n),
    } for n in nodes[:256]]}, 8)
    if not isinstance(ext, dict) or not ext.get("ok"):
        raise ValueError("no usable answer")
    return ext


def _ask_ai(ai_cfg: dict[str, Any], nodes: list[dict[str, Any]]) -> Any:
    sys_p = (
        "You are Z9 NetBrain. Classify unknown/randomized-MAC devices into one of: "
        "router, switch, ap, server, pc, iot, media. Return strict JSON: "
        '{"suggestions":[{"nodeId":"...","suggestedCategory":"...","confidence":80,"reasons":["..."]}]}'
    )
    return json.loads(ask_model(ai_cfg, [
        {"role": "system", "content": with_role(sys_p, ai_cfg)},
        {"role": "user", "content": json.dumps([{
            "nodeId": n.get("id"), "label": n.get("label"), "ip": next(iter(node_ips(n)), ""), "vendor": _maker(n),
            "ports": sorted(_open_ports(n)), "isRand": _is_rand(n)} for n in nodes])},
    ], timeout=12, json_only=True)).get("suggestions")


def _anomalies(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Critical devices that are offline, slow answers, busy processors and heat."""
    out: list[dict[str, Any]] = []
    pings = {id(n): float(n["pingMs"]) for n in nodes  # an offline device keeps the time of its last answer
             if n.get("online") is not False and isinstance(n.get("pingMs"), (int, float)) and n["pingMs"] > 0}
    mean = sum(pings.values()) / len(pings) if pings else 0.0
    std = (sum((x - mean) ** 2 for x in pings.values()) / len(pings)) ** 0.5 if len(pings) > 2 else 0.0

    def add(n: dict[str, Any], kind: str, crit: bool, metric: str, note: dict[str, Any]) -> None:
        out.append({"nodeId": str(n.get("id") or ""), "label": str(n.get("label") or n.get("id") or ""), "kind": kind,
                    "severity": "crit" if crit else "warn", "metric": metric, "detail": note["text"], "note": note})

    for n in nodes:
        if n.get("critical") and n.get("online") is False:
            add(n, "availability", True, "", _note("nbOffline", "Critical device is offline"))
        ms = pings.get(id(n))
        if ms is not None and ((std > 1.0 and ms > mean + 2.5 * std and ms > 40) or ms > 150):
            add(n, "latency", ms > 150, f"{round(ms, 1)} ms", _note("nbSlow", f"Answers slowly (average {round(mean, 1)} ms)", ms=round(mean, 1)))
        for field, value, limit, crit, unit, note in (
            ("routeros", "cpuLoad", 85, 95, "%", _note("nbCpu", "Processor load is high")),
            ("swos", "tempC", 65, 75, "°C", _note("nbHeat", "Temperature is high")),
            ("ilo", "maxTempC", 75, 85, "°C", _note("nbHeat", "Temperature is high")),
        ):
            num = n[field].get(value) if isinstance(n.get(field), dict) else None
            if isinstance(num, (int, float)) and num >= limit:
                add(n, "cpu" if unit == "%" else "thermal", num >= crit, f"{num}{unit}", note)
    return out


def run_netbrain_analysis(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    """Types for devices without one, from the sidecar or else the local AI, the rest from the built-in rules; and what looks wrong."""
    cfg = get_netbrain_config(saved)
    if not cfg["enabled"]:
        return {"ok": True, "disabled": True, "engine": "off", "analyzedNodes": 0, "suggestions": [], "anomalies": []}
    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)]
    unknown = {str(n.get("id") or ""): n for n in nodes if n.get("id") and _is_unknown(n)}
    engine = _note("nbEngineRules", "Built-in rules")
    suggestions: list[dict[str, Any]] = []
    anomalies = _anomalies(nodes)
    ai_cfg = saved.get("ai") if isinstance(saved.get("ai"), dict) else {}

    if cfg["sidecarUrl"]:
        try:
            ext = _ask_sidecar(cfg["sidecarUrl"], nodes)
            suggestions = _suggestions(ext.get("suggestions"), unknown, cfg["minConfidence"])
            seen = {(a["nodeId"], a["kind"]) for a in anomalies}
            for a in ext.get("anomalies") if isinstance(ext.get("anomalies"), list) else []:
                if isinstance(a, dict) and (str(a.get("nodeId") or ""), a.get("kind")) not in seen:
                    anomalies.append({"nodeId": str(a.get("nodeId") or ""), "label": str(a.get("label") or ""), "kind": str(a.get("kind") or ""),
                                      "severity": "crit" if a.get("severity") == "crit" else "warn", "metric": str(a.get("metric") or ""),
                                      "detail": str(a.get("detail") or ""), "note": _note("", str(a.get("detail") or ""))})
            engine = _note("", str(ext.get("engine") or "sidecar")[:60])
        except Exception:
            engine = _note("nbEngineSilent", "Built-in rules ({name} does not answer)", name=url_without_secrets(cfg["sidecarUrl"]))
    elif ai_cfg.get("enabled") and str(ai_cfg.get("baseUrl") or "").strip() and unknown:
        model = str(ai_cfg.get("model") or "llama3.2").strip()
        try:
            suggestions = _suggestions(_ask_ai(ai_cfg, list(unknown.values())[:12]), unknown, cfg["minConfidence"])
            engine = _note("nbEngineAi", f"Local AI: {model}", model=model)
        except Exception:
            engine = _note("nbEngineSilent", "Built-in rules ({name} does not answer)", name=model)

    done = {s["nodeId"] for s in suggestions}
    for nid, n in unknown.items():
        found = _classify_device_local(n) if nid not in done else None
        if found and found[1] >= cfg["minConfidence"]:
            suggestions.append(_suggestion(n, *found))
    suggestions.sort(key=lambda x: -x["confidence"])
    return {
        "ok": True,
        "engine": engine["text"].replace("{name}", str(engine["params"].get("name", ""))),
        "engineNote": engine,
        "analyzedNodes": len(nodes),
        "suggestions": suggestions[:30],
        "anomalies": anomalies[:30],
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def apply_netbrain_suggestion(topology: dict[str, Any], node_id: str, category: str) -> dict[str, Any]:
    nid = str(node_id or "").strip()
    cat = str(category or "").strip().lower()
    if not nid or cat not in CATEGORIES:
        raise ValueError("Valid nodeId and category are required")
    for n in (topology.get("nodes") or []):
        if isinstance(n, dict) and str(n.get("id") or "") == nid:
            n["category"] = cat
            return {"ok": True, "nodeId": nid, "category": cat}
    raise ValueError("Node not found")


def _route_netbrain_config_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_netbrain_config(req.settings())})


def _route_netbrain_config_post(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, req.update_settings(lambda cur: save_netbrain_config(cur, body)))


def _route_netbrain_analyze(req: Any) -> None:
    saved = req.settings()
    req.send(200, {**run_netbrain_analysis({**saved, "ai": req.service("local_ai")}, req.topology()), "config": get_netbrain_config(saved)})


def _route_netbrain_apply(req: Any) -> None:
    body = req.body(allow_empty=True)
    with req.service("scan_lock"):
        topo = req.topology()
        res = apply_netbrain_suggestion(topo, str(body.get("nodeId") or ""), str(body.get("category") or ""))
        version = _bump_and_save(req, topo)
    req.send(200, {**res, "version": version, "topology": topo})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v52/netbrain/config",     _route_netbrain_config_get,   None),
    ("GET",  "/api/v52/netbrain/analyze",    _route_netbrain_analyze,      None),
    ("POST", "/api/v52/netbrain/config",     _route_netbrain_config_post,  None),
    ("POST", "/api/v52/netbrain/apply",      _route_netbrain_apply,        None),
]
