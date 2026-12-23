"""Zero-dependency PDF & XML Report Generator + SMTP / Gmail OAuth2 / Microsoft 365 OAuth2 Mailer."""

from __future__ import annotations

import base64
import datetime
import re
import textwrap
import unicodedata
from email.message import EmailMessage
import json
import smtplib
import ssl
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any, Callable

from lannoc_common import KeyedError, ask_json, first_node_ip, service_refused


MODES = ("executive", "full", "inventory", "changes")
_LINE = 98  # characters of 9 pt Courier between the margins
_NOT_XML = re.compile("[^\\t\\n\\r\\x20-\\ud7ff\\ue000-\\ufffd\\U00010000-\\U0010ffff]")


def _pdf_text(text: Any) -> str:
    """Text in the letters the PDF's own font has (Western European); others lose their accent, or become a "?"."""
    out = []
    for ch in str(text or "").replace("→", "->"):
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
) -> tuple[str, list[str]]:
    """Build structured report title and lines for executive, full, inventory, or changes modes."""
    m = _clean_mode(mode)
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    links = [l for l in (topo.get("links") or []) if isinstance(l, dict)]
    now_str = datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    online = sum(1 for n in nodes if n.get("online") is True)
    offline = sum(1 for n in nodes if n.get("online") is False)
    crit_down = [n for n in nodes if n.get("critical") and n.get("online") is False]

    title = {
        "executive": "Z9 Control Center Executive Summary Report",
        "full": "Z9 Control Center Full Network Report",
        "inventory": "Z9 Control Center Device Inventory Report",
        "changes": "Z9 Control Center Changes & Drift Report",
    }[m]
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
            gw = f"   Gateway: {wan_latency['gwMs']} ms" if wan_latency.get("gwMs") is not None else ""
            lines.append(f"  WAN Latency: {wan_latency['internetMs']} ms{gw}   Loss: {wan_latency.get('lossPct') or 0}%")
        if crit_down:
            lines.append("  [!] Critical Offline: " + ", ".join(str(n.get("label") or n.get("id")) for n in crit_down))
        expiring = [(days_left(c), c) for c in (tracked_certs or []) if isinstance(c, dict)]
        expiring = sorted(((d, c) for d, c in expiring if d is not None and d <= number_or(c.get("warnDays"), 14)), key=lambda x: x[0])
        if expiring:
            lines.append("  [!] Expiring Domains / SSL Certs:")
            for d, c in expiring:
                when = f"{d}d left" if d >= 0 else f"expired {-d}d ago"
                lines.append(f"      - {str(c.get('type') or '').upper()} {c.get('target')} ({when})")
        lines.append("")

    if m == "changes" and not isinstance(baseline_diff, dict):
        lines += ["TOPOLOGY DRIFT / BASELINE COMPARISON", "  No golden baseline is saved, so there is nothing to compare with.", ""]
    if isinstance(baseline_diff, dict) and m != "inventory":
        lines.append("TOPOLOGY DRIFT / BASELINE COMPARISON")
        miss_n = baseline_diff.get("missingNodes") or []
        add_n = baseline_diff.get("addedNodes") or []
        chg_n = baseline_diff.get("changedNodes") or []
        lines.append(f"  Devices: {len(miss_n)} missing, {len(add_n)} added, {len(chg_n)} changed   "
                     f"Links: {len(baseline_diff.get('missingLinks') or [])} missing, {len(baseline_diff.get('addedLinks') or [])} added")
        most = 10 if m == "executive" else 200
        by_id = {str(n.get("id")): n for n in nodes if isinstance(n, dict)}
        for x in add_n[:most]:
            ips = x.get("ips") or (by_id.get(str(x.get("id"))) or {}).get("ips") or []
            lines.append(f"    + Added: {x.get('label') or x.get('id')}" + (f" ({', '.join(str(i) for i in ips)})" if ips else ""))
        for x in miss_n[:most]:
            lines.append(f"    - Missing: {x.get('label') or x.get('id')}")
        for x in chg_n[:most]:
            what = "; ".join(str(c) for c in (x.get("changes") or [])) or str(x.get("summary") or "")
            lines.append(f"    ~ Changed: {x.get('label') or x.get('id')}" + (f" ({what})" if what else ""))
        lines.append("")

    if m != "inventory" and isinstance(history_payload, dict):
        evs = [e for e in (history_payload.get("events") or []) if isinstance(e, dict)][:15 if m == "executive" else 100]
        if evs:
            lines.append("RECENT NETWORK EVENTS")
            for ev in evs:
                lines.append(f"  [{str(ev.get('ts') or '')[:19]}] {str(ev.get('kind') or '').upper()} - {ev.get('label') or ''}: {ev.get('detail') or ''}")
            lines.append("")

    if m in ("inventory", "full"):
        lines.append("DEVICE INVENTORY")
        lines.append(f"  {'Name':<24} {'IP':<16} {'MAC':<18} {'Site/Room':<18} {'Status':<8}")
        lines.append("  " + "-" * 86)
        for n in sorted(nodes, key=lambda x: str(x.get("label") or x.get("id")).lower()):
            name = str(n.get("label") or n.get("id"))
            ip = first_node_ip(n)
            mac = str(n.get("mac") or "")[:17]
            loc = "/".join([p for p in [str(n.get("site") or "").strip(), str(n.get("room") or "").strip()] if p])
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


def clean_report_numbers(body: dict[str, Any]) -> dict[str, Any]:
    """The report settings with scheduleHours and smtpPort as numbers; raises ValueError for values nothing can use."""
    out = dict(body)
    for key, allowed in (("provider", ("smtp", "smtps", "gmail", "m365")), ("mode", MODES), ("format", ("pdf", "xml", "both"))):
        if key in out and out[key] not in allowed:
            raise ValueError(f"{key} must be one of: {', '.join(allowed)}.")
    if "enabled" in out:
        out["enabled"] = out["enabled"] is True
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


SERVICE = {"gmail": "Google", "m365": "Microsoft"}
# Microsoft gives a new refresh token with each use, and the old one ends after 90 days. serve_map saves the new one.
on_new_refresh_token: Callable[[str, str], Any] | None = None


def mailbox_token_fits(cfg: dict[str, Any]) -> bool:
    """Whether the saved sign-in belongs to the chosen provider."""
    return bool(cfg.get("refreshToken") or cfg.get("accessToken")) and cfg.get("tokenProvider") in (None, "", cfg.get("provider"))


def mail_ready(cfg: dict[str, Any]) -> bool:
    """Whether reports can be sent: an SMTP server, or a connected mailbox."""
    if str(cfg.get("provider") or "smtp") in SERVICE:
        return mailbox_token_fits(cfg)
    return bool(str(cfg.get("smtpHost") or "").strip())


def _recipients(raw: Any) -> list[str]:
    out = [x for x in re.split(r"[,;\s]+", str(raw or "")) if x]
    if not out:
        raise KeyedError("emlErrTo", "Enter the recipient's e-mail address.")
    for x in out:
        if not re.fullmatch(r"[^@<>\"]+@[^@<>\"]+", x):
            raise KeyedError("emlErrAddress", f"{x[:100]} is not an e-mail address.", {"address": x[:100]})
    return out


def _send_smtp(cfg: dict[str, Any], host: str, port: int, ssl_from_start: bool, msg: EmailMessage) -> list[str]:
    """Sends the message. Returns the recipients that the server refused, when it took others."""
    user, pw = str(cfg.get("username") or "").strip(), str(cfg.get("password") or "")
    ctx = ssl.create_default_context()
    try:
        with (smtplib.SMTP_SSL(host, port, timeout=15.0, context=ctx) if ssl_from_start else smtplib.SMTP(host, port, timeout=15.0)) as s:
            if not ssl_from_start:
                s.ehlo()
                if s.has_extn("starttls"):
                    s.starttls(context=ctx)
                    s.ehlo()
                elif user and pw:  # never send the password of a mailbox unencrypted
                    raise KeyedError("emlErrNoTls", f"{host}:{port} does not offer STARTTLS, so the password was not sent. Use port 465 (SMTPS) or a server with STARTTLS.",
                                     {"host": f"{host}:{port}"})
            if user and pw:
                s.login(user, pw)
            return [str(x) for x in (s.send_message(msg) or {})]
    except smtplib.SMTPAuthenticationError as exc:
        raise KeyedError("emlErrLogin", f"The mail server refused the user name or password: {_smtp_text(exc.smtp_error)}", {"detail": _smtp_text(exc.smtp_error)}) from exc
    except smtplib.SMTPRecipientsRefused as exc:
        who = ", ".join(str(x) for x in exc.recipients)
        raise KeyedError("emlErrRefused", f"The mail server refused these recipients: {who}", {"addresses": who}) from exc
    except smtplib.SMTPResponseException as exc:
        raise service_refused(host, exc.smtp_code, _smtp_text(exc.smtp_error)) from exc
    except (OSError, smtplib.SMTPException) as exc:
        why = str(exc) or type(exc).__name__
        raise KeyedError("v60WrFailed", f"{host}:{port} did not answer: {why}", {"vendor": f"{host}:{port}", "detail": why}) from exc


def _smtp_text(raw: Any) -> str:
    return " ".join((raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)).split())[:220]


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
    return ask_json(SERVICE[p], req, 12.0)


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
    res = ask_json(SERVICE[provider], req, 12.0)
    newer = str(res.get("refresh_token") or "")
    if newer and newer != refresh_tok and on_new_refresh_token:
        on_new_refresh_token(refresh_tok, newer)
    return str(res.get("access_token") or access_tok)


def send_report_email(
    cfg: dict[str, Any],
    subject: str,
    body_text: str,
    attachments: list[tuple[str, str, bytes]],
) -> dict[str, Any]:
    """Send report via SMTP, SMTPS, Gmail OAuth2 API, or Microsoft 365 Graph API."""
    try:
        return _send(cfg, subject, body_text, attachments)
    except KeyedError as exc:
        return exc.refusal()


def _send(cfg: dict[str, Any], subject: str, body_text: str, attachments: list[tuple[str, str, bytes]]) -> dict[str, Any]:
    provider = str(cfg.get("provider") or "smtp").strip().lower()
    recipients = _recipients(cfg.get("to"))
    from_addr = str(cfg.get("from") or cfg.get("username") or "z9@localhost").strip()

    if provider in SERVICE:
        tok = _refresh_access_token(cfg) if mailbox_token_fits(cfg) else ""
        if not tok:
            raise KeyedError("emlErrConnect", "The mailbox is not connected. Sign in with Google or Microsoft first.")

    if provider != "m365":
        msg = EmailMessage()
        msg["Subject"] = " ".join(str(subject).split())
        msg["From"] = from_addr
        msg["To"] = ", ".join(recipients)
        msg.set_content(body_text)
        for fname, mime, raw_bytes in attachments:
            maintype, subtype = (mime.split("/", 1) if "/" in mime else ("application", "octet-stream"))
            msg.add_attachment(raw_bytes, maintype=maintype, subtype=subtype, filename=fname)

    if provider in ("smtp", "smtps"):
        host = str(cfg.get("smtpHost") or "").strip()
        if not host:
            raise KeyedError("emlErrHost", "Enter the SMTP server.")
        port = int(cfg.get("smtpPort") or (465 if provider == "smtps" else 587))
        refused = _send_smtp(cfg, host, port, provider == "smtps" or port == 465, msg)
        res: dict[str, Any] = {"ok": True, "provider": provider, "recipients": [r for r in recipients if r not in refused]}
        if refused:
            who = ", ".join(refused)
            res["warning"] = KeyedError("emlErrRefused", f"The mail server refused these recipients: {who}", {"addresses": who}).refusal()
        return res

    if provider == "gmail":
        raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
        req = urllib.request.Request(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
            data=json.dumps({"raw": raw_b64}).encode("utf-8"),
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
            method="POST",
        )
        return {"ok": True, "provider": "gmail", "recipients": recipients, "messageId": ask_json("Google", req, 15.0).get("id", "")}

    if provider == "m365":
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
        ask_json("Microsoft", req, 15.0)
        return {"ok": True, "provider": "m365", "recipients": recipients}

    return {"ok": False, "error": f"Unsupported mail provider: {provider}"}
