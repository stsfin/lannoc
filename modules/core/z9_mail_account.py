"""The e-mail account of the server and its API routes (/api/mail/settings, /api/mail/test, /api/reports/oauth-*).

One account sends everything: reports, flows and ticket replies. With it a Gmail or Microsoft 365 mailbox is signed in. The mail
itself is sent by z9_mail_sender.py and read by z9_mail_reader.py.

It is saved under "mail" in the settings. Before, it was part of "reports": account() still finds it there, and the next save
moves it. The sign-in page comes back to /api/reports/oauth-callback, the address people registered at Google and Microsoft.
That callback has no sign-in header, so it only accepts a one-time state that oauth-url handed out.
"""
from __future__ import annotations

from typing import Any, Callable

from z9_common import KeyedError, now_iso, secret_for
from z9_mail_sender import (SERVICE, clean_report_numbers, exchange_oauth_code, get_oauth_url, mail_ready, mailbox_can_read,
                            mailbox_token_fits, send_report_email)
from z9_oauth_window import send_sign_in_page
from z9_report_files import number_or

_FIELDS = ("provider", "from", "smtpHost", "smtpPort", "username", "clientId", "tenantId")
_SIGN_IN = ("refreshToken", "accessToken", "tokenProvider", "scope", "connectedAt")
ACCOUNT_KEYS = (*_FIELDS, "password", "clientSecret", *_SIGN_IN)


def account(settings: dict[str, Any]) -> dict[str, Any]:
    """The mail account, without a recipient."""
    mail = settings.get("mail")
    if isinstance(mail, dict):
        return dict(mail)
    old = settings.get("reports")
    return {k: old[k] for k in ACCOUNT_KEYS if k in old} if isinstance(old, dict) else {}


def _keep(settings: dict[str, Any], mail: dict[str, Any]) -> None:
    settings["mail"] = mail
    if isinstance(settings.get("reports"), dict):
        settings["reports"] = {k: v for k, v in settings["reports"].items() if k not in ACCOUNT_KEYS}


def to_reports(settings: dict[str, Any]) -> dict[str, Any]:
    """The mail account with the recipients of the reports: whom a mail goes to when nobody else is named."""
    rep = settings.get("reports")
    return {**account(settings), "to": str(rep.get("to") or "") if isinstance(rep, dict) else ""}


def refusal(exc: Exception) -> dict[str, Any]:
    return exc.refusal() if isinstance(exc, KeyedError) else {"ok": False, "error": str(exc) or type(exc).__name__}


def admin(req: Any) -> bool:
    ok = req.http._report_admin_ok()
    if not ok:
        req.send(403, {"ok": False, "error": "Sign in as an administrator, or use an API key", "error_key": "baselineAuthReq"})
    return ok


def _route_settings(req: Any) -> None:
    if not admin(req):
        return
    mail = account(req.settings())
    req.send(200, {"ok": True, "mail": {
        **{k: str(mail.get(k) or "") for k in _FIELDS},
        "provider": str(mail.get("provider") or "smtp"),
        "smtpPort": number_or(mail.get("smtpPort"), 587),
        "tenantId": str(mail.get("tenantId") or "common"),
        "hasPassword": bool(mail.get("password")),
        "hasClientSecret": bool(mail.get("clientSecret")),
        "connected": bool(mail.get("refreshToken")) and mailbox_token_fits(mail),
        "ready": mail_ready(mail),
    }})


def _route_settings_save(req: Any) -> None:
    body = clean_report_numbers(req.body(allow_empty=True))

    def _mut(cur: dict[str, Any]) -> None:
        old = account(cur)
        mail = {**old, **{k: body[k] for k in _FIELDS if k in body}}
        # empty keeps the saved password, but only for the mail server it was saved for
        try:
            mail["password"] = secret_for(body.get("password"), old.get("password") if mail.get("username") else "", mail.get("smtpHost"), old.get("smtpHost"))
        except KeyedError:
            if mail.get("provider") not in SERVICE:  # with Google or Microsoft the hidden mail server fields must not refuse the save
                raise
            mail["password"] = ""
        if body.get("clientSecret"):
            mail["clientSecret"] = str(body["clientSecret"])
        # a sign-in belongs to one provider and one client ID
        if old.get("provider") in SERVICE:
            mail.setdefault("tokenProvider", old["provider"])
        if str(mail.get("clientId") or "") != str(old.get("clientId") or ""):
            for k in _SIGN_IN:
                mail.pop(k, None)
        _keep(cur, mail)

    req.update_settings(_mut)
    req.send(200, {"ok": True})


def _route_test(req: Any) -> None:
    to = str(req.body(allow_empty=True).get("to") or "").strip()
    try:
        res = send_report_email({**account(req.settings()), "to": to}, "[Z9 Control Center] Test", "This is a test of the e-mail settings of Z9 Control Center.", [])
    except Exception as exc:
        res = refusal(exc)
    req.send_result(res)


def _route_oauth_url(req: Any) -> None:
    if not admin(req):
        return
    settings = req.settings()
    mail = account(settings)
    prov = str(req.query("provider", "gmail")).strip().lower()
    cid = str(req.query("clientId") or mail.get("clientId") or "").strip()
    ten = str(req.query("tenantId") or mail.get("tenantId") or "common").strip()
    proto = str(req.headers.get("X-Forwarded-Proto") or "http").split(",")[0].strip()
    host_hdr = str(req.headers.get("Host") or "localhost:30027").strip()
    origin = str(req.query("origin") or f"{proto}://{host_hdr}").rstrip("/")
    redirect_uri = f"{origin}/api/reports/oauth-callback"
    if not cid:
        req.send(200, {"ok": False, "error": "Enter and save your OAuth2 Client ID first.", "error_key": "ui.gdriveClientIdRequired", "redirectUri": redirect_uri})
        return
    try:
        # One-time state: the callback only accepts a sign-in that this server started (no login CSRF,
        # which could otherwise link someone else's mailbox and send the reports from it).
        state = req.service("new_oauth_state")(f"report_{prov}", redirect_uri)
        tickets = settings.get("ticketMail")
        read = isinstance(tickets, dict) and bool(tickets.get("enabled"))  # Z9 asks to read the mailbox only when it has to
        req.send(200, {"ok": True, "url": get_oauth_url(prov, cid, redirect_uri, ten, state=state, read=read), "redirectUri": redirect_uri})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_oauth_callback(req: Any) -> None:
    def failed(exc: Exception, status: int = 200) -> None:
        send_sign_in_page(req, "report", "Mailbox Sign-In Failed", refusal(exc), status)

    err = str(req.query("error")).strip()
    code = str(req.query("code")).strip()
    rec = req.service("take_oauth_state")("report", str(req.query("state")).strip())
    if not rec:
        failed(KeyedError("gdriveErrState", "The sign-in took too long or was not started here. Start it again."), 400)
        return
    prov, started_redirect = rec[0].removeprefix("report_"), rec[1]
    if err or not code:
        why = str(req.query("error_description") or err or "no code").strip()[:200]
        failed(KeyedError("emlErrCancelled", f"{SERVICE[prov]} ended the sign-in: {why}", {"service": SERVICE[prov], "reason": why}))
        return
    try:
        mail = account(req.settings())
        # Outside the settings lock: every other request that reads settings would wait for the provider.
        toks = exchange_oauth_code(prov, code, str(mail.get("clientId") or "").strip(), str(mail.get("clientSecret") or "").strip(),
                                   started_redirect, str(mail.get("tenantId") or "common").strip())
        if not toks.get("refresh_token"):  # without it the mailbox would work for an hour
            raise KeyedError("emlErrConnect", "The mailbox is not connected. Sign in with Google or Microsoft first.")

        def _mut(cur: dict[str, Any]) -> None:
            _keep(cur, {**account(cur), "provider": prov, "tokenProvider": prov, "refreshToken": str(toks["refresh_token"]),
                        "accessToken": str(toks.get("access_token") or ""), "scope": str(toks.get("scope") or ""), "connectedAt": now_iso()})

        req.update_settings(_mut)
        send_sign_in_page(req, "report", "✓ Mailbox Connected")
    except Exception as exc:
        failed(exc)


def keep_new_refresh_token(update_settings: Callable[[Callable[[dict[str, Any]], None]], Any], old: str, new: str) -> None:
    """Saves the refresh token that Microsoft gave in place of the old one."""
    def _mut(cur: dict[str, Any]) -> None:
        mail = account(cur)
        if mail.get("refreshToken") == old:
            _keep(cur, {**mail, "refreshToken": new})

    update_settings(_mut)


def can_read(mail: dict[str, Any]) -> bool:
    """Whether the connected Gmail or Microsoft 365 mailbox may be read."""
    return mail.get("provider") in SERVICE and mailbox_can_read(mail)


ROUTES = [
    ("GET", "/api/mail/settings", _route_settings, None),
    ("POST", "/api/mail/settings", _route_settings_save, None),
    ("POST", "/api/mail/test", _route_test, None),
    ("GET", "/api/reports/oauth-url", _route_oauth_url, None),
    ("GET", "/api/reports/oauth-callback", _route_oauth_callback, None),
]
