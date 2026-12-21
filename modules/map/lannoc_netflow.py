"""NetFlow / sFlow collector: one UDP listener and one flow store for every NetFlow card.

Three cards read it, each in the shape it always had:
  - Infra "Top talkers" (/api/v25/*): traffic per IP over the last 5 minutes.
  - Stats flow matrix (/api/v52/netflow/*): conversations, cross-VLAN flows, NetFlow and sFlow ports.
  - RMM top talkers (/api/v59/netflow/*): the busiest flows, and an API to send flow records in.

Before, each card had its own collector and all three opened UDP 2055, so only one of them got the
router's export. Flows are saved to netflow_talkers.json (the file the RMM card always used, in its
record shape) at most every few seconds, so they survive a restart.
"""
from __future__ import annotations

import socket
import struct
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json, write_json

STORE_FILE = "netflow_talkers.json"
MAX_CONVERSATIONS = 1000
SAVE_INTERVAL_SEC = 5.0
WINDOW_SEC = 300  # the per-IP view (Infra card)
_PROTO_NAMES = {1: "ICMP", 6: "TCP", 17: "UDP", 47: "GRE", 58: "ICMPv6"}

_lock = threading.RLock()
_state: dict[str, Any] = {
    "running": False,
    "netflowPort": 2055,
    "sflowPort": 6343,
    "packetsReceived": 0,   # every UDP datagram on either port
    "otherPackets": 0,      # datagrams that are not NetFlow v5 (sFlow, IPFIX, v9): counted, not decoded
    "flowsIngested": 0,
    "lastPacketAt": "",
    "error": "",
}
_conversations: dict[str, dict[str, Any]] = {}   # "src|dst|dport|PROTO" -> conversation
_ip_samples: dict[str, list[tuple[float, int, int, int]]] = {}  # ip -> (ts, rx, tx, packets)
_sockets: list[socket.socket] = []
_stop = threading.Event()
_data_dir: Path | None = None
_loaded = False
_dirty = False
_last_save = 0.0


# ── store ────────────────────────────────────────────────────────────────────
def _subnet24(ip: str) -> str:
    parts = str(ip or "").split(".")
    return ".".join(parts[:3]) if len(parts) == 4 else ""


def _proto_name(proto: Any) -> str:
    if isinstance(proto, int) or (isinstance(proto, str) and proto.isdigit()):
        return _PROTO_NAMES.get(int(proto), str(int(proto)))
    return str(proto or "TCP").strip().upper() or "TCP"


def _use_data_dir(data_dir: Path | None) -> None:
    """Remembers where to save, and loads saved flows the first time a data dir is known."""
    global _data_dir, _loaded
    if data_dir is None:
        return
    with _lock:
        _data_dir = Path(data_dir)
        if _loaded:
            return
        _loaded = True
        saved = read_json(_data_dir / STORE_FILE, [])
        for item in saved if isinstance(saved, list) else []:
            if not isinstance(item, dict) or not item.get("src_ip"):
                continue
            src, dst = str(item["src_ip"]), str(item.get("dst_ip") or "")
            dport, proto = int(item.get("dst_port") or 0), _proto_name(item.get("proto"))
            key = f"{src}|{dst}|{dport}|{proto}"
            if key in _conversations:
                continue
            last = str(item.get("last_seen") or "")
            _conversations[key] = {
                "src": src, "dst": dst, "dstPort": dport, "proto": proto,
                "bytes": max(0, int(item.get("bytes") or 0)), "packets": max(0, int(item.get("packets") or 0)),
                "crossVlan": _subnet24(src) != _subnet24(dst) and bool(_subnet24(src)) and bool(_subnet24(dst)),
                "firstTs": str(item.get("first_seen") or last), "lastTs": last,
            }


def _to_record(c: dict[str, Any]) -> dict[str, Any]:
    """A conversation in the RMM card's record shape (also the file format)."""
    return {"src_ip": c["src"], "dst_ip": c["dst"], "dst_port": c["dstPort"], "proto": c["proto"],
            "bytes": c["bytes"], "packets": c["packets"], "last_seen": c["lastTs"], "first_seen": c["firstTs"]}


def _save(force: bool = False) -> None:
    global _dirty, _last_save
    with _lock:
        if not _dirty or _data_dir is None or (not force and time.time() - _last_save < SAVE_INTERVAL_SEC):
            return
        records = [_to_record(c) for c in _conversations.values()]
        path = _data_dir / STORE_FILE
        _dirty = False
        _last_save = time.time()
    try:
        write_json(path, records)
    except OSError:
        with _lock:
            _dirty = True


def record_flow(src: str, dst: str, dport: int, proto: Any, octets: int, pkts: int = 1) -> None:
    """Adds one flow to the store (conversations and the per-IP window)."""
    global _dirty
    src, dst = str(src or "").strip(), str(dst or "").strip()
    if not src or not dst:
        return
    proto_s = _proto_name(proto)
    octets, pkts = max(0, int(octets or 0)), max(1, int(pkts or 1))
    key = f"{src}|{dst}|{int(dport or 0)}|{proto_s}"
    now, ts = now_iso(), time.time()
    with _lock:
        conv = _conversations.get(key)
        if conv is None:
            if len(_conversations) >= MAX_CONVERSATIONS:  # drop the 100 least recently seen
                for k, _ in sorted(_conversations.items(), key=lambda kv: kv[1].get("lastTs", ""))[:100]:
                    _conversations.pop(k, None)
            conv = _conversations[key] = {
                "src": src, "dst": dst, "dstPort": int(dport or 0), "proto": proto_s, "bytes": 0, "packets": 0,
                "crossVlan": _subnet24(src) != _subnet24(dst) and bool(_subnet24(src)) and bool(_subnet24(dst)),
                "firstTs": now, "lastTs": now,
            }
        conv["bytes"] += octets
        conv["packets"] += pkts
        conv["lastTs"] = now
        for ip, rx, tx in ((src, 0, octets), (dst, octets, 0)):
            pts = _ip_samples.setdefault(ip, [])
            pts.append((ts, rx, tx, pkts))
            if len(pts) > 4000:
                cutoff = ts - WINDOW_SEC
                _ip_samples[ip] = [p for p in pts if p[0] >= cutoff]
        _state["flowsIngested"] += 1
        _dirty = True
    _save()


def parse_netflow_v5(data: bytes) -> int:
    """Records the flows of one NetFlow v5 datagram. Returns how many it held (0 if not v5)."""
    if len(data) < 24:
        return 0
    ver, count = struct.unpack("!HH", data[:4])
    if ver != 5 or count <= 0:
        return 0
    parsed, offset = 0, 24
    for _ in range(min(count, 64)):
        if offset + 48 > len(data):
            break
        rec = data[offset:offset + 48]
        offset += 48
        pkts, octets = struct.unpack("!II", rec[16:24])
        _sport, dport = struct.unpack("!HH", rec[32:36])
        record_flow(socket.inet_ntoa(rec[0:4]), socket.inet_ntoa(rec[4:8]), dport, rec[38], octets, pkts)
        parsed += 1
    return parsed


# ── collector ────────────────────────────────────────────────────────────────
def _listen(sock: socket.socket) -> None:
    sock.settimeout(1.0)
    while not _stop.is_set():
        try:
            data, _addr = sock.recvfrom(65535)
        except socket.timeout:
            continue
        except OSError:
            break
        with _lock:
            _state["packetsReceived"] += 1
            _state["lastPacketAt"] = now_iso()
        if not parse_netflow_v5(data):
            with _lock:
                _state["otherPackets"] += 1


def status() -> dict[str, Any]:
    with _lock:
        return {k: _state[k] for k in ("running", "netflowPort", "sflowPort", "packetsReceived", "otherPackets",
                                       "flowsIngested", "lastPacketAt", "error")}


def start(netflow_port: int | None = None, sflow_port: int | None = None, data_dir: Path | None = None) -> dict[str, Any]:
    """Starts the one collector (NetFlow port and sFlow port). A port left out keeps its current value.
    Already running on the same ports: nothing changes. ok is False when no port could be opened."""
    _use_data_dir(data_dir)
    with _lock:
        nf = int(netflow_port or _state["netflowPort"] or 2055)
        sf = int(sflow_port or _state["sflowPort"] or 6343)
        if _state["running"] and nf == _state["netflowPort"] and sf == _state["sflowPort"]:
            return {"ok": True, **status()}
    stop()
    _stop.clear()
    bound: list[socket.socket] = []
    errors: list[str] = []
    for port in dict.fromkeys((nf, sf)):  # one socket if both ports are the same
        if not 0 < port <= 65535:
            errors.append(f"UDP:{port}: invalid port")
            continue
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", port))
        except OSError as exc:
            errors.append(f"UDP:{port}: {exc}")
            continue
        bound.append(s)
        threading.Thread(target=_listen, args=(s,), name=f"lannoc-netflow-{port}", daemon=True).start()
    with _lock:
        _sockets[:] = bound
        _state.update(running=bool(bound), netflowPort=nf, sflowPort=sf, error="; ".join(errors))
    return {"ok": bool(bound), **status()}


def stop() -> dict[str, Any]:
    _stop.set()
    with _lock:
        for s in _sockets:
            try:
                s.close()
            except OSError:
                pass
        _sockets.clear()
        _state["running"] = False
    _save(force=True)
    return {"ok": True, **status()}


def restore_from_settings(data_dir: Path, saved: dict[str, Any]) -> dict[str, Any] | None:
    """At server start: starts the collector again if the Infra card's switch was left on."""
    cfg = (saved or {}).get("netflow") or {}
    if not isinstance(cfg, dict) or not cfg.get("enabled"):
        return None
    return start(netflow_port=int(cfg.get("port") or 2055), data_dir=data_dir)


def reset_for_tests() -> None:
    global _data_dir, _loaded, _dirty, _last_save
    stop()
    with _lock:
        _conversations.clear()
        _ip_samples.clear()
        _state.update(netflowPort=2055, sflowPort=6343, packetsReceived=0, otherPackets=0,
                      flowsIngested=0, lastPacketAt="", error="")
        _data_dir, _loaded, _dirty, _last_save = None, False, False, 0.0


# ── views (one per card, each in the shape that card reads) ────────────────────
def _labels(topology: dict[str, Any] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for n in ((topology or {}).get("nodes") or []):
        if not isinstance(n, dict):
            continue
        lbl = str(n.get("label") or n.get("id") or "")
        for ip in (n.get("ips") or []):
            if ip:
                out[str(ip).strip()] = lbl
        if n.get("ip"):
            out[str(n["ip"])] = lbl
    return out


def per_ip_view(topology: dict[str, Any] | None, window_sec: int = WINDOW_SEC) -> dict[str, Any]:
    """Infra card (/api/v25/top-talkers): bytes per IP over the last window_sec seconds."""
    names = _labels(topology)
    cutoff = time.time() - window_sec
    rows: list[dict[str, Any]] = []
    with _lock:
        for ip in list(_ip_samples):
            pts = [p for p in _ip_samples[ip] if p[0] >= cutoff]
            if not pts:
                del _ip_samples[ip]
                continue
            _ip_samples[ip] = pts
            rx, tx, pkts = sum(p[1] for p in pts), sum(p[2] for p in pts), sum(p[3] for p in pts)
            rows.append({"ip": ip, "label": names.get(ip, ip), "rxBytes": rx, "txBytes": tx, "totalBytes": rx + tx,
                         "packets": pkts, "kbps": round(((rx + tx) * 8.0) / max(1, window_sec) / 1000.0, 1)})
        st = status()
    rows.sort(key=lambda r: r["totalBytes"], reverse=True)
    collector = {"running": st["running"], "port": st["netflowPort"], "totalPackets": st["packetsReceived"], "error": st["error"]}
    return {"ok": True, "collector": collector, "windowSec": window_sec, "talkers": rows[:20]}


def matrix_view(topology: dict[str, Any] | None = None) -> dict[str, Any]:
    """Stats flow matrix (/api/v52/netflow/matrix): the 40 biggest conversations and the 8 busiest sources."""
    names = _labels(topology)
    with _lock:
        rows = sorted(_conversations.values(), key=lambda x: x.get("bytes", 0), reverse=True)[:40]
        st = status()
    talkers: dict[str, int] = {}
    total = cross = 0
    enriched = []
    for r in rows:
        b = int(r.get("bytes") or 0)
        total += b
        talkers[r["src"]] = talkers.get(r["src"], 0) + b
        cross += 1 if r.get("crossVlan") else 0
        enriched.append({**r, "srcName": names.get(r["src"], r["src"]), "dstName": names.get(r["dst"], r["dst"]),
                         "mb": round(b / (1024 * 1024), 2)})
    top = [{"ip": ip, "name": names.get(ip, ip), "bytes": b, "mb": round(b / (1024 * 1024), 2)}
           for ip, b in sorted(talkers.items(), key=lambda kv: kv[1], reverse=True)[:8]]
    return {"ok": True, **{k: st[k] for k in ("running", "netflowPort", "sflowPort", "packetsReceived", "flowsIngested",
                                               "lastPacketAt", "error")},
            "totalMb": round(total / (1024 * 1024), 2), "crossVlanCount": cross, "topTalkers": top, "conversations": enriched}


def flows_view(data_dir: Path | None = None, limit: int = 25) -> dict[str, Any]:
    """RMM card (/api/v59/netflow/top-talkers): the busiest flows in record shape."""
    _use_data_dir(data_dir)
    with _lock:
        ranked = sorted(_conversations.values(), key=lambda x: int(x.get("bytes") or 0), reverse=True)
        st = status()
        total = len(_conversations)
    talkers = [{k: v for k, v in _to_record(c).items() if k != "first_seen"} for c in ranked[:max(1, min(100, limit))]]
    return {"ok": True, "running": st["running"], "port": st["netflowPort"], "talkers": talkers, "total_flows": total}


# ── ingest (API) ─────────────────────────────────────────────────────────────
def ingest_records(data_dir: Path | None, records: Any) -> dict[str, Any]:
    """RMM ingest (/api/v59/netflow/ingest): records with src_ip, dst_ip, dst_port, proto, bytes, packets."""
    if not isinstance(records, list):
        return {"ok": False, "error": "records must be a list"}
    _use_data_dir(data_dir)
    for rec in records[:1000]:
        if isinstance(rec, dict) and str(rec.get("src_ip") or "").strip():
            record_flow(str(rec["src_ip"]), str(rec.get("dst_ip") or ""), int(rec.get("dst_port") or 0),
                        rec.get("proto") or "TCP", int(rec.get("bytes") or 0), int(rec.get("packets") or 1))
    _save()
    with _lock:
        tracked = len(_conversations)
    return {"ok": True, "ingested": len(records), "tracked_flows": tracked}


def ingest_sample(body: dict[str, Any], topology: dict[str, Any] | None = None, data_dir: Path | None = None) -> dict[str, Any]:
    """Stats ingest (/api/v52/netflow/ingest): {flows:[...]} or one {src, dst}; an empty body adds
    example flows between devices on the map, so the matrix can be tried without a router."""
    _use_data_dir(data_dir)
    flows = body.get("flows")
    if isinstance(flows, list) and flows:
        for f in flows[:50]:
            if isinstance(f, dict):
                record_flow(str(f.get("src") or ""), str(f.get("dst") or ""), int(f.get("dstPort") or 443),
                            f.get("proto") or 6, int(f.get("bytes") or 125000), int(f.get("packets") or 90))
    elif body.get("src") and body.get("dst"):
        record_flow(str(body["src"]), str(body["dst"]), int(body.get("dstPort") or 443), body.get("proto") or 6,
                    int(body.get("bytes") or 250000), int(body.get("packets") or 180))
    else:
        nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict) and (n.get("ips") or n.get("ip"))]
        ips = [((n.get("ips") or [n.get("ip")])[0]) for n in nodes[:8] if ((n.get("ips") or [n.get("ip")])[0])]
        if len(ips) < 2:
            ips = ["192.168.0.10", "192.168.0.1", "192.168.0.50", "10.20.0.15"]
        for s_ip, d_ip, dp, pr, b, p in (
            (ips[0], ips[1], 443, 6, 48_500_000, 34_200),
            (ips[min(2, len(ips) - 1)], ips[0], 445, 6, 128_000_000, 89_000),
            (ips[0], "1.1.1.1", 53, 17, 1_450_000, 12_400),
            (ips[-1], ips[1], 22, 6, 6_200_000, 8_100),
        ):
            record_flow(s_ip, d_ip, dp, pr, b, p)
    return matrix_view(topology)


# ── HTTP routes (modules/core/lannoc_router.py) ──────────────────────────────
def route_v25_top_talkers(req: Any) -> None:
    _use_data_dir(req.data_dir)
    req.send(200, per_ip_view(req.topology()))


def route_v25_config(req: Any) -> None:
    body = req.body(allow_empty=True)
    enabled = bool(body.get("enabled"))
    port = max(1024, min(65535, int(body.get("port") or 2055)))
    req.update_settings(lambda saved: saved.__setitem__("netflow", {"enabled": enabled, "port": port}))
    if enabled:
        res = start(netflow_port=port, data_dir=req.data_dir)
        res = {"ok": res["ok"], "running": res["running"], "port": port, **({"error": res["error"]} if not res["ok"] else {})}
    else:
        stop()
        res = {"ok": True, "running": False, "port": port}
    req.send(200, {**res, "collector": per_ip_view(None)["collector"]})


def route_v52_matrix(req: Any) -> None:
    _use_data_dir(req.data_dir)
    req.send(200, matrix_view(req.topology()))


def route_v52_start(req: Any) -> None:
    body = req.body(allow_empty=True)
    start(int(body.get("netflowPort") or 2055), int(body.get("sflowPort") or 6343), data_dir=req.data_dir)
    req.send(200, matrix_view(req.topology()))


def route_v52_stop(req: Any) -> None:
    stop()
    req.send(200, matrix_view(req.topology()))


def route_v52_ingest(req: Any) -> None:
    req.send(200, ingest_sample(req.body(allow_empty=True), topology=req.topology(), data_dir=req.data_dir))


def route_v59_top_talkers(req: Any) -> None:
    try:
        lim = int(req.query("limit", "25") or 25)
    except ValueError:
        lim = 25
    req.send(200, flows_view(req.data_dir, limit=lim))


def route_v59_control(req: Any) -> None:
    body = req.body(allow_empty=True)
    if str(body.get("action") or "").lower() == "start":
        res = start(netflow_port=max(1, min(65535, int(body.get("port") or 2055))), data_dir=req.data_dir)
        out = {"ok": True, "running": True, "port": res["netflowPort"]} if res["ok"] else \
            {"ok": False, "error": f"Failed to bind UDP :{res['netflowPort']}: {res['error']}"}
    else:
        stop()
        out = {"ok": True, "running": False}
    req.send_result(out)


def route_v59_ingest(req: Any) -> None:
    req.send_result(ingest_records(req.data_dir, req.body(allow_empty=True).get("records") or []))


ROUTES = [
    ("GET", "/api/v25/top-talkers", route_v25_top_talkers, "stats"),
    ("POST", "/api/v25/netflow/config", route_v25_config, "stats"),
    ("GET", "/api/v52/netflow/matrix", route_v52_matrix, "stats"),
    ("POST", "/api/v52/netflow/start", route_v52_start, "stats"),
    ("POST", "/api/v52/netflow/stop", route_v52_stop, "stats"),
    ("POST", "/api/v52/netflow/ingest", route_v52_ingest, "stats"),
    ("GET", "/api/v59/netflow/top-talkers", route_v59_top_talkers, "rmm"),
    ("POST", "/api/v59/netflow/control", route_v59_control, "rmm"),
    ("POST", "/api/v59/netflow/ingest", route_v59_ingest, "rmm"),
]
