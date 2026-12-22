"""Zero-dependency PDF & XML Report Generator + SMTP / Gmail OAuth2 / Microsoft 365 OAuth2 Mailer."""

from __future__ import annotations

import base64
import datetime
from email.message import EmailMessage
import json
import smtplib
import ssl
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any


def _safe_ascii(text: Any) -> str:
    s = str(text or "")
    repl = {"ä": "a", "ö": "o", "å": "a", "ü": "u", "Ä": "A", "Ö": "O", "Å": "A", "Ü": "U", "ß": "ss", "–": "-", "—": "-", "→": "->"}
    for k, v in repl.items():
        s = s.replace(k, v)
    return s.encode("latin-1", errors="replace").decode("latin-1")


def _pdf_escape(text: str) -> str:
    return _safe_ascii(text).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_report_lines(
    topo: dict[str, Any],
    mode: str = "executive",
    history_payload: dict[str, Any] | None = None,
    baseline_diff: dict[str, Any] | None = None,
    tracked_certs: list[dict[str, Any]] | None = None,
    wan_latency: dict[str, Any] | None = None,
) -> tuple[str, list[str]]:
    """Build structured report title and lines for executive, full, inventory, or changes modes."""
    m = str(mode or "executive").strip().lower()
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    links = [l for l in (topo.get("links") or []) if isinstance(l, dict)]
    now_str = datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    online = sum(1 for n in nodes if n.get("online") is True)
    offline = sum(1 for n in nodes if n.get("online") is False)
    crit_down = [n for n in nodes if n.get("critical") and n.get("online") is False]

    title_map = {
        "executive": "Z9 Control Center Executive Summary Report",
        "full": "Z9 Control Center Full Network Report",
        "inventory": "Z9 Control Center Device Inventory Report",
        "changes": "Z9 Control Center Changes & Drift Report",
    }
    title = title_map.get(m, "Z9 Control Center Network Report")
    lines: list[str] = [
        title,
        f"Generated: {now_str}",
        f"Mode: {m.upper()}",
        "-" * 78,
    ]

    if m in ("executive", "full"):
        lines.append("EXECUTIVE SUMMARY")
        lines.append(f"  Total Devices: {len(nodes)}   Online: {online}   Offline: {offline}   Links: {len(links)}")
        lines.append(f"  Critical Devices Offline: {len(crit_down)}")
        if isinstance(wan_latency, dict) and wan_latency.get("internetMs") is not None:
            lines.append(f"  WAN Latency: {wan_latency.get('internetMs')} ms   Gateway: {wan_latency.get('gwMs')} ms   Loss: {wan_latency.get('lossPct', 0)}%")
        if crit_down:
            lines.append("  [!] Critical Offline: " + ", ".join(str(n.get("label") or n.get("id")) for n in crit_down[:10]))
        expiring = [c for c in (tracked_certs or []) if isinstance(c, dict) and isinstance(c.get("daysLeft"), int) and c["daysLeft"] <= int(c.get("warnDays") or 14)]
        if expiring:
            lines.append("  [!] Expiring Domains / SSL Certs:")
            for c in expiring[:10]:
                lines.append(f"      - {c.get('type','').upper()} {c.get('target')} ({c.get('daysLeft')}d left)")
        lines.append("")

    if m in ("changes", "executive", "full") and isinstance(baseline_diff, dict):
        lines.append("TOPOLOGY DRIFT / BASELINE COMPARISON")
        miss_n = baseline_diff.get("missingNodes") or []
        add_n = baseline_diff.get("addedNodes") or []
        chg_n = baseline_diff.get("changedNodes") or []
        lines.append(f"  Missing: {len(miss_n)}   Added: {len(add_n)}   Changed: {len(chg_n)}")
        by_id = {str(n.get("id")): n for n in nodes if isinstance(n, dict)}
        for x in add_n[:10]:
            ips = x.get("ips") or (by_id.get(str(x.get("id"))) or {}).get("ips") or []
            lines.append(f"    + Added: {x.get('label') or x.get('id')}" + (f" ({', '.join(str(i) for i in ips)})" if ips else ""))
        for x in miss_n[:10]:
            lines.append(f"    - Missing: {x.get('label') or x.get('id')}")
        for x in chg_n[:10]:
            what = "; ".join(str(c) for c in (x.get("changes") or [])) or str(x.get("summary") or "")
            lines.append(f"    ~ Changed: {x.get('label') or x.get('id')}" + (f" ({what})" if what else ""))
        lines.append("")

    if m in ("changes", "executive") and isinstance(history_payload, dict):
        evs = [e for e in (history_payload.get("events") or []) if isinstance(e, dict)][:15]
        if evs:
            lines.append("RECENT NETWORK EVENTS")
            for ev in evs:
                lines.append(f"  [{ev.get('ts','')[:19]}] {str(ev.get('kind','')).upper()} - {ev.get('label','')}: {ev.get('detail','')}")
            lines.append("")

    if m in ("inventory", "full"):
        lines.append("DEVICE INVENTORY")
        lines.append(f"  {'Name':<24} {'IP':<16} {'MAC':<18} {'Site/Room':<18} {'Status':<8}")
        lines.append("  " + "-" * 86)
        for n in sorted(nodes, key=lambda x: str(x.get("label") or x.get("id")).lower()):
            name = str(n.get("label") or n.get("id"))[:23]
            ip = str((n.get("ips") or [""])[0])[:15]
            mac = str(n.get("mac") or "")[:17]
            loc = "/".join([p for p in [str(n.get("site") or "").strip(), str(n.get("room") or "").strip()] if p])[:17]
            st = "Online" if n.get("online") is True else ("Offline" if n.get("online") is False else "Unknown")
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
) -> bytes:
    """Render a clean multi-page PDF 1.4 document using zero external dependencies."""
    _, lines = build_report_lines(topo, mode, history_payload, baseline_diff, tracked_certs, wan_latency)
    lines_per_page = 52
    pages = [lines[i:i + lines_per_page] for i in range(0, max(1, len(lines)), lines_per_page)]

    objs: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objs.append(body)
        return len(objs)

    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")
    pages_placeholder_idx = len(objs)
    objs.append(b"")  # placeholder for /Pages

    page_ids: list[int] = []
    for p_lines in pages:
        stream_cmds = ["BT", "/F1 9 Tf", "40 760 Td", "13 TL"]
        for i, ln in enumerate(p_lines):
            esc = _pdf_escape(ln[:105])
            if i == 0:
                stream_cmds.append(f"({esc}) Tj")
            else:
                stream_cmds.append(f"T* ({esc}) Tj")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1", errors="replace")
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
    m = str(mode or "executive").strip().lower()
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    links = [l for l in (topo.get("links") or []) if isinstance(l, dict)]
    root = ET.Element("lanmapReport", {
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

    if m in ("changes", "executive", "full") and isinstance(baseline_diff, dict):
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
                    "daysLeft": str(c.get("daysLeft") if c.get("daysLeft") is not None else ""),
                    "expiresAt": str(c.get("expiresAt") or ""),
                })

    if m in ("changes", "executive") and isinstance(history_payload, dict):
        evs_el = ET.SubElement(root, "recentEvents")
        for ev in (history_payload.get("events") or [])[:25]:
            if isinstance(ev, dict):
                ET.SubElement(evs_el, "event", {
                    "ts": str(ev.get("ts") or ""),
                    "kind": str(ev.get("kind") or ""),
                    "label": str(ev.get("label") or ""),
                }).text = str(ev.get("detail") or "")

    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def number_or(value: Any, default: int) -> int:
    """A saved number, or the default when it is missing or not a number."""
    try:
        return int(value or default)
    except (TypeError, ValueError):
        return default


def clean_report_numbers(body: dict[str, Any]) -> dict[str, Any]:
    """The report settings with scheduleHours and smtpPort as numbers; raises ValueError for values nothing can use."""
    out = dict(body)
    if "scheduleHours" in out:
        hours = number_or(out["scheduleHours"], -1) if out["scheduleHours"] else 0
        if hours not in (0, 24, 168):
            raise ValueError("The report schedule must be off, daily (24) or weekly (168).")
        out["scheduleHours"] = hours
    if "smtpPort" in out:
        port = number_or(out["smtpPort"], -1) if out["smtpPort"] else 587
        if not 1 <= port <= 65535:
            raise ValueError("The SMTP port must be a number from 1 to 65535.")
        out["smtpPort"] = port
    return out


def get_oauth_url(provider: str, client_id: str, redirect_uri: str, tenant_id: str = "common", state: str = "") -> str:
    p = str(provider or "").strip().lower()
    if p == "gmail":
        qs = urllib.parse.urlencode({
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "https://www.googleapis.com/auth/gmail.send",
            "access_type": "offline",
            "prompt": "consent",
            "state": state or "report_gmail",
        })
        return f"https://accounts.google.com/o/oauth2/v2/auth?{qs}"
    if p == "m365":
        ten = urllib.parse.quote(str(tenant_id or "common").strip() or "common", safe="")
        qs = urllib.parse.urlencode({
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "offline_access https://graph.microsoft.com/Mail.Send",
            "response_mode": "query",
            "state": state or "report_m365",
        })
        return f"https://login.microsoftonline.com/{ten}/oauth2/v2.0/authorize?{qs}"
    raise ValueError(f"Unsupported OAuth provider: {provider}")


def exchange_oauth_code(provider: str, code: str, client_id: str, client_secret: str, redirect_uri: str, tenant_id: str = "common") -> dict[str, Any]:
    p = str(provider or "").strip().lower()
    if p == "gmail":
        token_url = "https://oauth2.googleapis.com/token"
        form = {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }
    elif p == "m365":
        ten = urllib.parse.quote(str(tenant_id or "common").strip() or "common", safe="")
        token_url = f"https://login.microsoftonline.com/{ten}/oauth2/v2.0/token"
        form = {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
            "scope": "offline_access https://graph.microsoft.com/Mail.Send",
        }
    else:
        raise ValueError(f"Unsupported OAuth provider: {provider}")

    body = urllib.parse.urlencode(form).encode("utf-8")
    req = urllib.request.Request(token_url, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")
    with urllib.request.urlopen(req, timeout=12.0) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _refresh_access_token(cfg: dict[str, Any]) -> str:
    provider = str(cfg.get("provider") or "").strip().lower()
    refresh_tok = str(cfg.get("refreshToken") or "").strip()
    access_tok = str(cfg.get("accessToken") or "").strip()
    if not refresh_tok:
        return access_tok
    client_id = str(cfg.get("clientId") or "").strip()
    client_secret = str(cfg.get("clientSecret") or "").strip()
    if not (client_id and client_secret):
        return access_tok
    if provider == "gmail":
        token_url = "https://oauth2.googleapis.com/token"
        form = {
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_tok,
            "grant_type": "refresh_token",
        }
    else:
        ten = urllib.parse.quote(str(cfg.get("tenantId") or "common").strip() or "common", safe="")
        token_url = f"https://login.microsoftonline.com/{ten}/oauth2/v2.0/token"
        form = {
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_tok,
            "grant_type": "refresh_token",
            "scope": "offline_access https://graph.microsoft.com/Mail.Send",
        }
    req = urllib.request.Request(token_url, data=urllib.parse.urlencode(form).encode("utf-8"), headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")
    with urllib.request.urlopen(req, timeout=12.0) as resp:
        res = json.loads(resp.read().decode("utf-8", errors="replace"))
    return str(res.get("access_token") or access_tok)


def send_report_email(
    cfg: dict[str, Any],
    subject: str,
    body_text: str,
    attachments: list[tuple[str, str, bytes]],
) -> dict[str, Any]:
    """Send report via SMTP, SMTPS, Gmail OAuth2 API, or Microsoft 365 Graph API."""
    provider = str(cfg.get("provider") or "smtp").strip().lower()
    to_raw = str(cfg.get("to") or "").strip()
    recipients = [x.strip() for x in to_raw.split(",") if x.strip()]
    if not recipients:
        return {"ok": False, "error": "Recipient email address is required"}
    from_addr = str(cfg.get("from") or cfg.get("username") or "lanmap@localhost").strip()

    if provider in ("smtp", "smtps"):
        host = str(cfg.get("smtpHost") or "").strip()
        if not host:
            return {"ok": False, "error": "SMTP host is required"}
        port = int(cfg.get("smtpPort") or (465 if provider == "smtps" else 587))
        user = str(cfg.get("username") or "").strip()
        pw = str(cfg.get("password") or "")
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = from_addr
        msg["To"] = ", ".join(recipients)
        msg.set_content(body_text)
        for fname, mime, raw_bytes in attachments:
            maintype, subtype = (mime.split("/", 1) if "/" in mime else ("application", "octet-stream"))
            msg.add_attachment(raw_bytes, maintype=maintype, subtype=subtype, filename=fname)
        ctx = ssl.create_default_context()
        if provider == "smtps" or port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=15.0, context=ctx) as s:
                if user and pw:
                    s.login(user, pw)
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15.0) as s:
                s.ehlo()
                if s.has_extn("starttls"):
                    s.starttls(context=ctx)
                    s.ehlo()
                elif user and pw:
                    # Never send the mailbox password unencrypted (it used to fall through to login() here).
                    raise RuntimeError(f"{host}:{port} does not offer STARTTLS, so the password would be sent unencrypted. Use port 465 (SMTPS) or a server with STARTTLS.")
                if user and pw:
                    s.login(user, pw)
                s.send_message(msg)
        return {"ok": True, "provider": provider, "recipients": recipients}

    if provider == "gmail":
        tok = _refresh_access_token(cfg)
        if not tok:
            return {"ok": False, "error": "Gmail OAuth2 token not configured"}
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = from_addr
        msg["To"] = ", ".join(recipients)
        msg.set_content(body_text)
        for fname, mime, raw_bytes in attachments:
            maintype, subtype = (mime.split("/", 1) if "/" in mime else ("application", "octet-stream"))
            msg.add_attachment(raw_bytes, maintype=maintype, subtype=subtype, filename=fname)
        raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
        req = urllib.request.Request(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
            data=json.dumps({"raw": raw_b64}).encode("utf-8"),
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            res = json.loads(resp.read().decode("utf-8", errors="replace"))
        return {"ok": True, "provider": "gmail", "messageId": res.get("id", "")}

    if provider == "m365":
        tok = _refresh_access_token(cfg)
        if not tok:
            return {"ok": False, "error": "Microsoft 365 OAuth2 token not configured"}
        graph_att = []
        for fname, mime, raw_bytes in attachments:
            graph_att.append({
                "@odata.type": "#microsoft.graph.fileAttachment",
                "name": fname,
                "contentType": mime,
                "contentBytes": base64.b64encode(raw_bytes).decode("ascii"),
            })
        payload = {
            "message": {
                "subject": subject,
                "body": {"contentType": "Text", "content": body_text},
                "toRecipients": [{"emailAddress": {"address": r}} for r in recipients],
                "attachments": graph_att,
            },
            "saveToSentItems": True,
        }
        req = urllib.request.Request(
            "https://graph.microsoft.com/v1.0/me/sendMail",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            _ = resp.read()
        return {"ok": True, "provider": "m365", "recipients": recipients}

    return {"ok": False, "error": f"Unsupported mail provider: {provider}"}
