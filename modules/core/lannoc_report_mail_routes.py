"""Z9 Control Center: network report and report mailbox API routes (/api/reports/*).

The *Automated Reports & Email* card: its settings, downloading a network report as PDF or XML, sending one now, and
connecting a Gmail or Microsoft 365 mailbox. The reports are made in lannoc_report_files.py and sent by lannoc_mail_sender.py; the report library and
its schedules are in lannoc_scheduled_reports.py (/api/v57/reports/*).

Sign-in and the admin check of the POST routes run in serve_map before the router. The provider sends the browser back to
the callback without a sign-in header, so it only accepts a one-time state that oauth-url handed out. The scheduled report
runs in serve_map's background monitor, with attachments() and remember_result() from here.
"""
from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any, Callable

from lannoc_baseline import report_diff
from lannoc_common import KeyedError, secret_for
from lannoc_multi_wan import get_multi_wan_config
from lannoc_oauth_window import send_sign_in_page
from lannoc_mail_sender import SERVICE, clean_report_numbers, exchange_oauth_code, get_oauth_url, mail_ready, mailbox_token_fits, send_report_email
from lannoc_report_files import MODES, build_pdf_report, build_xml_report, number_or
from lannoc_replay_clip import generate_replay_clip_svg

_TEXT_KEYS = ("enabled", "provider", "mode", "format", "scheduleHours", "to", "from", "smtpHost", "smtpPort", "username", "clientId", "tenantId")


def _reports(settings: dict[str, Any]) -> dict[str, Any]:
    rep = settings.get("reports")
    return dict(rep) if isinstance(rep, dict) else {}


def report_file(fmt: str, mode: str, topo: dict[str, Any], history: dict[str, Any], settings: dict[str, Any],
                wan: dict[str, Any] | None, topology_path: Path, lang: str = "") -> tuple[str, str, bytes]:
    """One network report as (file name, MIME type, content); fmt is "pdf" or "xml"."""
    from lannoc_page_text import resolve_report_lang
    eff_lang = resolve_report_lang(settings, lang=lang)
    tracked = settings.get("trackedDomainsCerts") if isinstance(settings.get("trackedDomainsCerts"), list) else []
    bdiff = report_diff(topology_path, topo)
    if fmt == "xml":
        return f"lannoc-{mode}-report.xml", "application/xml", build_xml_report(topo, mode, history, bdiff, tracked, wan)
    return f"lannoc-{mode}-report.pdf", "application/pdf", build_pdf_report(topo, mode, history, bdiff, tracked, wan, lang=eff_lang)


def attachments(fmt: str, mode: str, topo: dict[str, Any], history: dict[str, Any], settings: dict[str, Any], *args: Any) -> list[tuple[str, str, bytes]]:
    """The report files for an e-mail; fmt is "pdf", "xml" or "both", the rest as for report_file(). With the replay clip if that is on."""
    files = [report_file(f, mode, topo, history, settings, *args) for f in ("pdf", "xml") if fmt in (f, "both")]
    lines = get_multi_wan_config(settings)  # the switch of the clip is kept there
    if lines["attachReplayClip"]:
        clip = generate_replay_clip_svg(topo, history.get("events") or [], hours=number_or(lines["replayClipHours"], 6))
        files.append((clip["filename"], clip["format"], clip["svg"].encode("utf-8")))
    return files


def send(rep: dict[str, Any], subject: str, text: str, atts: list[tuple[str, str, bytes]]) -> dict[str, Any]:
    """send_report_email() with the errors it raises (wrong password, connection refused, timeout) as an answer."""
    try:
        return send_report_email(rep, subject, text, atts)
    except Exception as exc:
        return refusal(exc)


def refusal(exc: Exception) -> dict[str, Any]:
    return exc.refusal() if isinstance(exc, KeyedError) else {"ok": False, "error": str(exc) or type(exc).__name__}


def remember_result(update_settings: Callable[[Callable[[dict[str, Any]], None]], Any], res: dict[str, Any]) -> None:
    """Saves when the last report went out, or why it did not, for the card."""
    def _mut(cur: dict[str, Any]) -> None:
        rep = _reports(cur)
        if res.get("ok"):
            rep["lastSentAt"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        why = (res.get("warning") or {}) if res.get("ok") else res  # sent, but not to everybody
        rep.update(lastError=str(why.get("error") or ""), lastErrorKey=str(why.get("error_key") or ""), lastErrorParams=why.get("error_params") or {})
        cur["reports"] = rep

    update_settings(_mut)


def _mode(value: Any) -> str:
    m = str(value or "").strip().lower()
    return m if m in MODES else "executive"


def _report_args(req: Any) -> tuple[Any, ...]:
    return req.topology(), req.service("history_payload"), req.settings(), req.service("wan_latency").snapshot() or None, req.topology_path()


def _admin(req: Any) -> bool:
    ok = req.http._report_admin_ok()
    if not ok:
        req.send(403, {"ok": False, "error": "Admin PIN or API Key required", "error_key": "baselineAuthReq"})
    return ok


def _route_settings(req: Any) -> None:
    if not _admin(req):
        return
    rep = _reports(req.settings())
    req.send(200, {
        "ok": True,
        "reports": {
            "enabled": bool(rep.get("enabled", False)),
            "provider": str(rep.get("provider") or "smtp"),
            "mode": str(rep.get("mode") or "executive"),
            "format": str(rep.get("format") or "pdf"),
            "scheduleHours": number_or(rep.get("scheduleHours"), 0),
            "to": str(rep.get("to") or ""),
            "from": str(rep.get("from") or ""),
            "smtpHost": str(rep.get("smtpHost") or ""),
            "smtpPort": number_or(rep.get("smtpPort"), 587),
            "username": str(rep.get("username") or ""),
            "clientId": str(rep.get("clientId") or ""),
            "tenantId": str(rep.get("tenantId") or "common"),
            "hasPassword": bool(rep.get("password")),
            "hasClientSecret": bool(rep.get("clientSecret")),
            "hasRefreshToken": bool(rep.get("refreshToken")) and mailbox_token_fits(rep),
            "ready": mail_ready(rep),
            "lastSentAt": str(rep.get("lastSentAt") or ""),
            "lastError": str(rep.get("lastError") or ""),
            "lastErrorKey": str(rep.get("lastErrorKey") or ""),
            "lastErrorParams": rep.get("lastErrorParams") or {},
        },
    })


def _route_settings_save(req: Any) -> None:
    body = clean_report_numbers(req.body(allow_empty=True))

    def _mut(cur: dict[str, Any]) -> None:
        old, rep = _reports(cur), _reports(cur)
        rep.update({k: body[k] for k in _TEXT_KEYS if k in body})
        # empty keeps the saved password, but only for the mail server it was saved for
        uses_smtp = rep.get("provider") not in SERVICE  # with Google or Microsoft the hidden mail server fields must not refuse the save
        try:
            rep["password"] = secret_for(body.get("password"), old.get("password") if rep.get("username") else "", rep.get("smtpHost"), old.get("smtpHost"))
        except KeyedError:
            if uses_smtp:
                raise
            rep["password"] = ""
        if body.get("clientSecret"):
            rep["clientSecret"] = str(body["clientSecret"])
        # a sign-in belongs to one provider and one client ID
        if old.get("provider") in SERVICE:
            rep.setdefault("tokenProvider", old["provider"])
        if str(rep.get("clientId") or "") != str(old.get("clientId") or ""):
            for k in ("refreshToken", "accessToken", "tokenProvider"):
                rep.pop(k, None)
        cur["reports"] = rep

    req.update_settings(_mut)
    req.send(200, {"ok": True})


def _route_download(req: Any) -> None:
    fmt = "xml" if str(req.query("format", "pdf")).strip().lower() == "xml" else "pdf"
    mode = _mode(req.query("mode"))
    name, mime, raw = report_file(fmt, mode, *_report_args(req))
    http = req.http
    http.send_response(200)
    http.send_header("Content-Type", f"{mime}; charset=utf-8" if fmt == "xml" else mime)
    http.send_header("Content-Disposition", f'attachment; filename="{name}"')
    http.send_header("Content-Length", str(len(raw)))
    http.end_headers()
    http.wfile.write(raw)


def _route_send(req: Any) -> None:
    body = req.body(allow_empty=True)
    rep = _reports(req.settings())
    mode = _mode(body.get("mode") or rep.get("mode"))
    fmt = str(body.get("format") or rep.get("format") or "pdf").strip().lower()
    try:
        res = send(rep, f"[Z9 Control Center] {mode.title()} Network Report", f"Attached is your automated Z9 Control Center {mode} report.",
                   attachments(fmt if fmt in ("pdf", "xml", "both") else "pdf", mode, *_report_args(req)))
    except Exception as exc:  # a report that could not be made
        res = refusal(exc)
    remember_result(req.update_settings, res)
    req.send_result(res)


def _route_oauth_url(req: Any) -> None:
    if not _admin(req):
        return
    prov = str(req.query("provider", "gmail")).strip().lower()
    rep = _reports(req.settings())
    cid = str(req.query("clientId") or rep.get("clientId") or "").strip()
    ten = str(req.query("tenantId") or rep.get("tenantId") or "common").strip()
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
        req.send(200, {"ok": True, "url": get_oauth_url(prov, cid, redirect_uri, ten, state=state), "redirectUri": redirect_uri})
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
        rep = _reports(req.settings())
        # Outside the settings lock: every other request that reads settings would wait for the provider.
        toks = exchange_oauth_code(prov, code, str(rep.get("clientId") or "").strip(), str(rep.get("clientSecret") or "").strip(),
                                   started_redirect, str(rep.get("tenantId") or "common").strip())
        if not toks.get("refresh_token"):  # without it the mailbox would work for an hour
            raise KeyedError("emlErrConnect", "The mailbox is not connected. Sign in with Google or Microsoft first.")

        def _mut(cur: dict[str, Any]) -> None:
            cur["reports"] = {**_reports(cur), "provider": prov, "tokenProvider": prov, "refreshToken": str(toks["refresh_token"]),
                              "accessToken": str(toks.get("access_token") or "")}

        req.update_settings(_mut)
        send_sign_in_page(req, "report", "✓ Mailbox Connected")
    except Exception as exc:
        failed(exc)


def keep_new_refresh_token(update_settings: Callable[[Callable[[dict[str, Any]], None]], Any], old: str, new: str) -> None:
    """Saves the refresh token that Microsoft gave in place of the old one."""
    def _mut(cur: dict[str, Any]) -> None:
        rep = _reports(cur)
        if rep.get("refreshToken") == old:
            cur["reports"] = {**rep, "refreshToken": new}

    update_settings(_mut)


ROUTES = [
    ("GET", "/api/reports/settings", _route_settings, None),
    ("POST", "/api/reports/settings", _route_settings_save, None),
    ("GET", "/api/reports/download", _route_download, None),
    ("POST", "/api/reports/send", _route_send, None),
    ("GET", "/api/reports/oauth-url", _route_oauth_url, None),
    ("GET", "/api/reports/oauth-callback", _route_oauth_callback, None),
]
