"""Pure-Python PCAP and PCAPNG inspector: extracts HTTP, DNS, and TLS ClientHello/SNI handshakes."""
from __future__ import annotations

import ipaddress
import struct
from typing import Any

from lannoc_common import KeyedError

MAX_BYTES = 11 * 1024 * 1024  # as base64 it has to fit into a request (16 MB)
MAX_ITEMS = 500


def bad_file() -> KeyedError:
    mb = MAX_BYTES // (1024 * 1024)
    return KeyedError("pcapErrFile", f"This file can't be read. Choose a .pcap or .pcapng file of up to {mb} MB.", {"mb": mb})

_HTTP_METHODS = (b"GET ", b"POST ", b"PUT ", b"DELETE ", b"HEAD ", b"OPTIONS ", b"PATCH ", b"HTTP/1.")
_DNS_QTYPES = {1: "A", 2: "NS", 5: "CNAME", 6: "SOA", 12: "PTR", 15: "MX", 16: "TXT", 28: "AAAA", 33: "SRV", 65: "HTTPS", 255: "ANY"}
_DNS_RCODES = {0: "NOERROR", 1: "FORMERR", 2: "SERVFAIL", 3: "NXDOMAIN", 4: "NOTIMP", 5: "REFUSED"}
_TLS_VERSIONS = {0x0300: "SSL 3.0", 0x0301: "TLS 1.0", 0x0302: "TLS 1.1", 0x0303: "TLS 1.2", 0x0304: "TLS 1.3"}


def _iter_pcap_packets(data: bytes) -> tuple[str, list[tuple[float, int, bytes]]]:
    if len(data) < 24:
        raise bad_file()
    magic = data[:4]
    if magic in (b"\xd4\xc3\xb2\xa1", b"\xa1\xb2\xc3\xd4", b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d"):
        endian = "<" if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1") else ">"
        nano = magic in (b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d")
        _vmaj, _vmin, _tz, _sf, _snap, linktype = struct.unpack(endian + "HHiIII", data[4:24])
        off = 24
        out: list[tuple[float, int, bytes]] = []
        while off + 16 <= len(data):
            ts_sec, ts_sub, incl_len, _orig_len = struct.unpack(endian + "IIII", data[off:off + 16])
            off += 16
            if incl_len > len(data) - off:
                break
            pkt = data[off:off + incl_len]
            off += incl_len
            ts = ts_sec + (ts_sub / 1e9 if nano else ts_sub / 1e6)
            out.append((ts, linktype & 0xFFFF, pkt))
        return "pcap", out

    if magic == b"\x0a\x0d\x0d\x0a":
        # PCAPNG Section Header Block
        bom = data[8:12]
        endian = "<" if bom == b"\x4d\x3c\x2b\x1a" else ">"
        off = 0
        ifaces: list[int] = []
        out = []
        while off + 12 <= len(data):
            btype, blen = struct.unpack(endian + "II", data[off:off + 8])
            if blen < 12 or off + blen > len(data):
                break
            body = data[off + 8:off + blen - 4]
            off += blen
            if btype == 0x00000001 and len(body) >= 8:  # IDB
                linktype = struct.unpack(endian + "H", body[0:2])[0]
                ifaces.append(linktype)
            elif btype == 0x00000006 and len(body) >= 20:  # EPB
                iid, ts_hi, ts_lo, cap_len, _orig = struct.unpack(endian + "IIIII", body[:20])
                pkt = body[20:20 + cap_len]
                lt = ifaces[iid] if iid < len(ifaces) else 1
                ts = ((ts_hi << 32) | ts_lo) / 1e6
                out.append((ts, lt, pkt))
            elif btype == 0x00000003 and len(body) >= 4:  # SPB
                pkt = body[4:]
                lt = ifaces[0] if ifaces else 1
                out.append((0.0, lt, pkt))
        return "pcapng", out

    raise bad_file()


def _strip_l2(linktype: int, pkt: bytes) -> tuple[int, bytes]:
    if linktype == 1 and len(pkt) >= 14:  # Ethernet
        ethertype = struct.unpack("!H", pkt[12:14])[0]
        off = 14
        while ethertype in (0x8100, 0x88A8) and off + 4 <= len(pkt):
            ethertype = struct.unpack("!H", pkt[off + 2:off + 4])[0]
            off += 4
        return ethertype, pkt[off:]
    if linktype == 113 and len(pkt) >= 16:  # Linux SLL
        return struct.unpack("!H", pkt[14:16])[0], pkt[16:]
    if linktype == 276 and len(pkt) >= 20:  # Linux SLL2
        return struct.unpack("!H", pkt[0:2])[0], pkt[20:]
    if linktype == 101 and pkt:  # Raw IP
        ver = pkt[0] >> 4
        return (0x0800 if ver == 4 else 0x86DD if ver == 6 else 0), pkt
    if linktype == 0 and len(pkt) >= 4:  # Loopback
        fam = struct.unpack("<I", pkt[:4])[0]
        return (0x0800 if fam == 2 else 0x86DD if fam in (10, 24, 28, 30) else 0), pkt[4:]
    return 0, b""


def _parse_ip(ethertype: int, payload: bytes) -> tuple[str, str, int, bytes] | None:
    if ethertype == 0x0800 and len(payload) >= 20:
        ihl = (payload[0] & 0x0F) * 4
        if ihl < 20 or len(payload) < ihl:
            return None
        proto = payload[9]
        src = str(ipaddress.IPv4Address(payload[12:16]))
        dst = str(ipaddress.IPv4Address(payload[16:20]))
        return src, dst, proto, payload[ihl:]
    if ethertype == 0x86DD and len(payload) >= 40:
        proto = payload[6]
        src = str(ipaddress.IPv6Address(payload[8:24]))
        dst = str(ipaddress.IPv6Address(payload[24:40]))
        return src, dst, proto, payload[40:]
    return None


def _parse_dns_name(buf: bytes, offset: int, depth: int = 0) -> tuple[str, int]:
    if depth > 8:
        return "", offset
    labels: list[str] = []
    pos = offset
    jumped = False
    end_pos = offset
    while pos < len(buf):
        length = buf[pos]
        if length == 0:
            if not jumped:
                end_pos = pos + 1
            break
        if (length & 0xC0) == 0xC0:
            if pos + 1 >= len(buf):
                break
            ptr = ((length & 0x3F) << 8) | buf[pos + 1]
            if not jumped:
                end_pos = pos + 2
                jumped = True
            if ptr >= len(buf):
                break
            sub, _ = _parse_dns_name(buf, ptr, depth + 1)
            if sub:
                labels.append(sub)
            break
        pos += 1
        if pos + length > len(buf):
            break
        labels.append(buf[pos:pos + length].decode("ascii", "replace"))
        pos += length
        if not jumped:
            end_pos = pos
    return ".".join(labels), end_pos


def _parse_dns(buf: bytes) -> dict[str, Any] | None:
    if len(buf) < 12:
        return None
    _txid, flags, qdcount, ancount, _nscount, _arcount = struct.unpack("!HHHHHH", buf[:12])
    if qdcount == 0 or qdcount > 20:
        return None
    is_resp = bool(flags & 0x8000)
    rcode = flags & 0x000F
    qname, next_off = _parse_dns_name(buf, 12)
    if not qname or next_off + 4 > len(buf):
        return None
    qtype, _qclass = struct.unpack("!HH", buf[next_off:next_off + 4])
    return {
        "kind": "response" if is_resp else "query",
        "name": qname[:253],
        "qtype": _DNS_QTYPES.get(qtype, str(qtype)),
        "rcode": _DNS_RCODES.get(rcode, str(rcode)) if is_resp else "",
        "answers": ancount if is_resp else 0,
    }


def _parse_tls(buf: bytes) -> dict[str, Any] | None:
    if len(buf) < 9 or buf[0] != 0x16:  # TLS Handshake record
        return None
    rec_ver = struct.unpack("!H", buf[1:3])[0]
    if rec_ver not in (0x0300, 0x0301, 0x0302, 0x0303, 0x0304):
        return None
    hs_type = buf[5]
    if hs_type not in (0x01, 0x02):  # ClientHello or ServerHello
        return None
    if len(buf) < 43:
        return None
    hs_ver = struct.unpack("!H", buf[9:11])[0]
    pos = 43  # 5 record + 4 hs header + 2 ver + 32 random
    if pos >= len(buf):
        return None
    sid_len = buf[pos]
    pos += 1 + sid_len
    if hs_type == 0x01:
        if pos + 2 > len(buf):
            return {"kind": "ClientHello", "version": _TLS_VERSIONS.get(hs_ver, hex(hs_ver)), "sni": ""}
        cs_len = struct.unpack("!H", buf[pos:pos + 2])[0]
        pos += 2 + cs_len
        if pos >= len(buf):
            return {"kind": "ClientHello", "version": _TLS_VERSIONS.get(hs_ver, hex(hs_ver)), "sni": ""}
        comp_len = buf[pos]
        pos += 1 + comp_len
    else:
        pos += 3  # 2 cipher suite + 1 compression method
    sni = ""
    if pos + 2 <= len(buf):
        ext_end = min(len(buf), pos + 2 + struct.unpack("!H", buf[pos:pos + 2])[0])
        pos += 2
        while pos + 4 <= ext_end:
            etype, elen = struct.unpack("!HH", buf[pos:pos + 4])
            pos += 4
            if pos + elen > ext_end:
                break
            if etype == 0x0000 and elen >= 5:  # server_name
                # 2 list len, 1 name type (0 = host_name), 2 name len
                if buf[pos + 2] == 0:
                    nlen = struct.unpack("!H", buf[pos + 3:pos + 5])[0]
                    if 5 + nlen <= elen:
                        sni = buf[pos + 5:pos + 5 + nlen].decode("ascii", "replace")
            elif etype == 0x002B and elen >= 2 and hs_type == 0x02:  # supported_versions (TLS 1.3 ServerHello)
                sv = struct.unpack("!H", buf[pos:pos + 2])[0]
                if sv in _TLS_VERSIONS:
                    hs_ver = sv
            pos += elen
    return {
        "kind": "ClientHello" if hs_type == 0x01 else "ServerHello",
        "version": _TLS_VERSIONS.get(hs_ver, hex(hs_ver)),
        "sni": sni[:253],
    }


def _parse_http(buf: bytes) -> dict[str, Any] | None:
    if not any(buf.startswith(m) for m in _HTTP_METHODS):
        return None
    head = buf[:2048].split(b"\r\n\r\n", 1)[0]
    lines = head.split(b"\r\n")
    if not lines:
        return None
    first = lines[0].decode("latin-1", "replace").strip()
    if first.startswith("HTTP/"):
        parts = first.split(" ", 2)
        return {"kind": "response", "status": parts[1] if len(parts) > 1 else "", "summary": first[:200], "host": ""}
    parts = first.split(" ")
    if len(parts) < 2:
        return None
    host = ""
    for ln in lines[1:30]:
        if ln.lower().startswith(b"host:"):
            host = ln.split(b":", 1)[1].decode("latin-1", "replace").strip()[:200]
            break
    return {"kind": "request", "method": parts[0][:16], "path": parts[1][:240], "host": host, "summary": first[:200]}


def inspect_pcap_bytes(data: bytes) -> dict[str, Any]:
    """Parse raw .pcap or .pcapng bytes and extract HTTP, DNS, and TLS handshakes."""
    if not data:
        raise bad_file()
    if len(data) > MAX_BYTES:
        raise bad_file()

    fmt, packets = _iter_pcap_packets(data)
    http_rows: list[dict[str, Any]] = []
    dns_rows: list[dict[str, Any]] = []
    tls_rows: list[dict[str, Any]] = []

    for ts, linktype, raw in packets:
        etype, l3 = _strip_l2(linktype, raw)
        ip = _parse_ip(etype, l3)
        if not ip:
            continue
        src, dst, proto, l4 = ip
        if proto == 17 and len(l4) >= 8:  # UDP
            sport, dport = struct.unpack("!HH", l4[:4])
            app = l4[8:]
            if (sport == 53 or dport == 53) and len(dns_rows) < MAX_ITEMS:
                d = _parse_dns(app)
                if d:
                    dns_rows.append({"ts": round(ts, 3), "src": src, "dst": dst, **d})
        elif proto == 6 and len(l4) >= 20:  # TCP
            sport, dport = struct.unpack("!HH", l4[:4])
            doff = ((l4[12] >> 4) & 0x0F) * 4
            if doff < 20 or len(l4) <= doff:
                continue
            app = l4[doff:]
            if not app:
                continue
            if len(tls_rows) < MAX_ITEMS and app[0] == 0x16:
                tls = _parse_tls(app)
                if tls:
                    tls_rows.append({"ts": round(ts, 3), "src": f"{src}:{sport}", "dst": f"{dst}:{dport}", **tls})
                    continue
            if len(http_rows) < MAX_ITEMS:
                h = _parse_http(app)
                if h:
                    http_rows.append({"ts": round(ts, 3), "src": f"{src}:{sport}", "dst": f"{dst}:{dport}", **h})
                    continue
            if (sport == 53 or dport == 53) and len(app) > 14 and len(dns_rows) < MAX_ITEMS:
                d = _parse_dns(app[2:])
                if d:
                    dns_rows.append({"ts": round(ts, 3), "src": src, "dst": dst, **d})

    return {
        "ok": True,
        "format": fmt,
        "total_packets": len(packets),
        "http": http_rows,
        "dns": dns_rows,
        "tls": tls_rows,
    }
