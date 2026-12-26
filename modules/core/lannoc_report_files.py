"""The network report as a PDF or XML file, without other programs. lannoc_mail_sender.py sends it."""
from __future__ import annotations

import datetime
import re
import textwrap
import unicodedata
import xml.etree.ElementTree as ET
from typing import Any

from lannoc_common import first_node_ip

MODES = ("executive", "full", "inventory", "changes")
_LINE = 98  # characters of 9 pt Courier between the margins
_NOT_XML = re.compile("[^\\t\\n\\r\\x20-\\ud7ff\\ue000-\\ufffd\\U00010000-\\U0010ffff]")


_PLAIN = str.maketrans("łŁđĐıħĦ", "lLdDihH")  # letters that do not come apart into a letter and an accent


def _pdf_lang(lang: str) -> str:
    """The language, or English when the PDF's font has no letters for it (Cyrillic, Greek, Arabic, Chinese ...)."""
    from lannoc_page_text import ui_text
    probe = "".join(ui_text(lang, k, "") for k in ("repSecInv", "repColName", "repColStatus", "repGeneratedLbl"))
    return "en" if "?" in _pdf_text(probe) else lang


def _pdf_text(text: Any) -> str:
    """Text in the letters the PDF's own font has (Western European); others lose their accent, or become a "?"."""
    out = []
    for ch in str(text or "").replace("→", "->").translate(_PLAIN):
        if ord(ch) < 32:
            continue
        try:
            ch.encode("cp1252")
            out.append(ch)
        except UnicodeEncodeError:
            out.append(unicodedata.normalize("NFKD", ch).encode("cp1252", "ignore").decode("cp1252") or "?")
    return "".join(out)


def _pdf_escape(text: str) -> str:
    return _pdf_text(text).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrapped(line: str) -> list[str]:
    if len(line) <= _LINE:
        return [line]
    indent = " " * (len(line) - len(line.lstrip()) + 4)
    return textwrap.wrap(line, _LINE, subsequent_indent=indent, drop_whitespace=True, replace_whitespace=False) or [line]


def _clean_mode(mode: Any) -> str:
    m = str(mode or "").strip().lower()
    return m if m in MODES else "executive"


def days_left(entry: dict[str, Any]) -> int | None:
    """Days until a tracked domain or certificate expires, counted now: the saved number is from its last check."""
    try:
        end = datetime.datetime.fromisoformat(str(entry.get("expiresAt") or "").replace("Z", "+00:00"))
        if end.tzinfo is None:
            end = end.replace(tzinfo=datetime.timezone.utc)
        return int((end - datetime.datetime.now(datetime.timezone.utc)).total_seconds() // 86400)
    except ValueError:
        left = entry.get("daysLeft")
        return left if isinstance(left, int) else None


def build_report_lines(
    topo: dict[str, Any],
    mode: str = "executive",
    history_payload: dict[str, Any] | None = None,
    baseline_diff: dict[str, Any] | None = None,
    tracked_certs: list[dict[str, Any]] | None = None,
    wan_latency: dict[str, Any] | None = None,
    lang: str = "en",
) -> tuple[str, list[str]]:
    """Build structured report title and lines for executive, full, inventory, or changes modes, in ``lang``."""
    from lannoc_page_text import fmt_text
    t = lambda k, fb, **kw: fmt_text(lang, k, fb, **kw)
    m = _clean_mode(mode)
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    links = [l for l in (topo.get("links") or []) if isinstance(l, dict)]
    now_str = datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    online = sum(1 for n in nodes if n.get("online") is True)
    offline = sum(1 for n in nodes if n.get("online") is False)
    crit_down = [n for n in nodes if n.get("critical") and n.get("online") is False]

    title = {
        "executive": t("repTitleExec", "Z9 Control Center Executive Summary Report"),
        "full": t("repTitleFull", "Z9 Control Center Full Network Report"),
        "inventory": t("repTitleInv", "Z9 Control Center Device Inventory Report"),
        "changes": t("repTitleChg", "Z9 Control Center Changes & Drift Report"),
    }[m]
    lines: list[str] = [
        title,
        f"{t('repGeneratedLbl', 'Generated')}: {now_str}",
        f"{t('repModeLbl', 'Mode')}: {m.upper()}",
        "-" * 78,
    ]

    if m in ("executive", "full"):
        lines.append(t("repSecExec", "EXECUTIVE SUMMARY"))
        lines.append(f"  {t('repTotalDevs', 'Total Devices')}: {len(nodes)}   {t('repOnlineLbl', 'Online')}: {online}   {t('repOfflineLbl', 'Offline')}: {offline}   {t('repLinksLbl', 'Links')}: {len(links)}")
        lines.append(f"  {t('repCritDown', 'Critical Devices Offline')}: {len(crit_down)}")
        if isinstance(wan_latency, dict) and wan_latency.get("internetMs") is not None:
            gw = f"   Gateway: {wan_latency['gwMs']} ms" if wan_latency.get("gwMs") is not None else ""
            lines.append(f"  {t('repWanLatency', 'WAN Latency')}: {wan_latency['internetMs']} ms{gw}   {t('repLossLbl', 'Loss')}: {wan_latency.get('lossPct') or 0}%")
        if crit_down:
            lines.append(f"  [!] {t('repCritDown', 'Critical Devices Offline')}: " + ", ".join(str(n.get("label") or n.get("id")) for n in crit_down))
        expiring = [(days_left(c), c) for c in (tracked_certs or []) if isinstance(c, dict)]
        expiring = sorted(((d, c) for d, c in expiring if d is not None and d <= number_or(c.get("warnDays"), 14)), key=lambda x: x[0])
        if expiring:
            lines.append(f"  [!] {t('repDigestCerts', 'Expiring certificates')}:")
            for d, c in expiring:
                when = f"{d}d left" if d >= 0 else f"expired {-d}d ago"
                lines.append(f"      - {str(c.get('type') or '').upper()} {c.get('target')} ({when})")
        lines.append("")

    if m == "changes" and not isinstance(baseline_diff, dict):
        lines += [t("repSecDrift", "TOPOLOGY DRIFT / BASELINE COMPARISON"), f"  {t('repNoBaseline', 'No golden baseline is saved, so there is nothing to compare with.')}", ""]
    if isinstance(baseline_diff, dict) and m != "inventory":
        lines.append(t("repSecDrift", "TOPOLOGY DRIFT / BASELINE COMPARISON"))
        miss_n = baseline_diff.get("missingNodes") or []
        add_n = baseline_diff.get("addedNodes") or []
        chg_n = baseline_diff.get("changedNodes") or []
        lines.append(f"  {t('repTotalDevs', 'Total Devices')}: {len(miss_n)} -, {len(add_n)} +, {len(chg_n)} ~   "
                     f"{t('repLinksLbl', 'Links')}: {len(baseline_diff.get('missingLinks') or [])} -, {len(baseline_diff.get('addedLinks') or [])} +")
        most = 10 if m == "executive" else 200
        by_id = {str(n.get("id")): n for n in nodes if isinstance(n, dict)}
        for x in add_n[:most]:
            ips = x.get("ips") or (by_id.get(str(x.get("id"))) or {}).get("ips") or []
            lines.append(f"    + {x.get('label') or x.get('id')}" + (f" ({', '.join(str(i) for i in ips)})" if ips else ""))
        for x in miss_n[:most]:
            lines.append(f"    - {x.get('label') or x.get('id')}")
        for x in chg_n[:most]:
            what = "; ".join(str(c) for c in (x.get("changes") or [])) or str(x.get("summary") or "")
            lines.append(f"    ~ {x.get('label') or x.get('id')}" + (f" ({what})" if what else ""))
        lines.append("")

    if m != "inventory" and isinstance(history_payload, dict):
        evs = [e for e in (history_payload.get("events") or []) if isinstance(e, dict)][:15 if m == "executive" else 100]
        if evs:
            lines.append(t("repSecEvents", "RECENT NETWORK EVENTS"))
            for ev in evs:
                lines.append(f"  [{str(ev.get('ts') or '')[:19]}] {str(ev.get('kind') or '').upper()} - {ev.get('label') or ''}: {ev.get('detail') or ''}")
            lines.append("")

    if m in ("inventory", "full"):
        lines.append(t("repSecInv", "DEVICE INVENTORY"))
        lines.append(f"  {t('repColName', 'Name'):<24} {'IP':<16} {'MAC':<18} {t('repColSite', 'Site/Room'):<18} {t('repColStatus', 'Status'):<8}")
        lines.append("  " + "-" * 86)
        on_s, off_s, unk_s = t("repOnlineLbl", "Online"), t("repOfflineLbl", "Offline"), t("repUnknownLbl", "Unknown")
        for n in sorted(nodes, key=lambda x: str(x.get("label") or x.get("id")).lower()):
            name = str(n.get("label") or n.get("id"))
            ip = first_node_ip(n)
            mac = str(n.get("mac") or "")[:17]
            loc = "/".join([p for p in [str(n.get("site") or "").strip(), str(n.get("room") or "").strip()] if p])
            st = on_s if n.get("online") is True else (off_s if n.get("online") is False else unk_s)
            lines.append(f"  {name:<24} {ip:<16} {mac:<18} {loc:<18} {st:<8}")
        lines.append("")

    return title, lines


def build_pdf_report(
    topo: dict[str, Any],
    mode: str = "executive",
    history_payload: dict[str, Any] | None = None,
    baseline_diff: dict[str, Any] | None = None,
    tracked_certs: list[dict[str, Any]] | None = None,
    wan_latency: dict[str, Any] | None = None,
    lang: str = "en",
) -> bytes:
    """Render a clean multi-page PDF 1.4 document using zero external dependencies."""
    _, lines = build_report_lines(topo, mode, history_payload, baseline_diff, tracked_certs, wan_latency, lang=_pdf_lang(lang))
    lines = [part for ln in lines for part in _wrapped(ln)]
    lines_per_page = 52
    pages = [lines[i:i + lines_per_page] for i in range(0, max(1, len(lines)), lines_per_page)]

    objs: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objs.append(body)
        return len(objs)

    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>")
    pages_placeholder_idx = len(objs)
    objs.append(b"")  # placeholder for /Pages

    page_ids: list[int] = []
    for p_lines in pages:
        stream_cmds = ["BT", "/F1 9 Tf", "40 760 Td", "13 TL"]
        for i, ln in enumerate(p_lines):
            esc = _pdf_escape(ln)
            if i == 0:
                stream_cmds.append(f"({esc}) Tj")
            else:
                stream_cmds.append(f"T* ({esc}) Tj")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("cp1252", errors="replace")
        content_id = add_obj(f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"\nendstream")
        page_id = add_obj(
            f"<< /Type /Page /Parent {pages_placeholder_idx + 1} 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>".encode("ascii")
        )
        page_ids.append(page_id)

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objs[pages_placeholder_idx] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii")
    catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_placeholder_idx + 1} 0 R >>".encode("ascii"))

    buf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for idx, body in enumerate(objs, start=1):
        offsets.append(len(buf))
        buf.extend(f"{idx} 0 obj\n".encode("ascii"))
        buf.extend(body)
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(f"trailer\n<< /Size {len(objs) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(buf)


def build_xml_report(
    topo: dict[str, Any],
    mode: str = "executive",
    history_payload: dict[str, Any] | None = None,
    baseline_diff: dict[str, Any] | None = None,
    tracked_certs: list[dict[str, Any]] | None = None,
    wan_latency: dict[str, Any] | None = None,
) -> bytes:
    """Generate structured XML report for executive, full, inventory, or changes modes."""
    m = _clean_mode(mode)
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    links = [l for l in (topo.get("links") or []) if isinstance(l, dict)]
    root = ET.Element("lanmapReport", {  # the name stays: other programs read it
        "mode": m,
        "generatedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    })

    if m in ("executive", "full"):
        summary = ET.SubElement(root, "summary")
        ET.SubElement(summary, "totalDevices").text = str(len(nodes))
        ET.SubElement(summary, "online").text = str(sum(1 for n in nodes if n.get("online") is True))
        ET.SubElement(summary, "offline").text = str(sum(1 for n in nodes if n.get("online") is False))
        ET.SubElement(summary, "links").text = str(len(links))
        if isinstance(wan_latency, dict) and wan_latency.get("internetMs") is not None:
            ET.SubElement(summary, "wanLatencyMs").text = str(wan_latency.get("internetMs"))

    if m in ("inventory", "full"):
        inv = ET.SubElement(root, "devices")
        for n in nodes:
            el = ET.SubElement(inv, "device", {
                "id": str(n.get("id") or ""),
                "name": str(n.get("label") or ""),
                "category": str(n.get("category") or ""),
                "site": str(n.get("site") or ""),
                "room": str(n.get("room") or ""),
                "mac": str(n.get("mac") or ""),
                "online": str(n.get("online")).lower() if n.get("online") is not None else "unknown",
            })
            for ip in (n.get("ips") or []):
                ET.SubElement(el, "ip").text = str(ip)

    if m != "inventory" and isinstance(baseline_diff, dict):
        dr = ET.SubElement(root, "drift")
        for key in ("addedNodes", "missingNodes", "changedNodes"):
            grp = ET.SubElement(dr, key)
            for item in (baseline_diff.get(key) or []):
                ET.SubElement(grp, "item", {"id": str(item.get("id") or ""), "label": str(item.get("label") or "")})

    if tracked_certs and m in ("executive", "full"):  # same sections as the PDF
        certs_el = ET.SubElement(root, "domainsAndCertificates")
        for c in tracked_certs:
            if isinstance(c, dict):
                ET.SubElement(certs_el, "entry", {
                    "type": str(c.get("type") or ""),
                    "target": str(c.get("target") or ""),
                    "daysLeft": str(days_left(c) if days_left(c) is not None else ""),
                    "expiresAt": str(c.get("expiresAt") or ""),
                })

    if m != "inventory" and isinstance(history_payload, dict):
        evs_el = ET.SubElement(root, "recentEvents")
        for ev in (history_payload.get("events") or [])[:25 if m == "executive" else 100]:
            if isinstance(ev, dict):
                ET.SubElement(evs_el, "event", {
                    "ts": str(ev.get("ts") or ""),
                    "kind": str(ev.get("kind") or ""),
                    "label": str(ev.get("label") or ""),
                }).text = str(ev.get("detail") or "")

    for el in root.iter():  # a control character in a device name would make the file unreadable
        el.text = _NOT_XML.sub("", el.text) if el.text else el.text
        for k, v in el.attrib.items():
            el.set(k, _NOT_XML.sub("", v))
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def number_or(value: Any, default: int) -> int:
    """A saved number, or the default when it is missing or not a number."""
    try:
        return int(value or default)
    except (TypeError, ValueError):
        return default
