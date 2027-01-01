"""Z9 Control Center: network report API routes (/api/reports/*).

The card *Automated Reports*: its settings, downloading a network report as PDF or XML, and sending one now. The reports are made
in z9_report_files.py and sent by z9_mail_sender.py through the mail account of z9_mail_account.py; the report library and its
schedules are in z9_scheduled_reports.py (/api/v57/reports/*).

The admin check of the POST routes runs in serve_map before the router. The scheduled report runs in serve_map's background
monitor, with attachments() and remember_result() from here.
"""
from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any, Callable

from z9_baseline import report_diff
from z9_mail_account import ACCOUNT_KEYS, account, admin, refusal, to_reports
from z9_mail_sender import clean_report_numbers, mail_ready, send_report_email
from z9_multi_wan import get_multi_wan_config
from z9_report_files import MODES, build_pdf_report, build_xml_report, number_or
from z9_replay_clip import generate_replay_clip_svg

_KEYS = ("enabled", "mode", "format", "scheduleHours", "to")


def _reports(settings: dict[str, Any]) -> dict[str, Any]:
    rep = settings.get("reports")
    return dict(rep) if isinstance(rep, dict) else {}


def report_file(fmt: str, mode: str, topo: dict[str, Any], history: dict[str, Any], settings: dict[str, Any],
                wan: dict[str, Any] | None, topology_path: Path, lang: str = "") -> tuple[str, str, bytes]:
    """One network report as (file name, MIME type, content); fmt is "pdf" or "xml"."""
    from z9_page_text import resolve_report_lang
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


def _route_settings(req: Any) -> None:
    if not admin(req):
        return
    settings = req.settings()
    rep, mail = _reports(settings), account(settings)
    req.send(200, {
        "ok": True,
        "reports": {
            "enabled": bool(rep.get("enabled", False)),
            "mode": str(rep.get("mode") or "executive"),
            "format": str(rep.get("format") or "pdf"),
            "scheduleHours": number_or(rep.get("scheduleHours"), 0),
            "to": str(rep.get("to") or ""),
            "ready": mail_ready(mail),
            "lastSentAt": str(rep.get("lastSentAt") or ""),
            "lastError": str(rep.get("lastError") or ""),
            "lastErrorKey": str(rep.get("lastErrorKey") or ""),
            "lastErrorParams": rep.get("lastErrorParams") or {},
        },
    })


def _route_settings_save(req: Any) -> None:
    body = clean_report_numbers(req.body(allow_empty=True))
    if any(k in body for k in ACCOUNT_KEYS):  # a script from before the mail account had its own address
        raise ValueError("The e-mail account is now set with POST /api/mail/settings.")

    def _mut(cur: dict[str, Any]) -> None:
        cur["reports"] = {**_reports(cur), **{k: body[k] for k in _KEYS if k in body}}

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
    settings = req.settings()
    rep = _reports(settings)
    mode = _mode(body.get("mode") or rep.get("mode"))
    fmt = str(body.get("format") or rep.get("format") or "pdf").strip().lower()
    try:
        res = send(to_reports(settings), f"[Z9 Control Center] {mode.title()} Network Report", f"Attached is your automated Z9 Control Center {mode} report.",
                   attachments(fmt if fmt in ("pdf", "xml", "both") else "pdf", mode, *_report_args(req)))
    except Exception as exc:  # a report that could not be made
        res = refusal(exc)
    remember_result(req.update_settings, res)
    req.send_result(res)


ROUTES = [
    ("GET", "/api/reports/settings", _route_settings, None),
    ("POST", "/api/reports/settings", _route_settings_save, None),
    ("GET", "/api/reports/download", _route_download, None),
    ("POST", "/api/reports/send", _route_send, None),
]
