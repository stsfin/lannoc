"""Sends e-mail with attachments through an SMTP server, Gmail or Microsoft 365, and signs the mailbox in (OAuth2).

The passwords and sign-ins come in with the settings of the caller; nothing is saved here.
"""
from __future__ import annotations

import base64
import json
import re
import smtplib
import ssl
import urllib.parse
import urllib.request
from email.message import EmailMessage
from typing import Any, Callable

from z9_common import KeyedError, ask_json, service_refused
from z9_report_files import MODES, number_or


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


def mailbox_can_read(cfg: dict[str, Any]) -> bool:
    """Whether the sign-in also allows reading. One from before Z9 could read mail does not."""
    scope = str(cfg.get("scope") or "").lower()
    return mailbox_token_fits(cfg) and ("gmail.readonly" in scope or "mail.read" in scope)


def _scope(provider: str, read: bool) -> str:
    if provider == "gmail":
        return "https://www.googleapis.com/auth/gmail.send" + (" https://www.googleapis.com/auth/gmail.readonly" if read else "")
    return "offline_access https://graph.microsoft.com/Mail.Send" + (" https://graph.microsoft.com/Mail.Read" if read else "")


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
        raise KeyedError("commonWrFailed", f"{host}:{port} did not answer: {why}", {"vendor": f"{host}:{port}", "detail": why}) from exc


def _smtp_text(raw: Any) -> str:
    return " ".join((raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)).split())[:220]


def get_oauth_url(provider: str, client_id: str, redirect_uri: str, tenant_id: str = "common", state: str = "", read: bool = False) -> str:
    p = str(provider or "").strip().lower()
    if p == "gmail":
        qs = urllib.parse.urlencode({
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": _scope(p, read),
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
            "scope": _scope(p, read),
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
        }
    else:
        raise ValueError(f"Unsupported OAuth provider: {provider}")

    body = urllib.parse.urlencode(form).encode("utf-8")
    req = urllib.request.Request(token_url, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")
    return ask_json(SERVICE[p], req, 12.0)


def access_token(cfg: dict[str, Any]) -> str:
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
            "scope": _scope("m365", mailbox_can_read(cfg)),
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
    headers: dict[str, str] | None = None,
    html: str = "",
    pictures: list[tuple[str, str, bytes]] | None = None,
) -> dict[str, Any]:
    """Send report via SMTP, SMTPS, Gmail OAuth2 API, or Microsoft 365 Graph API. Microsoft takes only Reply-To and headers with X-.
    html: the same text with formatting. pictures: (Content-ID, type, content) of those that the HTML shows with cid:."""
    try:
        return _send(cfg, subject, body_text, attachments, headers or {}, html, pictures or [])
    except KeyedError as exc:
        return exc.refusal()


def _picture_name(cid: str, mime: str) -> str:
    return f"{cid.partition('@')[0][:12]}.{mime.rpartition('/')[2].replace('jpeg', 'jpg')}"


def _send(cfg: dict[str, Any], subject: str, body_text: str, attachments: list[tuple[str, str, bytes]], headers: dict[str, str],
          html: str, pictures: list[tuple[str, str, bytes]]) -> dict[str, Any]:
    provider = str(cfg.get("provider") or "smtp").strip().lower()
    recipients = _recipients(cfg.get("to"))
    from_addr = str(cfg.get("from") or cfg.get("username") or "z9@localhost").strip()

    if provider in SERVICE:
        tok = access_token(cfg) if mailbox_token_fits(cfg) else ""
        if not tok:
            raise KeyedError("emlErrConnect", "The mailbox is not connected. Sign in with Google or Microsoft first.")

    if provider != "m365":
        msg = EmailMessage()
        msg["Subject"] = " ".join(str(subject).split())
        msg["From"] = from_addr
        msg["To"] = ", ".join(recipients)
        for name, value in headers.items():
            msg[name] = " ".join(str(value).split())
        msg.set_content(body_text)
        if html:
            msg.add_alternative(html, subtype="html")
            for cid, mime, raw_bytes in pictures:
                msg.get_payload()[1].add_related(raw_bytes, *mime.split("/", 1), cid=f"<{cid}>", disposition="inline", filename=_picture_name(cid, mime))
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
        whole = msg.as_bytes()
        raw_b64 = base64.urlsafe_b64encode(whole).decode("ascii")
        req = urllib.request.Request(  # the way for large e-mails
            "https://gmail.googleapis.com/upload/gmail/v1/users/me/messages/send?uploadType=media", data=whole,
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "message/rfc822"}, method="POST",
        ) if len(whole) > 3_000_000 else urllib.request.Request(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
            data=json.dumps({"raw": raw_b64}).encode("utf-8"),
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
            method="POST",
        )
        return {"ok": True, "provider": "gmail", "recipients": recipients, "messageId": ask_json("Google", req, 60.0).get("id", "")}

    if provider == "m365":
        if sum(len(x[2]) for x in (*attachments, *pictures)) > 2_900_000:  # Microsoft takes 4 MB for the whole request, and there files are a third larger
            raise KeyedError("emlErrM365Size", "Microsoft 365 takes at most 3 MB of files and pictures in one e-mail from Z9.")
        graph_att = []
        for fname, mime, raw_bytes in attachments:
            graph_att.append({
                "@odata.type": "#microsoft.graph.fileAttachment",
                "name": fname,
                "contentType": mime,
                "contentBytes": base64.b64encode(raw_bytes).decode("ascii"),
            })
        for cid, mime, raw_bytes in pictures if html else []:
            graph_att.append({
                "@odata.type": "#microsoft.graph.fileAttachment",
                "name": _picture_name(cid, mime),
                "contentType": mime,
                "contentBytes": base64.b64encode(raw_bytes).decode("ascii"),
                "isInline": True,
                "contentId": cid,
            })
        extra = [{"name": k, "value": " ".join(str(v).split())} for k, v in headers.items() if k.lower().startswith("x-")]
        payload = {
            "message": {
                **({"internetMessageHeaders": extra} if extra else {}),
                **({"replyTo": [{"emailAddress": {"address": headers["Reply-To"]}}]} if headers.get("Reply-To") else {}),
                "subject": subject,
                "body": {"contentType": "HTML", "content": html} if html else {"contentType": "Text", "content": body_text},  # Microsoft writes the plain text itself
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
