"""Reads DNS records from text: a zone file (BIND) or what `dnscontrol get-zones --format=js` prints."""
from __future__ import annotations

import json
import re
import textwrap
from typing import Any


def _norm_domain(raw: Any) -> str:
    return str(raw or "").strip().lower().rstrip(".")


def _relative_label(owner: str, origin: str, domain: str) -> str | None:
    """Turn a zone-file owner name into a label relative to `domain` ('@' for the apex).

    Fully qualified names (trailing dot) are taken as written; others are relative to $ORIGIN.
    Names outside the zone return None."""
    o = owner.strip()
    if o in ("@", ""):
        fqdn = origin
    elif o.endswith("."):
        fqdn = o[:-1].lower()
    else:
        fqdn = f"{o.lower()}.{origin}" if origin else o.lower()
    fqdn = fqdn.rstrip(".")
    if fqdn == domain:
        return "@"
    if fqdn.endswith("." + domain):
        return fqdn[: -(len(domain) + 1)]
    return None


def _seconds(raw: str) -> int:
    """A TTL of a zone file: 3600, 1h or 1d12h."""
    if raw.isdigit():
        return int(raw)
    return sum(int(n) * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[u] for n, u in re.findall(r"(\d+)([smhdw])", raw.lower()))


def _zone_lines(text: str) -> list[str]:
    """The lines of a zone file without comments, and with a record in ( … ) on one line."""
    out, line, depth, quoted, i = [], "", 0, False, 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            line += text[i:i + 2]
            i += 2
            continue
        if ch == '"':
            quoted = not quoted
        if ch == "\n":
            quoted = False
            if depth:
                line += " "
            else:
                out.append(line)
                line = ""
        elif quoted or ch not in "();":
            line += ch
        elif ch == ";":
            while i + 1 < len(text) and text[i + 1] != "\n":
                i += 1
        else:
            depth = max(0, depth + (1 if ch == "(" else -1))
            line += " "
        i += 1
    return [*out, line]


def _js_text(raw: str) -> str:
    try:
        return str(json.loads(f'"{raw}"'))
    except ValueError:
        return raw.replace('\\"', '"').replace("\\\\", "\\")


def parse_zone_records_text(raw_text: str, domain: str = "") -> list[dict[str, Any]]:
    """Parse records from DNSControl `get-zones --format=js` output or a BIND zone file.

    BIND owner names are made relative to `domain` (FQDNs like `www.example.com.` become `www`)."""
    records: list[dict[str, Any]] = []
    if not raw_text:
        return records
    dom = _norm_domain(domain)

    text = r'\s*"((?:[^"\\]|\\.)*)"\s*'
    number = r"\s*(\d+)\s*"
    more = r"((?:,\s*[A-Z_]+(?:\([^)]*\))?\s*)*)"  # TTL(600), CF_PROXY_ON
    m = re.search(r"\bDefaultTTL\((\d+)\)", raw_text)
    zone_ttl = int(m[1]) if m else 300

    def add(rtype: str, name: str, value: str, rest: str, **extra: Any) -> None:
        ttl = re.search(r"\bTTL\((\d+)\)", rest)
        rec = {"type": rtype, "name": _js_text(name), "value": _js_text(value), "ttl": int(ttl[1]) if ttl else zone_ttl, **extra}
        if "CF_PROXY_" in rest:
            rec["proxied"] = "CF_PROXY_OFF" not in rest
        records.append(rec)

    for m in re.finditer(rf"^\s*(A|AAAA|CNAME|TXT|NS|PTR)\({text},{text}{more}\)", raw_text, re.M):
        add(m[1], m[2], m[3], m[4])
    for m in re.finditer(rf"^\s*MX\({text},{number},{text}{more}\)", raw_text, re.M):
        add("MX", m[1], m[3], m[4], priority=int(m[2]))
    for m in re.finditer(rf"^\s*SRV\({text},{number},{number},{number},{text}{more}\)", raw_text, re.M):
        add("SRV", m[1], m[5], m[6], priority=int(m[2]), weight=int(m[3]), port=int(m[4]))
    for m in re.finditer(rf"^\s*CAA\({text},{text},{text}{more}\)", raw_text, re.M):
        add("CAA", m[1], m[3], m[4], tag=_js_text(m[2]))
    if records:
        return records

    # BIND zone file: `owner [ttl] [IN] type rdata` (TTL and class in either order).
    # Pasted text is often indented as a whole; remove the shared indent so owner names are seen.
    raw_text = textwrap.dedent(raw_text.expandtabs(8).strip("\n"))
    origin = dom
    default_ttl = 300
    last_owner = "@"
    rr = re.compile(r'^(\S+)?\s+(?:(\d+(?:[smhdw]\w*)?)\s+)?(?:IN\s+)?(?:(\d+(?:[smhdw]\w*)?)\s+)?(A|AAAA|CNAME|TXT|MX|NS|PTR|SRV|CAA)\s+(.+?)\s*$', re.I)
    for body in _zone_lines(raw_text):
        head = body.strip()
        if head.upper().startswith("$ORIGIN"):
            parts = head.split()
            if len(parts) > 1:
                origin = parts[1].rstrip(".").lower()
            continue
        if head.upper().startswith("$TTL"):
            parts = head.split()
            if len(parts) > 1 and parts[1][:1].isdigit():
                default_ttl = _seconds(parts[1])
            continue
        if head.startswith("$"):
            continue
        m = rr.match(body)
        if not m:
            continue
        owner = m.group(1) if (m.group(1) and not body[:1].isspace()) else last_owner
        last_owner = owner
        label = _relative_label(owner, origin, dom) if dom else owner.rstrip(".") or "@"
        if label is None:
            continue
        ttl = _seconds(m.group(2) or m.group(3) or str(default_ttl))
        rt = m.group(4).upper()
        rdata = m.group(5).strip()
        if rt in ("CNAME", "MX", "NS", "PTR", "SRV") and dom and origin != dom and not rdata.endswith("."):
            rdata = f"{rdata}.{origin}."  # relative to $ORIGIN, not to the zone
        if rt == "NS" and label == "@":
            continue  # the provider's own name servers; get-zones leaves them out too
        if rt == "TXT":
            parts = re.findall(r'"((?:[^"\\]|\\.)*)"', rdata)
            val = re.sub(r"\\(\D)", r"\1", "".join(parts) if parts else rdata)
            records.append({"type": rt, "name": label, "value": val, "ttl": ttl})
        elif rt == "MX":
            p = rdata.split(None, 1)
            if len(p) == 2 and p[0].isdigit():
                records.append({"type": "MX", "name": label, "priority": int(p[0]), "value": p[1], "ttl": ttl})
        elif rt == "SRV":
            p = rdata.split()
            if len(p) == 4 and all(x.isdigit() for x in p[:3]):
                records.append({"type": "SRV", "name": label, "priority": int(p[0]), "weight": int(p[1]),
                                "port": int(p[2]), "value": p[3], "ttl": ttl})
        elif rt == "CAA":
            p = rdata.split(None, 2)
            if len(p) == 3:
                records.append({"type": "CAA", "name": label, "tag": p[1].lower(), "value": p[2].strip('"'), "ttl": ttl})
        else:
            records.append({"type": rt, "name": label, "value": rdata.strip('"'), "ttl": ttl})
    return records
