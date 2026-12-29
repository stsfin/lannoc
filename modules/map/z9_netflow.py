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

import z9_listen
from z9_common import node_ipv6, now_iso, read_json, write_json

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
    "otherPackets": 0,      # datagrams that could not be decoded as NetFlow v5/v9, IPFIX or sFlow v5
    "flowsIngested": 0,
    "counterSamples": 0,    # sFlow v5 interface counter samples decoded
    "lastPacketAt": "",
    "error": "",
}
_conversations: dict[str, dict[str, Any]] = {}   # "src|dst|dport|PROTO" -> conversation
_ip_samples: dict[str, list[tuple[float, int, int, int]]] = {}  # ip -> (ts, rx, tx, packets)
_v9_templates: dict[tuple[str, int, int], list[tuple[int, int]]] = {}
_ipfix_templates: dict[tuple[str, int, int], list[tuple[int, int, int]]] = {}
_v9_pending: list[tuple[float, str, int, int, bytes]] = []
_ipfix_pending: list[tuple[float, str, int, int, bytes]] = []
_sflow_counters: dict[tuple[str, int], dict[str, Any]] = {}
_MAX_TEMPLATES = 512
_MAX_PENDING = 64
_MAX_FIELDS = 256         # of one template; routers send 20 to 60
_MAX_COUNTERS = 4096      # interfaces
_PENDING_TTL_SEC = 60.0
_sockets: list[tuple[socket.socket, threading.Thread]] = []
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


def record_flow(
    src: str,
    dst: str,
    dport: int,
    proto: Any,
    octets: int,
    pkts: int = 1,
    src_vlan: int = 0,
    dst_vlan: int = 0,
) -> None:
    """Adds one flow to the store (conversations and the per-IP window)."""
    global _dirty
    src, dst = str(src or "").strip(), str(dst or "").strip()
    if not src or not dst:
        return
    proto_s = _proto_name(proto)
    octets, pkts = max(0, int(octets or 0)), max(1, int(pkts or 1))
    sv, dv = int(src_vlan or 0), int(dst_vlan or 0)
    cross = (sv > 0 and dv > 0 and sv != dv) or (
        _subnet24(src) != _subnet24(dst) and bool(_subnet24(src)) and bool(_subnet24(dst))
    )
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
                "crossVlan": cross,
                "firstTs": now, "lastTs": now,
            }
            if sv > 0:
                conv["vlan"] = sv
        elif cross:
            conv["crossVlan"] = True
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


def _uint_be(raw: bytes) -> int:
    """A number field; 0 for one longer than 8 bytes, which no exporter sends and which could not be saved."""
    return int.from_bytes(raw, "big", signed=False) if 0 < len(raw) <= 8 else 0


def _decode_template_record(
    payload: bytes,
    pos: int,
    end: int,
    fields: list[tuple[int, int, int]],
) -> tuple[int, bool]:
    """Decodes one NetFlow v9 / IPFIX data record at payload[pos:end].

    Each field is (ie_id, length, enterprise). length == 65535 decodes IPFIX variable-length IE.
    Returns (new_pos, recorded).
    """
    src_ip = dst_ip = ""
    dport = octets = pkts = src_vlan = dst_vlan = 0
    proto: Any = "?"  # not every template has it
    for ie_id, flen, ent in fields:
        if flen == 65535:
            if pos >= end:
                return end, False
            vlen = payload[pos]
            pos += 1
            if vlen == 255:
                if pos + 2 > end:
                    return end, False
                vlen = struct.unpack("!H", payload[pos:pos + 2])[0]
                pos += 2
            if pos + vlen > end:
                return end, False
            val = payload[pos:pos + vlen]
            pos += vlen
        else:
            if flen < 0 or pos + flen > end:
                return end, False
            val = payload[pos:pos + flen]
            pos += flen
        if ent != 0:
            continue
        if ie_id == 8 and len(val) == 4:
            src_ip = socket.inet_ntop(socket.AF_INET, val)
        elif ie_id == 12 and len(val) == 4:
            dst_ip = socket.inet_ntop(socket.AF_INET, val)
        elif ie_id == 27 and len(val) == 16 and not src_ip:
            src_ip = socket.inet_ntop(socket.AF_INET6, val)
        elif ie_id == 28 and len(val) == 16 and not dst_ip:
            dst_ip = socket.inet_ntop(socket.AF_INET6, val)
        elif ie_id == 11:
            dport = _uint_be(val)
        elif ie_id == 4:
            proto = _uint_be(val)
        elif ie_id in (1, 23):
            octets = _uint_be(val) if octets == 0 else octets
        elif ie_id in (2, 24):
            pkts = _uint_be(val) if pkts == 0 else pkts
        elif ie_id in (58, 243):
            src_vlan = _uint_be(val)
        elif ie_id == 59:
            dst_vlan = _uint_be(val)
    if src_ip and dst_ip:
        record_flow(src_ip, dst_ip, dport, proto, octets, pkts or 1, src_vlan=src_vlan, dst_vlan=dst_vlan)
        return pos, True
    return pos, False


def _decode_template_flowset(payload: bytes, fields: list[tuple[int, int, int]]) -> int:
    """Decodes all data records inside one v9/IPFIX data set payload."""
    if not fields:
        return 0
    has_var = any(fl == 65535 for _, fl, _ in fields)
    min_len = sum(1 if fl == 65535 else fl for _, fl, _ in fields)
    if min_len <= 0:
        return 0
    pos, end, count = 0, len(payload), 0
    while pos + min_len <= end and count < 512:
        if not has_var and pos + min_len > end:
            break
        new_pos, ok = _decode_template_record(payload, pos, end, fields)
        if new_pos <= pos:
            break
        pos = new_pos
        if ok:
            count += 1
    return count


def _store_pending(queue: list[tuple[float, str, int, int, bytes]], exporter: str, domain: int, tid: int, payload: bytes) -> None:
    now = time.time()
    queue[:] = [item for item in queue if now - item[0] <= _PENDING_TTL_SEC]
    if len(queue) >= _MAX_PENDING:
        del queue[: len(queue) - _MAX_PENDING + 1]
    queue.append((now, exporter, domain, tid, payload))


def _replay_pending(
    queue: list[tuple[float, str, int, int, bytes]],
    exporter: str,
    domain: int,
    tid: int,
    fields: list[tuple[int, int, int]],
) -> int:
    now = time.time()
    matched: list[bytes] = []
    keep: list[tuple[float, str, int, int, bytes]] = []
    for item in queue:
        if now - item[0] > _PENDING_TTL_SEC:
            continue
        if item[1] == exporter and item[2] == domain and item[3] == tid:
            matched.append(item[4])
        else:
            keep.append(item)
    queue[:] = keep
    total = 0
    for payload in matched:
        total += _decode_template_flowset(payload, fields)
    return total


def parse_netflow_v9(data: bytes, exporter: str = "") -> tuple[bool, int]:
    """Decodes one NetFlow v9 (RFC 3954) datagram. Returns (recognized, flows_recorded)."""
    if len(data) < 20:
        return False, 0
    ver, _count, _uptime, _unix_secs, _seq, source_id = struct.unpack("!HHIIII", data[:20])
    if ver != 9:
        return False, 0
    pos, end, parsed, saw_set = 20, len(data), 0, False
    while pos + 4 <= end:
        fs_id, fs_len = struct.unpack("!HH", data[pos:pos + 4])
        if fs_len < 4 or pos + fs_len > end:
            break
        saw_set = True
        payload = data[pos + 4:pos + fs_len]
        pos += fs_len
        if fs_id == 0:  # Template FlowSet
            tp, tend = 0, len(payload)
            while tp + 4 <= tend:
                tid, fcnt = struct.unpack("!HH", payload[tp:tp + 4])
                tp += 4
                if tid < 256 or fcnt == 0 or tp + fcnt * 4 > tend:
                    break
                fields: list[tuple[int, int]] = []
                for _ in range(fcnt):
                    ft, fl = struct.unpack("!HH", payload[tp:tp + 4])
                    tp += 4
                    fields.append((ft, fl))
                if fcnt > _MAX_FIELDS:
                    continue
                with _lock:
                    if len(_v9_templates) >= _MAX_TEMPLATES:
                        _v9_templates.pop(next(iter(_v9_templates)))
                    _v9_templates[(exporter, source_id, tid)] = fields
                    fields3 = [(ft, fl, 0) for ft, fl in fields]
                    replayed = _replay_pending(_v9_pending, exporter, source_id, tid, fields3)
                parsed += replayed
        elif fs_id == 1:  # Options Template FlowSet
            continue
        elif fs_id >= 256:  # Data FlowSet
            with _lock:
                tpl = _v9_templates.get((exporter, source_id, fs_id))
                if tpl is None:
                    _store_pending(_v9_pending, exporter, source_id, fs_id, payload)
                    continue
                fields3 = [(ft, fl, 0) for ft, fl in tpl]
            parsed += _decode_template_flowset(payload, fields3)
    return saw_set, parsed


def parse_ipfix(data: bytes, exporter: str = "") -> tuple[bool, int]:
    """Decodes one IPFIX / NetFlow v10 (RFC 7011) message. Returns (recognized, flows_recorded)."""
    if len(data) < 16:
        return False, 0
    ver, msg_len, _export_time, _seq, obs_domain = struct.unpack("!HHIII", data[:16])
    if ver != 10 or msg_len < 16:
        return False, 0
    pos, end, parsed, saw_set = 16, min(len(data), msg_len), 0, False
    while pos + 4 <= end:
        set_id, set_len = struct.unpack("!HH", data[pos:pos + 4])
        if set_len < 4 or pos + set_len > end:
            break
        saw_set = True
        payload = data[pos + 4:pos + set_len]
        pos += set_len
        if set_id == 2:  # Template Set
            tp, tend = 0, len(payload)
            while tp + 4 <= tend:
                tid, fcnt = struct.unpack("!HH", payload[tp:tp + 4])
                tp += 4
                if tid < 256:
                    break
                if fcnt == 0:
                    with _lock:
                        _ipfix_templates.pop((exporter, obs_domain, tid), None)
                    continue
                fields: list[tuple[int, int, int]] = []
                ok_tpl = True
                for _ in range(fcnt):
                    if tp + 4 > tend:
                        ok_tpl = False
                        break
                    raw_ie, flen = struct.unpack("!HH", payload[tp:tp + 4])
                    tp += 4
                    ent = 0
                    if raw_ie & 0x8000:
                        if tp + 4 > tend:
                            ok_tpl = False
                            break
                        ent = struct.unpack("!I", payload[tp:tp + 4])[0]
                        tp += 4
                        raw_ie &= 0x7FFF
                    fields.append((raw_ie, flen, ent))
                if not ok_tpl:
                    break
                if fcnt > _MAX_FIELDS:
                    continue
                with _lock:
                    if len(_ipfix_templates) >= _MAX_TEMPLATES:
                        _ipfix_templates.pop(next(iter(_ipfix_templates)))
                    _ipfix_templates[(exporter, obs_domain, tid)] = fields
                    replayed = _replay_pending(_ipfix_pending, exporter, obs_domain, tid, fields)
                parsed += replayed
        elif set_id == 3:  # Options Template Set
            continue
        elif set_id >= 256:  # Data Set
            with _lock:
                tpl = _ipfix_templates.get((exporter, obs_domain, set_id))
                if tpl is None:
                    _store_pending(_ipfix_pending, exporter, obs_domain, set_id, payload)
                    continue
            parsed += _decode_template_flowset(payload, tpl)
    return saw_set, parsed


def _parse_ethernet_header(hdr: bytes) -> tuple[str, str, int, int, int]:
    """Extracts (src_ip, dst_ip, dport, proto, vlan_id) from a raw Ethernet frame header."""
    if len(hdr) < 14:
        return "", "", 0, 0, 0
    off = 12
    ethertype = struct.unpack("!H", hdr[off:off + 2])[0]
    off += 2
    vlan_id = 0
    for _ in range(2):  # 802.1Q / QinQ
        if ethertype in (0x8100, 0x88A8, 0x9100) and off + 4 <= len(hdr):
            tci, ethertype = struct.unpack("!HH", hdr[off:off + 4])
            if vlan_id == 0:
                vlan_id = tci & 0x0FFF
            off += 4
        else:
            break
    if ethertype == 0x0800 and off + 20 <= len(hdr):  # IPv4
        ihl = (hdr[off] & 0x0F) * 4
        if ihl < 20 or off + ihl > len(hdr):
            return "", "", 0, 0, vlan_id
        proto = hdr[off + 9]
        src = socket.inet_ntop(socket.AF_INET, hdr[off + 12:off + 16])
        dst = socket.inet_ntop(socket.AF_INET, hdr[off + 16:off + 20])
        l4 = off + ihl
        dport = struct.unpack("!H", hdr[l4 + 2:l4 + 4])[0] if proto in (6, 17) and l4 + 4 <= len(hdr) else 0
        return src, dst, dport, proto, vlan_id
    if ethertype == 0x86DD and off + 40 <= len(hdr):  # IPv6
        proto = hdr[off + 6]
        src = socket.inet_ntop(socket.AF_INET6, hdr[off + 8:off + 24])
        dst = socket.inet_ntop(socket.AF_INET6, hdr[off + 24:off + 40])
        l4 = off + 40
        dport = struct.unpack("!H", hdr[l4 + 2:l4 + 4])[0] if proto in (6, 17) and l4 + 4 <= len(hdr) else 0
        return src, dst, dport, proto, vlan_id
    return "", "", 0, 0, vlan_id


def parse_sflow_v5(data: bytes) -> tuple[bool, int, int]:
    """Decodes one sFlow v5 datagram (flow samples + counter samples).

    Returns (recognized, flows_recorded, counter_samples_recorded).
    """
    if len(data) < 28:
        return False, 0, 0
    ver, addr_type = struct.unpack("!II", data[:8])
    if ver != 5 or addr_type not in (1, 2):
        return False, 0, 0
    addr_len = 4 if addr_type == 1 else 16
    hdr_end = 8 + addr_len + 16
    if len(data) < hdr_end:
        return False, 0, 0
    agent_ip = socket.inet_ntop(socket.AF_INET if addr_type == 1 else socket.AF_INET6, data[8:8 + addr_len])
    _sub_agent, _seq, _uptime, num_samples = struct.unpack("!IIII", data[8 + addr_len:hdr_end])
    pos, end = hdr_end, len(data)
    flows, counters = 0, 0
    for _ in range(min(num_samples, 128)):
        if pos + 8 > end:
            break
        s_fmt, s_len = struct.unpack("!II", data[pos:pos + 8])
        pos += 8
        if s_len == 0 or pos + s_len > end:
            break
        sample = data[pos:pos + s_len]
        pos += s_len
        ent, fmt = s_fmt >> 12, s_fmt & 0xFFF
        if ent != 0:
            continue
        if fmt in (1, 3):  # Flow sample / Expanded flow sample
            if fmt == 1:
                if len(sample) < 32:
                    continue
                _sseq, _src_id, rate, _pool, _drops, _in_if, _out_if, nrec = struct.unpack("!IIIIIIII", sample[:32])
                rp = 32
            else:
                if len(sample) < 44:
                    continue
                _sseq, _st, _si, rate, _pool, _drops, _if1, _iv1, _of1, _ov1, nrec = struct.unpack("!IIIIIIIIIII", sample[:44])
                rp = 44
            rate = max(1, rate)
            parsed_hdr: tuple[str, str, int, int, int, int] | None = None
            sw_sv = sw_dv = 0
            for _ in range(min(nrec, 64)):
                if rp + 8 > len(sample):
                    break
                r_fmt, r_len = struct.unpack("!II", sample[rp:rp + 8])
                rp += 8
                if rp + r_len > len(sample):
                    break
                rec = sample[rp:rp + r_len]
                rp += r_len
                if r_fmt == 1 and len(rec) >= 16:  # Raw Packet Header
                    h_proto, frame_len, _stripped, h_size = struct.unpack("!IIII", rec[:16])
                    if h_proto == 1 and 16 + h_size <= len(rec):
                        src, dst, dport, proto, vlan_id = _parse_ethernet_header(rec[16:16 + h_size])
                        if src and dst:
                            parsed_hdr = (src, dst, dport, proto, max(frame_len, h_size), vlan_id)
                elif r_fmt == 1001 and len(rec) >= 16:  # Extended Switch Data
                    sw_sv, _sp, sw_dv, _dp = struct.unpack("!IIII", rec[:16])
            if parsed_hdr is not None:
                src, dst, dport, proto, frame_len, vlan_id = parsed_hdr
                sv = sw_sv or vlan_id
                dv = sw_dv or vlan_id
                record_flow(src, dst, dport, proto, frame_len * rate, rate, src_vlan=sv, dst_vlan=dv)
                flows += 1
        elif fmt in (2, 4):  # Counter sample / Expanded counter sample
            if fmt == 2:
                if len(sample) < 12:
                    continue
                _sseq, _src_id, nrec = struct.unpack("!III", sample[:12])
                rp = 12
            else:
                if len(sample) < 16:
                    continue
                _sseq, _st, _si, nrec = struct.unpack("!IIII", sample[:16])
                rp = 16
            for _ in range(min(nrec, 64)):
                if rp + 8 > len(sample):
                    break
                r_fmt, r_len = struct.unpack("!II", sample[rp:rp + 8])
                rp += 8
                if rp + r_len > len(sample):
                    break
                rec = sample[rp:rp + r_len]
                rp += r_len
                if r_fmt == 1 and len(rec) >= 88:  # Generic Interface Counters
                    (if_idx, _if_type, if_speed, _if_dir, _if_st,
                     in_octets, in_pkts, _in_mc, _in_bc, _in_disc, _in_err, _in_unk,
                     out_octets, out_pkts) = struct.unpack("!IIQIIQIIIIIIQI", rec[:68])
                    with _lock:
                        if len(_sflow_counters) >= _MAX_COUNTERS and (agent_ip, if_idx) not in _sflow_counters:
                            _sflow_counters.pop(next(iter(_sflow_counters)))
                        _sflow_counters[(agent_ip, if_idx)] = {
                            "agent": agent_ip, "ifIndex": if_idx, "speed": if_speed,
                            "inOctets": in_octets, "inPackets": in_pkts,
                            "outOctets": out_octets, "outPackets": out_pkts, "ts": now_iso(),
                        }
                        _state["counterSamples"] += 1
                    counters += 1
    return True, flows, counters


def parse_datagram(data: bytes, exporter: str = "") -> bool:
    """Dispatches one UDP datagram to NetFlow v5/v9, IPFIX or sFlow v5. Returns True if recognized."""
    if len(data) < 4:
        return False
    ver2 = struct.unpack("!H", data[:2])[0]
    if ver2 == 5 and parse_netflow_v5(data) > 0:
        return True
    if ver2 == 9:
        ok, _ = parse_netflow_v9(data, exporter=exporter)
        return ok
    if ver2 == 10:
        ok, _ = parse_ipfix(data, exporter=exporter)
        return ok
    ver4 = struct.unpack("!I", data[:4])[0]
    if ver4 == 5:
        ok, _, _ = parse_sflow_v5(data)
        return ok
    return False


# ── collector ────────────────────────────────────────────────────────────────
def _listen(sock: socket.socket) -> None:
    while not _stop.is_set():
        try:
            data, addr = sock.recvfrom(65535)
        except socket.timeout:
            continue
        except OSError:
            break
        with _lock:
            _state["packetsReceived"] += 1
            _state["lastPacketAt"] = now_iso()
        exporter = z9_listen.sender(addr)
        try:
            known = parse_datagram(data, exporter=exporter)
        except Exception:  # anyone can send a packet here, and one bad packet must not end the collector
            known = False
        if not known:
            with _lock:
                _state["otherPackets"] += 1


def status() -> dict[str, Any]:
    with _lock:
        return {k: _state[k] for k in ("running", "netflowPort", "sflowPort", "packetsReceived", "otherPackets",
                                       "flowsIngested", "counterSamples", "lastPacketAt", "error")}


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
    bound: list[tuple[socket.socket, threading.Thread]] = []
    errors: list[str] = []
    for port in dict.fromkeys((nf, sf)):  # one socket if both ports are the same
        if not 0 < port <= 65535:
            errors.append(f"UDP:{port}: invalid port")
            continue
        try:
            s = z9_listen.open_port(socket.SOCK_DGRAM, port, lambda x: x.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1))
        except OSError as exc:
            errors.append(f"UDP:{port}: {exc}")
            continue
        s.settimeout(1.0)
        bound.append((s, threading.Thread(target=_listen, args=(s,), name=f"lannoc-netflow-{port}", daemon=True)))
        bound[-1][1].start()
    with _lock:
        _sockets[:] = bound
        _state.update(running=bool(bound), netflowPort=nf, sflowPort=sf, error="; ".join(errors))

    def again() -> None:
        stop()
        start(nf, sf, data_dir)
    z9_listen.running("netflow", again)
    return {"ok": bool(bound), **status()}


def stop() -> dict[str, Any]:
    z9_listen.running("netflow", None)
    _stop.set()
    with _lock:
        old = _sockets[:]
        _sockets.clear()
    for s, thread in old:  # not under the lock: the thread may still need it for its last packet
        z9_listen.close(s, thread)
    with _lock:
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
        _v9_templates.clear()
        _ipfix_templates.clear()
        _v9_pending.clear()
        _ipfix_pending.clear()
        _sflow_counters.clear()
        _state.update(netflowPort=2055, sflowPort=6343, packetsReceived=0, otherPackets=0,
                      flowsIngested=0, counterSamples=0, lastPacketAt="", error="")
        _data_dir, _loaded, _dirty, _last_save = None, False, False, 0.0


# ── views (one per card, each in the shape that card reads) ────────────────────
def _labels(topology: dict[str, Any] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for n in ((topology or {}).get("nodes") or []):
        if not isinstance(n, dict):
            continue
        lbl = str(n.get("label") or n.get("id") or "")
        for ip in [*(n.get("ips") or []), *node_ipv6(n)]:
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


def conversations(topology: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Every conversation the collector remembers, with the names of the devices on the map."""
    names = _labels(topology)
    with _lock:
        rows = [dict(r) for r in _conversations.values()]
    return [{**r, "srcName": names.get(r["src"], r["src"]), "dstName": names.get(r["dst"], r["dst"])} for r in rows]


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
    """Stats ingest (/api/v52/netflow/ingest): {flows:[...]} or one {src, dst}. Only flows that were sent are counted."""
    _use_data_dir(data_dir)
    flows = body.get("flows") if isinstance(body.get("flows"), list) else [body]
    flows = [f for f in flows[:50] if isinstance(f, dict) and f.get("src") and f.get("dst")]
    if not flows:
        return {"ok": False, "error": "Send flows with src and dst."}
    for f in flows:
        record_flow(str(f["src"]), str(f["dst"]), int(f.get("dstPort") or 0), f.get("proto") or 6,
                    int(f.get("bytes") or 0), int(f.get("packets") or 1))
    return matrix_view(topology)


def _remember(req: Any, enabled: bool, port: int) -> None:
    """Every card's switch is the same switch: the collector comes back the same way after a restart."""
    req.update_settings(lambda saved: saved.__setitem__("netflow", {"enabled": enabled, "port": port}))


# ── HTTP routes (modules/core/z9_router.py) ──────────────────────────────
def route_v25_top_talkers(req: Any) -> None:
    _use_data_dir(req.data_dir)
    req.send(200, per_ip_view(req.topology()))


def route_v25_config(req: Any) -> None:
    body = req.body(allow_empty=True)
    enabled = bool(body.get("enabled"))
    port = max(1024, min(65535, int(body.get("port") or 2055)))
    _remember(req, enabled, port)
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
    res = start(int(body.get("netflowPort") or 2055), int(body.get("sflowPort") or 6343), data_dir=req.data_dir)
    if not res["ok"]:
        req.send(400, {"ok": False, "error": f"The collector could not start: {res['error']}", "error_key": "nfErrStart",
                       "error_params": {"why": res["error"]}})
        return
    _remember(req, True, res["netflowPort"])
    req.send(200, matrix_view(req.topology()))


def route_v52_stop(req: Any) -> None:
    _remember(req, False, stop()["netflowPort"])
    req.send(200, matrix_view(req.topology()))


def route_v52_ingest(req: Any) -> None:
    req.send_result(ingest_sample(req.body(allow_empty=True), topology=req.topology(), data_dir=req.data_dir))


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
        if res["ok"]:
            _remember(req, True, res["netflowPort"])
        out = {"ok": True, "running": True, "port": res["netflowPort"]} if res["ok"] else \
            {"ok": False, "error": f"Failed to bind UDP :{res['netflowPort']}: {res['error']}"}
    else:
        _remember(req, False, stop()["netflowPort"])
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
    ("GET", "/api/v59/netflow/top-talkers", route_v59_top_talkers, "stats"),
    ("POST", "/api/v59/netflow/control", route_v59_control, "stats"),
    ("POST", "/api/v59/netflow/ingest", route_v59_ingest, "stats"),
]
