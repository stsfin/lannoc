"""Watts and kWh of smart plugs with a meter (TP-Link Kasa TCP 9999, Kasa/Tapo KLAP, IKEA DIRIGERA, Homey, or external push), scheduled polling, and history."""
from __future__ import annotations

import ipaddress
import threading
import time
from pathlib import Path
from typing import Any

from z9_common import now_iso, read_json, to_float, write_json
from z9_secret_box import decrypt_text, encrypt_text

_LOCK = threading.Lock()
_POLL_LOCK = threading.Lock()
_LAST_POLL_TS: float = 0.0
_MAX_HISTORY = 288  # a day at 5-minute intervals


def _meters_path(data_dir: Path) -> Path:
    return Path(data_dir) / "smart_plug_meters.json"


def _config_path(data_dir: Path) -> Path:
    return Path(data_dir) / "smart_plug_meters_config.json"


def _load_config_raw(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_config_path(data_dir), {})
    return raw if isinstance(raw, dict) else {}


def get_meter_config(data_dir: Path, *, include_secret: bool = False) -> dict[str, Any]:
    cfg = _load_config_raw(data_dir)
    interval = max(1, min(1440, int(to_float(cfg.get("intervalMinutes")) or 5)))
    klap_pw = decrypt_text(data_dir, str(cfg.get("klapPassword") or ""), purpose="smart_plug_klap")
    plugs = [p for p in (cfg.get("plugs") or []) if isinstance(p, dict) and str(p.get("host") or "").strip()]
    out: dict[str, Any] = {
        "enabled": bool(cfg.get("enabled", True)),
        "intervalMinutes": interval,
        "klapUser": str(cfg.get("klapUser") or ""),
        "hasKlapPassword": bool(klap_pw),
        "plugs": plugs,
        "lastPollAt": str(cfg.get("lastPollAt") or ""),
    }
    if include_secret:
        out["klapPassword"] = klap_pw
    return out


def save_meter_config(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        cur = _load_config_raw(data_dir)
        cfg = dict(cur)
        if "enabled" in body:
            cfg["enabled"] = bool(body["enabled"])
        if "intervalMinutes" in body:
            cfg["intervalMinutes"] = max(1, min(1440, int(to_float(body["intervalMinutes"]) or 5)))
        if "klapUser" in body:
            cfg["klapUser"] = str(body["klapUser"] or "").strip()[:120]
        if "klapPassword" in body:
            pw = str(body["klapPassword"] or "")
            if pw and pw != "__KEEP__" and pw != "••••••••":
                cfg["klapPassword"] = encrypt_text(data_dir, pw, purpose="smart_plug_klap")
            elif pw == "":
                cfg["klapPassword"] = ""
        if isinstance(body.get("plugs"), list):
            cleaned = []
            for p in body["plugs"][:64]:
                if not isinstance(p, dict):
                    continue
                host = str(p.get("host") or "").strip()
                if not host:
                    continue
                kind = str(p.get("kind") or "kasa").strip().lower()
                if kind not in ("kasa", "klap"):
                    kind = "kasa"
                cleaned.append({
                    "host": host[:120],
                    "kind": kind,
                    "port": int(to_float(p.get("port")) or (80 if kind == "klap" else 9999)),
                    "label": str(p.get("label") or "")[:80],
                    "nodeId": str(p.get("nodeId") or "")[:80],
                })
            cfg["plugs"] = cleaned
        write_json(_config_path(data_dir), cfg)
    return get_meter_config(data_dir)


def parse_kasa_emeter(emeter: Any) -> tuple[float | None, float | None]:
    """Extract (watts, total_kwh) from TP-Link Kasa emeter.get_realtime (both v1 W/kWh and v2 mW/Wh)."""
    if not isinstance(emeter, dict) or emeter.get("err_code"):
        return None, None
    watts: float | None = None
    if "power_mw" in emeter and emeter["power_mw"] is not None:
        mw = to_float(emeter.get("power_mw"))
        if mw is not None:
            watts = round(max(0.0, mw / 1000.0), 2)
    elif "power" in emeter and emeter["power"] is not None:
        w = to_float(emeter.get("power"))
        if w is not None:
            watts = round(max(0.0, w), 2)

    kwh: float | None = None
    if "total_wh" in emeter and emeter["total_wh"] is not None:
        wh = to_float(emeter.get("total_wh"))
        if wh is not None:
            kwh = round(max(0.0, wh / 1000.0), 3)
    elif "total" in emeter and emeter["total"] is not None:
        tk = to_float(emeter.get("total"))
        if tk is not None:
            kwh = round(max(0.0, tk), 3)
    return watts, kwh


def _load(data_dir: Path) -> dict[str, dict[str, Any]]:
    raw = read_json(_meters_path(data_dir), {})
    return {str(k): v for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}


def record_plug_reading(
    data_dir: Path,
    plug_id: str,
    watts: float | None,
    *,
    kwh_total: float | None = None,
    label: str = "",
    source: str = "kasa",
    node_id: str = "",
    room: str | None = None,
) -> dict[str, Any]:
    pid = str(plug_id or "").strip()
    if not pid:
        raise ValueError("plugId is required")
    ts = now_iso()
    w_val = round(max(0.0, float(watts)), 2) if watts is not None else None
    k_val = round(max(0.0, float(kwh_total)), 3) if kwh_total is not None else None
    with _LOCK:
        store = _load(data_dir)
        rec = dict(store.get(pid) or {"plugId": pid, "history": []})
        rec["plugId"] = pid
        if label:
            rec["label"] = str(label)[:80]
        rec["source"] = str(source or rec.get("source") or "kasa")[:32]
        if node_id:
            rec["nodeId"] = str(node_id)[:80]
        if room is not None:  # a hub says it, also that there is none any more
            rec["room"] = str(room)[:80]
        if w_val is not None:
            rec["watts"] = w_val
        if k_val is not None:
            rec["kwhTotal"] = k_val
        rec["updatedAt"] = ts
        hist = [h for h in (rec.get("history") or []) if isinstance(h, dict)]
        if w_val is not None or k_val is not None:
            sample: dict[str, Any] = {"ts": ts}
            if w_val is not None:
                sample["watts"] = w_val
            if k_val is not None:
                sample["kwh"] = k_val
            hist.append(sample)
        rec["history"] = hist[-_MAX_HISTORY:]
        store[pid] = rec
        write_json(_meters_path(data_dir), store)
        return rec


def _given(dev: dict[str, Any], devices: list[dict[str, Any]]) -> tuple[str, str]:
    """(name, room) that somebody gave a plug. Its meter can be a part of its own in the hub, with only the name of the product;
    the parts of one product share a relationId."""
    def named(d: dict[str, Any]) -> bool:
        name = str(d.get("name") or "").strip().lower()
        return bool(name) and d.get("named", True) and name != str(d.get("model") or "").strip().lower()

    rel = str(dev.get("relationId") or "")
    parts = [dev] + [d for d in devices if rel and d is not dev and isinstance(d, dict) and str(d.get("relationId") or "") == rel]
    name = next((d["name"] for d in parts if named(d)), dev.get("name") or dev.get("id"))
    return str(name).strip(), next((str(r).strip() for d in parts if (r := d.get("room") or d.get("zone"))), "")  # Homey: zone


def record_hub_plug_meters(data_dir: Path, source: str, devices: list[dict[str, Any]]) -> int:
    """Save metered watts/kWh reported by IKEA DIRIGERA or Homey smart plugs."""
    from z9_warroom import get_smart_plug_links
    links = get_smart_plug_links(data_dir)
    count = 0
    for dev in devices or []:
        if not isinstance(dev, dict):
            continue
        watts = to_float(dev.get("watts"))
        kwh = to_float(dev.get("kwhTotal"))
        if watts is None and kwh is None:
            continue
        did = str(dev.get("id") or "").strip()
        if not did:
            continue
        pid = f"{source}:{did}"
        nid = str(links.get(pid.lower()) or links.get(did.lower()) or "")
        name, room = _given(dev, devices)
        record_plug_reading(
            data_dir,
            pid,
            watts,
            kwh_total=kwh,
            label=name,
            source=source,
            node_id=nid,
            room=room,
        )
        count += 1
    return count


def list_plug_meters(data_dir: Path) -> dict[str, Any]:
    from z9_warroom import get_smart_plug_links
    store = _load(data_dir)
    links = get_smart_plug_links(data_dir)
    meters: list[dict[str, Any]] = []
    by_node: dict[str, dict[str, Any]] = {}
    for pid, rec in sorted(store.items()):
        nid = str(links.get(pid.lower()) or rec.get("nodeId") or "")
        item = {
            "plugId": pid,
            "label": str(rec.get("label") or pid),
            "room": str(rec.get("room") or ""),
            "source": str(rec.get("source") or "kasa"),
            "nodeId": nid,
            "watts": rec.get("watts"),
            "kwhTotal": rec.get("kwhTotal"),
            "updatedAt": str(rec.get("updatedAt") or ""),
            "history": (rec.get("history") or [])[-48:],
            "historyCount": len(rec.get("history") or []),
        }
        meters.append(item)
        if nid and item.get("watts") is not None:
            by_node[nid] = {
                "plugId": pid,
                "label": item["label"],
                "watts": item["watts"],
                "kwhTotal": item["kwhTotal"],
                "updatedAt": item["updatedAt"],
                "source": item["source"],
            }
    return {"ok": True, "meters": meters, "byNode": by_node, "config": get_meter_config(data_dir)}


def poll_kasa_plug(data_dir: Path, host: str, port: int = 9999, label: str = "", node_id: str = "") -> dict[str, Any]:
    from z9_tplink import probe_tplink_smarthome
    res = probe_tplink_smarthome(host, port=port)
    if not res.get("ok"):
        return res
    watts, kwh = parse_kasa_emeter(res.get("emeter"))
    if watts is None and kwh is None:
        return {"ok": False, "error": "This plug has no energy meter.", "error_key": "errPlugNoMeter", "alias": res.get("alias"), "model": res.get("model")}
    rec = record_plug_reading(
        data_dir,
        str(host).strip(),
        watts,
        kwh_total=kwh,
        label=label or str(res.get("alias") or host),
        source="kasa",
        node_id=node_id,
    )
    return {
        "ok": True,
        "plugId": rec["plugId"],
        "label": rec.get("label", ""),
        "model": res.get("model", ""),
        "relayState": res.get("relayState"),
        "watts": rec.get("watts"),
        "kwhTotal": rec.get("kwhTotal"),
        "historyCount": len(rec.get("history") or []),
    }


def poll_klap_plug(
    data_dir: Path,
    host: str,
    username: str = "",
    password: str = "",
    port: int = 80,
    label: str = "",
    node_id: str = "",
) -> dict[str, Any]:
    from z9_tplink import probe_tplink_klap
    cfg = get_meter_config(data_dir, include_secret=True)
    user = str(username or cfg.get("klapUser") or "").strip()
    pw = str(password or cfg.get("klapPassword") or "")
    res = probe_tplink_klap(host, user, pw, port=port)
    if not res.get("ok"):
        return res
    watts, kwh = to_float(res.get("powerWatts")), to_float(res.get("totalKwh"))
    if watts is None and kwh is None:
        return {"ok": False, "error": "This plug has no energy meter.", "error_key": "errPlugNoMeter", "alias": res.get("alias"), "model": res.get("model")}
    rec = record_plug_reading(
        data_dir,
        str(host).strip(),
        watts,
        kwh_total=kwh,
        label=label or str(res.get("alias") or host),
        source="klap",
        node_id=node_id,
    )
    return {
        "ok": True,
        "plugId": rec["plugId"],
        "label": rec.get("label", ""),
        "model": res.get("model", ""),
        "relayState": res.get("relayState"),
        "watts": rec.get("watts"),
        "kwhTotal": rec.get("kwhTotal"),
        "historyCount": len(rec.get("history") or []),
    }


def _is_ip(target: str) -> bool:
    try:
        ipaddress.ip_address(str(target or "").strip())
        return True
    except ValueError:
        return False


def poll_all_scheduled_plugs(data_dir: Path) -> dict[str, Any]:
    """Poll all configured and IP-linked Kasa/KLAP smart plugs and record readings."""
    from z9_warroom import get_smart_plug_links
    cfg = get_meter_config(data_dir, include_secret=True)
    if not cfg.get("enabled"):
        return {"ok": True, "polled": 0, "skipped": True}
    targets: dict[str, dict[str, Any]] = {}
    for p in cfg.get("plugs") or []:
        h = str(p.get("host") or "").strip()
        if h:
            targets[h.lower()] = dict(p)
    links = get_smart_plug_links(data_dir)
    store = _load(data_dir)
    for tgt, nid in links.items():
        if _is_ip(tgt) and tgt.lower() not in targets:
            prev_src = str((store.get(tgt) or {}).get("source") or "kasa")
            targets[tgt.lower()] = {"host": tgt, "kind": "klap" if prev_src == "klap" else "kasa", "port": 80 if prev_src == "klap" else 9999, "nodeId": nid}
    polled = 0
    errors: list[str] = []
    for t in targets.values():
        host = str(t["host"])
        kind = str(t.get("kind") or "kasa")
        port = int(t.get("port") or (80 if kind == "klap" else 9999))
        nid = str(t.get("nodeId") or "")
        lbl = str(t.get("label") or "")
        if kind == "klap":
            res = poll_klap_plug(data_dir, host, port=port, label=lbl, node_id=nid)
        else:
            res = poll_kasa_plug(data_dir, host, port=port, label=lbl, node_id=nid)
            if not res.get("ok") and cfg.get("klapUser") and cfg.get("klapPassword"):
                res = poll_klap_plug(data_dir, host, port=80, label=lbl, node_id=nid)
        if res.get("ok"):
            polled += 1
        else:
            errors.append(f"{host}: {res.get('error') or 'poll failed'}")
    with _LOCK:
        raw = _load_config_raw(data_dir)
        raw["lastPollAt"] = now_iso()
        write_json(_config_path(data_dir), raw)
    return {"ok": True, "polled": polled, "errors": errors}


def maybe_poll_smart_plugs(data_dir: Path) -> bool:
    """Non-blocking background scheduler hook called from serve_map's periodic loop."""
    global _LAST_POLL_TS
    cfg = get_meter_config(data_dir)
    if not cfg.get("enabled"):
        return False
    interval_sec = max(60, int(cfg.get("intervalMinutes") or 5) * 60)
    now = time.time()
    if (now - _LAST_POLL_TS) < interval_sec:
        return False
    if not _POLL_LOCK.acquire(blocking=False):
        return False
    _LAST_POLL_TS = now

    def _run() -> None:
        try:
            poll_all_scheduled_plugs(data_dir)
        finally:
            _POLL_LOCK.release()

    threading.Thread(target=_run, name="z9-smart-plug-meter-poll", daemon=True).start()
    return True


def _route_meters_list(req: Any) -> None:
    res = list_plug_meters(req.data_dir)
    if not req.is_admin():  # the e-mail address of the TP-Link account and the addresses of the plugs
        res["config"] = {k: res["config"][k] for k in ("enabled", "intervalMinutes")}
    req.send(200, res)


def _route_meter_config_get(req: Any) -> None:
    cfg = get_meter_config(req.data_dir)
    req.send(200, {"ok": True, "config": cfg if req.is_admin() else {k: cfg[k] for k in ("enabled", "intervalMinutes")}})


def _route_meter_config_save(req: Any) -> None:
    body = req.body(allow_empty=False)
    cfg = save_meter_config(req.data_dir, body)
    req.send(200, {"ok": True, "config": cfg})


def _route_meter_read(req: Any) -> None:
    body = req.body(allow_empty=False)
    kind = str(body.get("kind") or "kasa").strip().lower()
    if kind == "kasa":
        host = str(body.get("host") or body.get("target") or "").strip()
        port = int(body.get("port") or 9999)
        res = poll_kasa_plug(
            req.data_dir,
            host,
            port=port,
            label=str(body.get("label") or "").strip(),
            node_id=str(body.get("nodeId") or "").strip(),
        )
        req.send(200 if res.get("ok") else 400, res)
        return
    if kind == "klap":
        host = str(body.get("host") or body.get("target") or "").strip()
        port = int(body.get("port") or 80)
        res = poll_klap_plug(
            req.data_dir,
            host,
            username=str(body.get("username") or "").strip(),
            password=str(body.get("password") or ""),
            port=port,
            label=str(body.get("label") or "").strip(),
            node_id=str(body.get("nodeId") or "").strip(),
        )
        req.send(200 if res.get("ok") else 400, res)
        return
    # Record a meter sample from another source (dirigera / homey / shelly / manual)
    plug_id = str(body.get("plugId") or body.get("target") or "").strip()
    watts = to_float(body.get("watts"))
    kwh = to_float(body.get("kwhTotal"))
    if not plug_id or (watts is None and kwh is None):
        req.send(400, {"ok": False, "error": "plugId and watts or kwhTotal are required"})
        return
    rec = record_plug_reading(
        req.data_dir,
        plug_id,
        watts,
        kwh_total=kwh,
        label=str(body.get("label") or "").strip(),
        source=kind,
        node_id=str(body.get("nodeId") or "").strip(),
    )
    req.send(200, {"ok": True, "meter": rec})


ROUTES = [
    ("GET", "/api/v62/smart-plugs/meters", _route_meters_list, None, "signed_in"),
    ("GET", "/api/v62/smart-plugs/meter-config", _route_meter_config_get, None, "signed_in"),
    ("POST", "/api/v62/smart-plugs/meter-config", _route_meter_config_save, None, "settings:write"),
    ("POST", "/api/v62/smart-plugs/meter-read", _route_meter_read, None, "settings:write"),
]
