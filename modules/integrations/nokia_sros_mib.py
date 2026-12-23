"""Nokia SR OS service and MPLS monitoring over the TIMETRA MIBs (SNMP v2c, stdlib only).

For 7750 SR, 7450 ESS and 7705 SAR. Polled:

* TIMETRA-SERV-MIB  svcBaseInfoTable          services (VPLS / Epipe / VPRN / IES ...), admin + oper state
* TIMETRA-SAP-MIB   sapBaseInfoTable          SAP admin / oper state, QoS policies
                    sapBaseStatsTable         ingress / egress forwarded and dropped octets (rates per poll)
                    sapIng/EgrQosQueueStats   per-queue forwarded / dropped octets
* TIMETRA-SDP-MIB   sdpInfoTable              SDP state, far end, path MTU, oper flags
                    sdpBindTable              spoke / mesh bindings, VC labels, oper flags (MTU mismatch ...)
                    sdpBindBaseStatsTable     binding forwarded octets
* TIMETRA-MPLS-MIB  vRtrMplsLspTable          LSPs, admin / oper state, adaptive + auto-bandwidth
                    vRtrMplsLspPathTable      primary / secondary / standby paths, bandwidth, fail code
* TIMETRA-LDP-NG-MIB vRtrLdpNgSessionTable    LDP sessions (SR OS 13.0 and later)
* TIMETRA-LDP-MIB   vRtrLdpSessionTable       LDP sessions on releases before 13.0 (fallback)
* TIMETRA-RSVP-MIB  vRtrRsvpSessionTable / vRtrRsvpNbrTable

Table and column numbers were checked against the published MIB definitions (TIMETRA-GLOBAL, -MPLS,
-LDP, -LDP-NG, -RSVP and -TC MIB texts). Not yet confirmed on a live 7750: an empty result is reported
as "not answered" rather than guessed at. Every table is optional: a node that does not answer one
(e.g. a 7210 without MPLS) simply leaves that section empty.

Traps: ``decode_snmp_trap`` decodes SNMPv1 and v2c trap / inform PDUs, ``classify_nokia_trap``
names TIMETRA notifications by their (verified) notification branch and reads the up / down state
from the status columns the trap carries.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any, Callable

T = "1.3.6.1.4.1.6527.3.1.2"          # tmnxSRObjs
N = "1.3.6.1.4.1.6527.3.1.3"          # tmnxSRNotifyPrefix

SVC_BASE = T + ".4.2.2.1"             # svcBaseInfoEntry          INDEX svcId
SVC_COLS = {"type": 3, "cust": 4, "descr": 6, "mtu": 7, "admin": 8, "oper": 9, "numSaps": 10, "numSdps": 11, "name": 29}
SAP_BASE = T + ".4.3.2.1"             # sapBaseInfoEntry          INDEX svcId, sapPortId, sapEncapValue
SAP_COLS = {"descr": 5, "admin": 6, "oper": 7, "ingQos": 8, "egrQos": 11}
SAP_STATS = T + ".4.3.6.1"            # sapBaseStatsEntry
SAP_STAT_COLS = {"inFwdIn": 12, "inFwdOut": 14, "inDropHi": 8, "inDropLo": 10,
                 "outDropIn": 16, "outDropOut": 18, "outFwdIn": 20, "outFwdOut": 22}
SAP_INGQ = T + ".4.3.7.1"             # sapIngQosQueueStatsEntry  INDEX svcId, port, encap, queueId
SAP_INGQ_COLS = {"fwdIn": 12, "fwdOut": 13, "dropHi": 7, "dropLo": 9}
SAP_EGRQ = T + ".4.3.8.1"             # sapEgrQosQueueStatsEntry
SAP_EGRQ_COLS = {"fwdIn": 6, "fwdOut": 8, "dropIn": 7, "dropOut": 9}
SDP_INFO = T + ".4.4.3.1"             # sdpInfoEntry              INDEX sdpId
SDP_COLS = {"delivery": 3, "farEndV4": 4, "descr": 6, "admin": 8, "oper": 9, "adminMtu": 10, "operMtu": 11,
            "flags": 26, "farEnd": 61}
SDP_BIND = T + ".4.4.4.1"             # sdpBindEntry              INDEX svcId, sdpBindId (8 octets: sdpId, vcId)
SDP_BIND_COLS = {"ingLabel": 5, "egrLabel": 6, "admin": 7, "oper": 8, "type": 10, "vcType": 17, "flags": 20}
SDP_BIND_STATS = T + ".4.4.5.1"       # sdpBindBaseStatsEntry
SDP_BIND_STAT_COLS = {"inPkts": 1, "inDropPkts": 2, "outPkts": 3, "outOctets": 4, "inOctets": 6}
LSP = T + ".6.1.1"                    # vRtrMplsLspEntry          INDEX vRtrID, vRtrMplsLspIndex
LSP_COLS = {"name": 4, "admin": 5, "oper": 6, "from": 7, "to": 8, "type": 9, "adaptive": 34, "autoBw": 50}
LSP_PATH = T + ".6.4.1"               # vRtrMplsLspPathEntry      INDEX vRtrID, lsp, tunnelIdx, tunnelInst, ingressLSRId(4)
LSP_PATH_COLS = {"type": 3, "bw": 6, "state": 8, "admin": 17, "oper": 18, "failCode": 24, "operBw": 31, "mtu": 35}
LDP_SESS = T + ".8.9.1"               # vRtrLdpSessionEntry       INDEX vRtrID, peer LDP id (6 octets)
LDP_SESS_COLS = {"state": 6, "adjType": 7, "peerAddr": 14, "upTime": 17}   # upTime: TimeInterval (1/100 s)
# vRtrLdpNgSessionEntry INDEX vRtrID, vRtrLdpNgPeerLdpIdType (ipv4(1) ipv6(2)),
# vRtrLdpNgPeerLdpId (OCTET STRING 0..18, so length-prefixed: ipv4 = .6.a.b.c.d.<label space 2 octets>)
LDP_NG_SESS = T + ".91.4.1"
LDP_NG_SESS_COLS = {"state": 7, "adjType": 8, "peerAddrType": 16, "peerAddr": 17, "upTime": 20}
RSVP_SESS = T + ".7.5.1"              # vRtrRsvpSessionEntry      INDEX vRtrID, sessionIndex
RSVP_SESS_COLS = {"state": 2, "name": 3, "endpoint": 7}
RSVP_NBR = T + ".7.10.1"              # vRtrRsvpNbrEntry          INDEX vRtrID, ifIndex, addrType, addr
RSVP_NBR_COLS = {"oper": 3}

SVC_TYPES = {0: "unknown", 1: "epipe", 3: "vpls", 4: "vprn", 5: "ies", 6: "mirror", 9: "ipipe", 10: "cpipe",
             11: "int-vpls", 12: "evpn-isa-vpls"}
ADMIN = {1: "up", 2: "down"}
SVC_OPER = {1: "up", 2: "down"}
SAP_OPER = {1: "up", 2: "down", 3: "ingressQosMismatch", 4: "egressQosMismatch", 5: "portMtuTooSmall",
            6: "svcAdminDown", 7: "iesIfAdminDown"}
SDP_OPER = {1: "up", 2: "notAlive", 3: "notReady", 4: "invalidEgressInterface", 5: "transportTunnelDown", 6: "down"}
SDP_DELIVERY = {1: "gre", 2: "mpls", 4: "l2tpv3", 5: "gre-eth-bridged"}
SDP_FLAGS = ["sdpAdminDown", "signalingSessionDown", "transportTunnelDown", "keepaliveFailure",
             "invalidEgressInterface", "noSystemIpAddress", "transportTunnelUnstable", "notOnBindingPort"]
BIND_FLAGS = ["sdpBindAdminDown", "svcAdminDown", "stitchingSvcTxDown", "sdpOperDown", "sdpPathMtuTooSmall",
              "noIngressVcLabel", "noEgressVcLabel", "svcMtuMismatch", "vcTypeMismatch", "relearnLimitExceeded",
              "iesIfAdminDown", "releasedIngressVcLabel", "labelsExhausted", "svcParamMismatch",
              "insufficientBandwidth", "pwPeerFaultStatusBits", "meshSdpDown", "notManagedByMcRing",
              "outOfResource", "mhStandby", "oamDownMepFault", "oamUpMepFault", "standbySigSlaveTxDown",
              "operGrpDown", "withdrawnIngressVcLabel", "vplsPmsiDown", "recProtSrcMac",
              "peerFaultStatusTxDown", "evpnRouteConflict", "adminLocked", "evpnP2mpConflict",
              "labelStackLimitExceeded", "vccvBfdDown", "stitchingSvcPwFault"]
MTU_FLAGS = {"sdpPathMtuTooSmall", "svcMtuMismatch"}
BIND_TYPE = {1: "spoke", 2: "mesh"}
VC_TYPES = {1: "undef", 2: "ether", 4: "vlan", 5: "mirror", 11: "ipipe", 12: "satopE1", 13: "satopT1",
            14: "satopE3", 15: "satopT3", 16: "cesopsn", 17: "cesopsnCas"}
TMNX_ADMIN = {1: "noop", 2: "up", 3: "down"}
TMNX_OPER = {1: "unknown", 2: "up", 3: "down", 4: "transition"}
LSP_TYPES = {1: "unknown", 2: "dynamic", 3: "static", 4: "bypass-only", 5: "p2mp", 6: "p2mp-auto", 7: "mpls-tp",
             8: "mesh-p2p", 9: "one-hop-p2p", 10: "sr-te", 11: "mesh-p2p-sr-te", 12: "one-hop-p2p-sr-te",
             13: "pce-init-sr-te", 15: "on-demand-sr-te", 16: "member-p2p"}
PATH_TYPES = {1: "other", 2: "primary", 3: "standby", 4: "secondary"}
PATH_STATE = {1: "unknown", 2: "active", 3: "inactive"}
LDP_STATE = {1: "nonexistent", 2: "initialized", 3: "openrec", 4: "opensent", 5: "operational"}
LDP_ADJ = {1: "link", 2: "targeted", 3: "both"}

MAX_ROWS = 8192
_PREV: dict[tuple[str, str], tuple[float, int]] = {}   # (host, key) -> (ts, octets) for per-poll rates
_PREV_LOCK = threading.Lock()


def _int(v: Any, default: int = 0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _text(v: Any) -> str:
    if isinstance(v, (bytes, bytearray)):
        try:
            return bytes(v).decode("utf-8").strip("\x00 ").strip()
        except UnicodeDecodeError:
            return bytes(v).hex()
    return str(v if v is not None else "").strip()


def _bits(v: Any, names: list[str]) -> list[str]:
    """SNMP BITS: bit 0 is the most significant bit of the first octet."""
    if isinstance(v, str):
        try:
            v = bytes.fromhex(v)
        except ValueError:
            v = v.encode("latin-1", "ignore")
    if not isinstance(v, (bytes, bytearray)):
        return []
    out = []
    for i, name in enumerate(names):
        byte, bit = divmod(i, 8)
        if byte < len(v) and v[byte] & (0x80 >> bit):
            out.append(name)
    return out


def _inet(v: Any) -> str:
    if isinstance(v, (bytes, bytearray)):
        b = bytes(v)
        if len(b) == 4:
            return ".".join(str(x) for x in b)
        if len(b) == 16:
            import ipaddress
            return str(ipaddress.IPv6Address(b))
        return _text(b)
    return _text(v)


def port_name(port_id: int, if_names: dict[str, str]) -> str:
    # On SR OS a port's TmnxPortID is also its ifIndex, so IF-MIB gives the "1/1/3" name.
    return if_names.get(str(port_id)) or f"port-{port_id}"


def encap_text(val: int) -> str:
    # TmnxEncapVal: null = 0, dot1q = VLAN (4095 = "*"), qinq = outer tag in the low 16 bits, inner in the high 16.
    if val <= 0:
        return ""
    lo, hi = val & 0xFFFF, (val >> 16) & 0xFFFF
    def tag(x: int) -> str:
        return "*" if x == 4095 else str(x)
    return f":{tag(lo)}.{tag(hi)}" if hi else f":{tag(lo)}"


def _rate(host: str, key: str, octets: int | None, now: float) -> int | None:
    if octets is None:
        return None
    with _PREV_LOCK:
        prev = _PREV.get((host, key))
        _PREV[(host, key)] = (now, octets)
    if not prev or now - prev[0] < 1 or octets < prev[1]:
        return None  # first sample, or the counter was cleared / wrapped
    return int((octets - prev[1]) * 8 / (now - prev[0]))


def _table(walk: Callable[..., list], entry: str, cols: dict[str, int], answered: dict[str, bool], failed: set[str], label: str,
           *, raw: bool = False) -> dict[tuple[int, ...], dict[str, Any]]:
    """Walk the listed columns of a table and group them by index (tuple of sub-identifiers)."""
    rows: dict[tuple[int, ...], dict[str, Any]] = {}
    any_rows = False
    for key, col in cols.items():
        prefix = f"{entry}.{col}."
        try:
            got = walk(f"{entry}.{col}", raw)
        except Exception:  # no answer, which is not the same as an empty table
            failed.add(label)
            break
        for oid, val in got:
            if not oid.startswith(prefix):
                continue
            try:
                idx = tuple(int(x) for x in oid[len(prefix):].split("."))
            except ValueError:
                continue
            rows.setdefault(idx, {})[key] = val
            any_rows = True
    answered[label] = answered.get(label, False) or any_rows
    return rows


def _octets_index(parts: tuple[int, ...], size: int) -> tuple[bytes, tuple[int, ...]]:
    """Fixed-size OCTET STRING index: `size` sub-ids (some agents add a length prefix anyway)."""
    if len(parts) > size and parts[0] == size:
        parts = parts[1:]
    return bytes(p & 0xFF for p in parts[:size]), parts[size:]


def poll_sros_services(host: str, snmp_kw: dict[str, Any], if_names: dict[str, str]) -> dict[str, Any]:
    from snmp_client import snmp_bulk_walk

    silent = 0  # questions without an answer, one after the other

    def walk(oid: str, raw: bool = False) -> list[tuple[str, Any]]:
        nonlocal silent
        if silent >= 3:
            raise TimeoutError("the device stopped answering")  # do not wait for each of the other tables too
        try:
            got = snmp_bulk_walk(host, oid, max_rows=MAX_ROWS, raw_octets=raw, **snmp_kw)
        except Exception:
            silent += 1
            raise
        silent = 0
        return got

    now = time.time()
    answered: dict[str, bool] = {}
    failed: set[str] = set()

    def table(entry: str, cols: dict[str, int], label: str, raw: bool = False) -> dict[tuple[int, ...], dict[str, Any]]:
        return _table(walk, entry, cols, answered, failed, label, raw=raw)

    svc_rows = table(SVC_BASE, SVC_COLS, "services", raw=True)
    services = []
    svc_names: dict[int, str] = {}
    for idx, r in sorted(svc_rows.items()):
        sid = idx[0]
        name = _text(r.get("name")) or str(sid)
        svc_names[sid] = name
        services.append({
            "id": sid, "name": name, "type": SVC_TYPES.get(_int(r.get("type")), str(_int(r.get("type")))),
            "customer": _int(r.get("cust")), "descr": _text(r.get("descr"))[:120], "mtu": _int(r.get("mtu")),
            "admin": ADMIN.get(_int(r.get("admin")), "?"), "oper": SVC_OPER.get(_int(r.get("oper")), "?"),
            "saps": _int(r.get("numSaps")), "sdps": _int(r.get("numSdps")),
        })

    sap_rows = table(SAP_BASE, SAP_COLS, "saps", raw=True)
    stat_rows = table(SAP_STATS, SAP_STAT_COLS, "sapStats")
    ingq = table(SAP_INGQ, SAP_INGQ_COLS, "sapQueues")
    egrq = table(SAP_EGRQ, SAP_EGRQ_COLS, "sapQueues")
    queues: dict[tuple[int, int, int], list[dict[str, Any]]] = {}
    for idx, r in sorted(ingq.items()):
        if len(idx) >= 4:
            queues.setdefault(idx[:3], []).append({"dir": "in", "queue": idx[3],
                "fwdOctets": _int(r.get("fwdIn")) + _int(r.get("fwdOut")),
                "dropOctets": _int(r.get("dropHi")) + _int(r.get("dropLo"))})
    for idx, r in sorted(egrq.items()):
        if len(idx) >= 4:
            queues.setdefault(idx[:3], []).append({"dir": "out", "queue": idx[3],
                "fwdOctets": _int(r.get("fwdIn")) + _int(r.get("fwdOut")),
                "dropOctets": _int(r.get("dropIn")) + _int(r.get("dropOut"))})
    saps = []
    for idx, r in sorted(sap_rows.items()):
        if len(idx) < 3:
            continue
        sid, pid, enc = idx[0], idx[1], idx[2]
        sap = port_name(pid, if_names) + encap_text(enc)
        st = stat_rows.get(idx, {})
        in_oct = (_int(st.get("inFwdIn")) + _int(st.get("inFwdOut"))) if st else None
        out_oct = (_int(st.get("outFwdIn")) + _int(st.get("outFwdOut"))) if st else None
        oper_n = _int(r.get("oper"))
        saps.append({
            "svcId": sid, "service": svc_names.get(sid, str(sid)), "sap": sap, "descr": _text(r.get("descr"))[:120],
            "admin": ADMIN.get(_int(r.get("admin")), "?"), "oper": "up" if oper_n == 1 else "down",
            "operReason": "" if oper_n in (1, 2) else SAP_OPER.get(oper_n, str(oper_n)),
            "ingQos": _int(r.get("ingQos")), "egrQos": _int(r.get("egrQos")),
            "inOctets": in_oct, "outOctets": out_oct,
            "inDropOctets": (_int(st.get("inDropHi")) + _int(st.get("inDropLo"))) if st else None,
            "outDropOctets": (_int(st.get("outDropIn")) + _int(st.get("outDropOut"))) if st else None,
            "inBps": _rate(host, f"sap:{sid}:{pid}:{enc}:in", in_oct, now),
            "outBps": _rate(host, f"sap:{sid}:{pid}:{enc}:out", out_oct, now),
            "queues": queues.get((sid, pid, enc), [])[:32],
        })

    sdp_rows = table(SDP_INFO, SDP_COLS, "sdps", raw=True)
    sdps = []
    for idx, r in sorted(sdp_rows.items()):
        flags = _bits(r.get("flags"), SDP_FLAGS)
        far = _inet(r.get("farEnd")) or _inet(r.get("farEndV4"))
        sdps.append({
            "id": idx[0], "descr": _text(r.get("descr"))[:120], "farEnd": far,
            "delivery": SDP_DELIVERY.get(_int(r.get("delivery")), str(_int(r.get("delivery")))),
            "admin": ADMIN.get(_int(r.get("admin")), "?"),
            "oper": "up" if _int(r.get("oper")) == 1 else "down",
            "operReason": "" if _int(r.get("oper")) in (1, 6) else SDP_OPER.get(_int(r.get("oper")), ""),
            "adminMtu": _int(r.get("adminMtu")), "operMtu": _int(r.get("operMtu")), "flags": flags,
        })
    sdp_far = {s["id"]: s["farEnd"] for s in sdps}

    bind_rows = table(SDP_BIND, SDP_BIND_COLS, "sdpBinds", raw=True)
    bstat = table(SDP_BIND_STATS, SDP_BIND_STAT_COLS, "sdpBindStats")
    binds = []
    for idx, r in sorted(bind_rows.items()):
        if len(idx) < 2:
            continue
        sid = idx[0]
        raw_id, _rest = _octets_index(idx[1:], 8)
        if len(raw_id) < 8:
            continue
        sdp_id, vc_id = int.from_bytes(raw_id[:4], "big"), int.from_bytes(raw_id[4:], "big")
        flags = _bits(r.get("flags"), BIND_FLAGS)
        st = bstat.get(idx, {})
        in_oct = _int(st.get("inOctets")) if st else None
        out_oct = _int(st.get("outOctets")) if st else None
        binds.append({
            "svcId": sid, "service": svc_names.get(sid, str(sid)), "sdpId": sdp_id, "vcId": vc_id,
            "bind": f"{sdp_id}:{vc_id}", "farEnd": sdp_far.get(sdp_id, ""),
            "type": BIND_TYPE.get(_int(r.get("type")), str(_int(r.get("type")))),
            "vcType": VC_TYPES.get(_int(r.get("vcType")), str(_int(r.get("vcType")))),
            "ingLabel": _int(r.get("ingLabel")), "egrLabel": _int(r.get("egrLabel")),
            "admin": ADMIN.get(_int(r.get("admin")), "?"), "oper": "up" if _int(r.get("oper")) == 1 else "down",
            "flags": flags, "mtuMismatch": bool(MTU_FLAGS & set(flags)),
            "inOctets": in_oct, "outOctets": out_oct,
            "inBps": _rate(host, f"bind:{sid}:{sdp_id}:{vc_id}:in", in_oct, now),
            "outBps": _rate(host, f"bind:{sid}:{sdp_id}:{vc_id}:out", out_oct, now),
        })

    lsp_rows = table(LSP, LSP_COLS, "lsps", raw=True)
    path_rows = table(LSP_PATH, LSP_PATH_COLS, "lspPaths")
    paths: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for idx, r in sorted(path_rows.items()):
        if len(idx) < 4:
            continue
        paths.setdefault((idx[0], idx[1]), []).append({
            "type": PATH_TYPES.get(_int(r.get("type")), str(_int(r.get("type")))),
            "state": PATH_STATE.get(_int(r.get("state")), "?"),
            "admin": TMNX_ADMIN.get(_int(r.get("admin")), "?"), "oper": TMNX_OPER.get(_int(r.get("oper")), "?"),
            "bwMbps": _int(r.get("bw")), "operBwMbps": _int(r.get("operBw")), "mtu": _int(r.get("mtu")),
            "failCode": _int(r.get("failCode")),
        })
    lsps = []
    for idx, r in sorted(lsp_rows.items()):
        if len(idx) < 2:
            continue
        lsps.append({
            "vrtr": idx[0], "index": idx[1], "name": _text(r.get("name")) or f"lsp-{idx[1]}",
            "admin": TMNX_ADMIN.get(_int(r.get("admin")), "?"), "oper": TMNX_OPER.get(_int(r.get("oper")), "?"),
            "from": _inet(r.get("from")), "to": _inet(r.get("to")),
            "type": LSP_TYPES.get(_int(r.get("type")), str(_int(r.get("type")))),
            "adaptive": _int(r.get("adaptive")) == 1, "autoBandwidth": _int(r.get("autoBw")) == 1,
            "paths": paths.get((idx[0], idx[1]), [])[:8],
        })

    ldp = []
    ng_rows = table(LDP_NG_SESS, LDP_NG_SESS_COLS, "ldp", raw=True)
    for idx, r in sorted(ng_rows.items()):
        if len(idx) < 3:
            continue
        id_type, n = idx[1], idx[2]
        raw_id = bytes(x & 0xFF for x in idx[3:3 + n])
        if id_type == 1 and len(raw_id) >= 4:
            peer = ".".join(str(b) for b in raw_id[:4]) + (f":{int.from_bytes(raw_id[4:6], 'big')}" if len(raw_id) >= 6 else "")
        elif id_type == 2 and len(raw_id) >= 16:
            import ipaddress
            peer = str(ipaddress.IPv6Address(raw_id[:16])) + (f"[{int.from_bytes(raw_id[16:18], 'big')}]" if len(raw_id) >= 18 else "")
        else:
            peer = raw_id.hex()
        ldp.append({
            "peer": peer,
            "state": LDP_STATE.get(_int(r.get("state")), "?"),
            "adjacency": LDP_ADJ.get(_int(r.get("adjType")), ""),
            "peerAddr": _inet(r.get("peerAddr")),
            "upSec": _int(r.get("upTime")) // 100,
        })
    # Releases before 13.0 only fill the old table.
    ldp_rows = {} if ldp else table(LDP_SESS, LDP_SESS_COLS, "ldp")
    for idx, r in sorted(ldp_rows.items()):
        raw_id, _ = _octets_index(idx[1:], 6)
        if len(raw_id) < 6:
            continue
        ldp.append({
            "peer": ".".join(str(b) for b in raw_id[:4]) + f":{int.from_bytes(raw_id[4:], 'big')}",
            "state": LDP_STATE.get(_int(r.get("state")), "?"),
            "adjacency": LDP_ADJ.get(_int(r.get("adjType")), ""),
            "peerAddr": _inet(r.get("peerAddr")),
            "upSec": _int(r.get("upTime")) // 100,
        })

    rs_rows = table(RSVP_SESS, RSVP_SESS_COLS, "rsvp", raw=True)
    rsvp_sessions = [{"name": _text(r.get("name")), "state": TMNX_OPER.get(_int(r.get("state")), "?"),
                      "endpoint": _inet(r.get("endpoint"))} for _i, r in sorted(rs_rows.items())]
    rn_rows = table(RSVP_NBR, RSVP_NBR_COLS, "rsvp")
    rsvp_nbrs = []
    for idx, r in sorted(rn_rows.items()):
        # vRtrID, ifIndex, addrType, len, addr...
        addr = ""
        if len(idx) >= 4:
            n = idx[3]
            raw = bytes(x & 0xFF for x in idx[4:4 + n])
            addr = _inet(raw)
        rsvp_nbrs.append({"ifIndex": idx[1] if len(idx) > 1 else 0, "interface": if_names.get(str(idx[1]), "") if len(idx) > 1 else "",
                          "address": addr, "oper": TMNX_OPER.get(_int(r.get("oper")), "?")})

    data: dict[str, Any] = {
        "polledAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "answered": answered,
        "failed": sorted(failed & set(_SECTIONS)),
        "services": services[:4096], "saps": saps[:8192], "sdps": sdps[:2048], "sdpBinds": binds[:8192],
        "lsps": lsps[:4096], "ldpSessions": ldp[:1024],
        "rsvpSessions": rsvp_sessions[:4096], "rsvpNeighbors": rsvp_nbrs[:1024],
    }
    data["counts"] = _counts(data)
    return data


# What a table gives: when it did not answer, record_poll() keeps the last known rows of these.
_SECTIONS = {"services": ("services",), "saps": ("saps",), "sdps": ("sdps",), "sdpBinds": ("sdpBinds",), "lsps": ("lsps",), "ldp": ("ldpSessions",),
             "rsvp": ("rsvpSessions", "rsvpNeighbors")}


def _counts(d: dict[str, Any]) -> dict[str, int]:
    down = lambda key: sum(1 for x in d[key] if x["oper"] != "up" and x["admin"] != "down")
    return {
        "services": len(d["services"]), "servicesDown": down("services"), "vpls": sum(1 for s in d["services"] if s["type"] == "vpls"),
        "saps": len(d["saps"]), "sapsDown": down("saps"), "sdps": len(d["sdps"]), "sdpsDown": down("sdps"),
        "sdpBinds": len(d["sdpBinds"]), "sdpBindsDown": down("sdpBinds"), "mtuMismatches": sum(1 for b in d["sdpBinds"] if b["mtuMismatch"]),
        "lsps": len(d["lsps"]), "lspsDown": down("lsps"),
        "ldpSessions": len(d["ldpSessions"]), "ldpDown": sum(1 for x in d["ldpSessions"] if x["state"] != "operational"),
        "rsvpNeighborsDown": sum(1 for x in d["rsvpNeighbors"] if x["oper"] != "up"),
    }


# ── State file + change detection ──────────────────────────────────────────
_STATE_LOCK = threading.Lock()


def state_path(data_dir: Path) -> Path:
    return Path(data_dir) / "nokia_sros_state.json"


def load_state(data_dir: Path) -> dict[str, Any]:
    try:
        st = json.loads(state_path(data_dir).read_text(encoding="utf-8"))
        return st if isinstance(st, dict) else {}
    except Exception:
        return {}


def _states(host_data: dict[str, Any]) -> dict[str, tuple[str, str]]:
    """key -> (state, label) for everything worth alerting on."""
    out: dict[str, tuple[str, str]] = {}
    for s in host_data.get("services") or []:
        if s.get("admin") != "down":
            out[f"svc:{s['id']}"] = (s.get("oper", "?"), f"service {s.get('name')} ({s.get('type')})")
    for s in host_data.get("saps") or []:
        if s.get("admin") != "down":
            out[f"sap:{s['svcId']}:{s['sap']}"] = (s.get("oper", "?"), f"SAP {s['sap']} in service {s.get('service')}")
    for s in host_data.get("sdps") or []:
        if s.get("admin") != "down":
            out[f"sdp:{s['id']}"] = (s.get("oper", "?"), f"SDP {s['id']} to {s.get('farEnd') or '?'}")
    for b in host_data.get("sdpBinds") or []:
        if b.get("admin") != "down":
            out[f"bind:{b['svcId']}:{b['bind']}"] = (b.get("oper", "?"), f"{b.get('type')}-sdp {b['bind']} in service {b.get('service')}")
            out[f"mtu:{b['svcId']}:{b['bind']}"] = ("mismatch" if b.get("mtuMismatch") else "ok", f"MTU on {b.get('type')}-sdp {b['bind']}")
    for x in host_data.get("lsps") or []:
        if x.get("admin") != "down":
            out[f"lsp:{x['vrtr']}:{x['name']}"] = (x.get("oper", "?"), f"LSP {x['name']} to {x.get('to') or '?'}")
    for x in host_data.get("ldpSessions") or []:
        out[f"ldp:{x['peer']}"] = (x.get("state", "?"), f"LDP session {x['peer']}")
    return out


_GOOD = {"up", "operational", "ok"}


def _save_state(data_dir: Path, st: dict[str, Any]) -> None:
    tmp = state_path(data_dir).with_suffix(".tmp")
    tmp.write_text(json.dumps(st, separators=(",", ":")), encoding="utf-8")
    tmp.replace(state_path(data_dir))


def forget_hosts(data_dir: Path, keep: set[str]) -> None:
    """Drops the devices that are no longer in the settings."""
    with _STATE_LOCK:
        st = load_state(data_dir)
        gone = [h for h in st.get("hosts") or {} if h not in keep]
        for h in gone:
            del st["hosts"][h]
        if gone:
            _save_state(data_dir, st)


def record_poll(data_dir: Path, host: str, name: str, host_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Stores a poll and returns the state changes since the previous one (nothing on the first poll). Where the device, or one
    of its tables, did not answer, the last known state stays: no answer says nothing about a service."""
    with _STATE_LOCK:
        st = load_state(data_dir)
        hosts = st.setdefault("hosts", {})
        prev = hosts.get(host) if isinstance(hosts.get(host), dict) else {}
        if host_data.get("error"):
            hosts[host] = {**prev, "host": host, "name": prev.get("name") or name, "error_key": None, "error_params": {},
                           **{k: host_data[k] for k in ("error", "error_key", "error_params") if k in host_data}}
            _save_state(data_dir, st)
            return []
        for section in host_data.get("failed") or []:
            for key in _SECTIONS[section]:
                host_data[key] = prev.get(key) or []
        if host_data.get("failed"):
            host_data["counts"] = _counts(host_data)
        events: list[dict[str, Any]] = []
        if prev.get("polledAt"):
            old, new = _states(prev), _states(host_data)
            for key, (state, label) in new.items():
                was = old.get(key, (None, ""))[0]
                if was is None or was == state:
                    continue
                bad = state not in _GOOD
                events.append({"ts": host_data.get("polledAt"), "host": host, "node": name, "key": key,
                               "severity": "critical" if bad else "info",
                               "summary": f"{name}: {label} {was} → {state}"})
            for key, (state, label) in old.items():
                if key not in new and state in _GOOD and not key.startswith("mtu:"):
                    events.append({"ts": host_data.get("polledAt"), "host": host, "node": name, "key": key,
                                   "severity": "warn", "summary": f"{name}: {label} is gone"})
        hosts[host] = dict(host_data, name=name)
        st["events"] = ((st.get("events") or []) + events)[-300:]
        _save_state(data_dir, st)
    return events


# ── Traps ──────────────────────────────────────────────────────────────────
SNMP_TRAP_OID = "1.3.6.1.6.3.1.1.4.1.0"
SYS_UPTIME0 = "1.3.6.1.2.1.1.3.0"
GENERIC_TRAPS = {0: "coldStart", 1: "warmStart", 2: "linkDown", 3: "linkUp", 4: "authenticationFailure", 5: "egpNeighborLoss"}


def decode_snmp_trap(raw: bytes) -> dict[str, Any] | None:
    """Decode an SNMPv1 Trap or SNMPv2c Trap / Inform. Returns None for anything else (e.g. SNMPv3)."""
    from snmp_client import _decode_oid, _decode_tlv, _decode_value

    try:
        tag, body, _ = _decode_tlv(raw, 0)
        if tag != 0x30:
            return None
        _, ver_b, pos = _decode_tlv(body, 0)
        version = int.from_bytes(ver_b or b"\x00", "big")
        if version not in (0, 1):
            return None
        _, comm_b, pos = _decode_tlv(body, pos)
        pdu_tag, pdu, _ = _decode_tlv(body, pos)

        def varbinds(buf: bytes) -> list[tuple[str, Any]]:
            out = []
            p = 0
            while p < len(buf):
                _, vb, p = _decode_tlv(buf, p)
                _, oid_b, p2 = _decode_tlv(vb, 0)
                vtag, val_b, _ = _decode_tlv(vb, p2)
                out.append((_decode_oid(oid_b), _decode_value(vtag, val_b)))
            return out

        if pdu_tag == 0xA4:  # SNMPv1 Trap-PDU
            _, ent_b, p = _decode_tlv(pdu, 0)
            enterprise = _decode_oid(ent_b)
            _, addr_b, p = _decode_tlv(pdu, p)
            _, gen_b, p = _decode_tlv(pdu, p)
            _, spec_b, p = _decode_tlv(pdu, p)
            _, ts_b, p = _decode_tlv(pdu, p)
            _, vbl, _ = _decode_tlv(pdu, p)
            generic = int.from_bytes(gen_b or b"\x00", "big")
            specific = int.from_bytes(spec_b or b"\x00", "big")
            trap_oid = f"{enterprise}.0.{specific}" if generic == 6 else f"1.3.6.1.6.3.1.1.5.{generic + 1}"
            return {"version": "v1", "community": comm_b.decode("utf-8", "replace"), "pdu": "trap",
                    "trapOid": trap_oid, "agentAddr": ".".join(str(b) for b in addr_b) if len(addr_b) == 4 else "",
                    "uptime": int.from_bytes(ts_b or b"\x00", "big"), "varbinds": varbinds(vbl)}
        if pdu_tag in (0xA7, 0xA6):  # SNMPv2-Trap, InformRequest
            _, rid_b, p = _decode_tlv(pdu, 0)
            _, _e, p = _decode_tlv(pdu, p)
            _, _ei, p = _decode_tlv(pdu, p)
            _, vbl, _ = _decode_tlv(pdu, p)
            vbs = varbinds(vbl)
            trap_oid = next((str(v) for o, v in vbs if o == SNMP_TRAP_OID), "")
            uptime = next((v for o, v in vbs if o == SYS_UPTIME0), 0)
            return {"version": "v2c", "community": comm_b.decode("utf-8", "replace"),
                    "pdu": "inform" if pdu_tag == 0xA6 else "trap", "requestId": int.from_bytes(rid_b or b"\x00", "big", signed=True),
                    "trapOid": trap_oid, "agentAddr": "", "uptime": uptime if isinstance(uptime, int) else 0,
                    "varbinds": [(o, v) for o, v in vbs if o not in (SNMP_TRAP_OID, SYS_UPTIME0)]}
    except Exception:
        return None
    return None


def inform_response(raw: bytes) -> bytes | None:
    """An InformRequest must be answered with a Response carrying the same request id and varbinds."""
    from snmp_client import _decode_tlv, _tlv
    try:
        tag, body, _ = _decode_tlv(raw, 0)
        _, ver_b, pos = _decode_tlv(body, 0)
        _, comm_b, pos2 = _decode_tlv(body, pos)
        pdu_tag, pdu, _ = _decode_tlv(body, pos2)
        if tag != 0x30 or pdu_tag != 0xA6:
            return None
        msg = body[:pos2] + _tlv(0xA2, pdu)
        return _tlv(0x30, msg)
    except Exception:
        return None


_FAMILIES = [
    (N + ".4.2", "service"), (N + ".4.3", "sap"), (N + ".4.4", "sdp"), (N + ".4.5", "stp"), (N + ".4.1", "customer"),
    (N + ".6", "mpls"), (N + ".7", "rsvp"), (N + ".8", "ldp"), (N + ".3", "vrtr"), (N + ".2", "hardware"), (N + ".1", "system"),
]
# status columns a TIMETRA notification carries, and how to read them
_STATUS_COLS = [
    (SVC_BASE + ".9.", "service", SVC_OPER), (SAP_BASE + ".7.", "sap", SAP_OPER), (SDP_INFO + ".9.", "sdp", SDP_OPER),
    (SDP_BIND + ".8.", "sdp-binding", {1: "up"}), (LSP + ".6.", "lsp", TMNX_OPER), (LSP_PATH + ".18.", "lsp-path", TMNX_OPER),
    (LDP_SESS + ".6.", "ldp-session", LDP_STATE), (RSVP_NBR + ".3.", "rsvp-neighbor", TMNX_OPER),
    (RSVP_SESS + ".2.", "rsvp-session", TMNX_OPER),
]
_NAME_COLS = [(SVC_BASE + ".29.", "service"), (LSP + ".4.", "lsp"), (RSVP_SESS + ".3.", "rsvp-session"), (SAP_BASE + ".5.", "sap")]


def classify_nokia_trap(trap_oid: str, varbinds: list[tuple[str, Any]]) -> dict[str, Any] | None:
    """Name a TIMETRA notification and read its up/down state. None if the trap is not from SR OS."""
    oid = str(trap_oid or "")
    if not oid.startswith("1.3.6.1.4.1.6527."):
        return None
    family = next((f for p, f in _FAMILIES if oid == p or oid.startswith(p + ".")), "nokia")
    obj, state, name, index = "", "", "", ""
    for vb_oid, val in varbinds:
        for pfx, kind, enum in _STATUS_COLS:
            if vb_oid.startswith(pfx) and not state:
                obj, index = kind, vb_oid[len(pfx):]
                n = _int(val, -1)
                state = enum.get(n, "down" if kind == "sdp-binding" else str(val))
        for pfx, _kind in _NAME_COLS:
            if vb_oid.startswith(pfx) and not name:
                name = _text(val)
    if not obj:
        obj = family
    if not index and obj == "service":
        index = ""
    good = state in ("up", "operational", "active")
    bad = bool(state) and not good and state not in ("transition", "initialized", "unknown", "?")
    label = name or (f"{obj} {index}" if index else obj)
    if family == "sap" and index:
        parts = index.split(".")
        if len(parts) >= 3:
            label = f"SAP (service {parts[0]}, port {parts[1]}{encap_text(_int(parts[2]))})"
    elif family == "sdp" and obj == "sdp-binding" and index:
        parts = [int(x) for x in index.split(".") if x.isdigit()]
        raw_id, _ = _octets_index(tuple(parts[1:]), 8)
        if len(raw_id) == 8:
            label = f"sdp-binding {int.from_bytes(raw_id[:4], 'big')}:{int.from_bytes(raw_id[4:], 'big')} (service {parts[0]})"
    summary = f"Nokia {family}: {label}" + (f" is {state}" if state else f" notification {oid.rsplit('.', 1)[-1]}")
    return {"family": family, "object": obj, "state": state, "name": name, "index": index,
            "severity": "critical" if bad else ("info" if good else "warn"), "summary": summary[:300]}


def describe_trap(trap: dict[str, Any]) -> tuple[str, str]:
    """(summary, severity) for any decoded trap, Nokia or not."""
    oid = str(trap.get("trapOid") or "")
    nk = classify_nokia_trap(oid, trap.get("varbinds") or [])
    if nk:
        return nk["summary"], nk["severity"]
    std = {"1.3.6.1.6.3.1.1.5.1": ("coldStart", "warn"), "1.3.6.1.6.3.1.1.5.2": ("warmStart", "warn"),
           "1.3.6.1.6.3.1.1.5.3": ("linkDown", "critical"), "1.3.6.1.6.3.1.1.5.4": ("linkUp", "info"),
           "1.3.6.1.6.3.1.1.5.5": ("authenticationFailure", "warn")}
    if oid in std:
        name, sev = std[oid]
        ifname = next((_text(v) for o, v in trap.get("varbinds") or [] if o.startswith("1.3.6.1.2.1.2.2.1.2.") or o.startswith("1.3.6.1.2.1.31.1.1.1.1.")), "")
        return (f"{name}{' ' + ifname if ifname else ''}", sev)
    vals = ", ".join(_text(v)[:40] for _o, v in (trap.get("varbinds") or [])[:4] if _text(v))
    return (f"Trap {oid or '?'}{': ' + vals if vals else ''}"[:300], "warn")
