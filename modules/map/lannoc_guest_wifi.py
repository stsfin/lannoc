"""Guest Wi-Fi (/api/v47/guest-wifi*): changes the password by hand or on a schedule, on the router first, and then tells, prints and uploads it."""
from __future__ import annotations

import datetime
import json
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List

import lannoc_flow_scheduler
from lannoc_common import KeyedError, write_json as _write_json
from lannoc_guest_password import change_password, check_password
from lannoc_guest_wifi_delivery import _remove_printed, _said, _shown, print_guest_wifi_poster, push_guest_wifi_ftp, record_guest_wifi_delivery
from lannoc_guest_wifi_posters import build_guest_wifi_poster_html, build_guest_wifi_poster_pdf
from lannoc_guest_wifi_settings import _clock, _config_lock, _gen_password, _guest_wifi_file, _local, _now_iso, get_guest_wifi_config, save_guest_wifi_config, shown_guest_wifi


def _send_guest_wifi_notification(cfg: Dict[str, Any], new_pw: str) -> Dict[str, Any] | None:
    wh = str(cfg.get("notifyWebhook") or "").strip()
    if not wh:
        return None
    try:
        msg = f"📶 Daily Guest Wi-Fi Updated\nSSID: {cfg.get('ssid')}\nPassword: {new_pw}\nRotated: {datetime.datetime.now():%Y-%m-%d %H:%M}"
        body = json.dumps({"content": msg, "text": msg, "ssid": cfg.get("ssid"), "password": new_pw}).encode("utf-8")
        req = urllib.request.Request(
            wh,
            data=body,
            headers={"Content-Type": "application/json", "User-Agent": "LAN-NOC-GuestWiFi/4.7"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            return _said(True, "guestNotified", "The message was sent.")
    except Exception as exc:
        return _said(False, "guestNotifyFailed", "The message was not sent: {detail}", detail=str(exc)[:160])


def _change(data_dir: Path, **values: Any) -> Dict[str, Any]:
    """Saves these values over the settings as they are now. A new password goes into the history too."""
    with _config_lock:
        cur = get_guest_wifi_config(data_dir)["config"]
        cur.pop("qrPayload", None)
        cur.update(values)
        if "password" in values:
            cur["history"] = [{"ts": cur["lastRotated"], "ssid": cur["ssid"], "password": cur["password"], "routerType": cur.get("routerType", "manual")},
                              *(cur.get("history") or [])][:14]
        _write_json(_guest_wifi_file(data_dir), cur)
    return cur


def _deliver(data_dir: Path, cfg: Dict[str, Any], saved: Dict[str, Any] | None) -> List[Dict[str, Any]]:
    """Prints and uploads what is ticked on the card."""
    told = []
    if cfg.get("autoPrintOnRotate"):
        told.append(record_guest_wifi_delivery(data_dir, "print", print_guest_wifi_poster(data_dir, saved=saved)))
    if cfg.get("autoFtpOnRotate"):
        told.append(record_guest_wifi_delivery(data_dir, "ftp", push_guest_wifi_ftp(data_dir, saved=saved)))
    return told


_rotate_lock = threading.Lock()  # the button and the schedule must not change it at the same time


def rotate_guest_wifi(data_dir: Path, payload: Dict[str, Any], saved: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """A new password, first on the router. When the router does not take it, nothing is saved, sent or printed: the card and the
    posters keep the password that works, and lastFailure says why. Raises the router's KeyedError."""
    with _rotate_lock:
        cur = get_guest_wifi_config(data_dir)["config"]
        cur.pop("qrPayload", None)
        new_pw = str(payload.get("password") or "").strip() or _gen_password(cur.get("wordStyle", "readable"))
        router = None
        try:
            if cur.get("security") != "nopass":
                check_password(new_pw)
            if cur.get("routerType", "manual") != "manual":
                router = change_password(cur, new_pw, saved or {})
        except KeyedError as exc:
            _change(data_dir, lastFailure={"at": _now_iso(), "error": str(exc), "error_key": exc.key, "error_params": exc.params})
            raise
        now = _now_iso()
        cur = _change(data_dir, password=new_pw, lastRotated=now, lastFailure=None)  # the router took a while: what was saved meanwhile stays
    told = [_send_guest_wifi_notification(cur, new_pw)]
    told = [_shown(r) for r in told if r]
    told += _deliver(data_dir, cur, saved)
    res = get_guest_wifi_config(data_dir)
    res["router"] = router  # None: only the card has the new password
    res["delivery"] = told  # how the message, the printing and the upload went
    return res


def _schedule_matches(text: str, minute: datetime.datetime) -> bool:
    """A time such as 06:00 for every day, or a cron schedule as in Flows."""
    clock = _clock(text)
    return clock == (minute.hour, minute.minute) if clock else lannoc_flow_scheduler._cron_matches_now(text, minute)


def _rotation_slot(cfg: Dict[str, Any], now: datetime.datetime) -> datetime.datetime | None:
    """The latest time before now that Daily or Weekly has for the change. None for the other choices."""
    clock, weekly = _clock(cfg.get("rotationAt")), cfg.get("rotation") == "weekly"
    if not clock or not (weekly or cfg.get("rotation") == "daily"):
        return None
    slot = now.replace(hour=clock[0], minute=clock[1], second=0, microsecond=0)
    slot -= datetime.timedelta(days=(now.isoweekday() - int(cfg.get("rotationDay") or 1)) % 7 if weekly else 0)
    return slot if slot <= now else slot - datetime.timedelta(days=7 if weekly else 1)


def run_due(data_dir: Path, read_settings_fn: Callable[[], Dict[str, Any]], before: datetime.datetime, now: datetime.datetime) -> None:
    """Does what became due after before and up to now. A daily or weekly change that was missed while the server was off is made up for."""
    cfg = get_guest_wifi_config(data_dir)["config"]
    minute = before.replace(second=0, microsecond=0)
    passed = min(180, int((now - minute).total_seconds() // 60))
    scheduled = bool(cfg.get("autoScheduleEnabled")) and any(
        _schedule_matches(str(cfg.get("autoScheduleCron") or ""), now.replace(second=0, microsecond=0) - datetime.timedelta(minutes=i)) for i in range(passed))
    slot = _rotation_slot(cfg, now)
    done = max(filter(None, (_local(cfg.get("rotationSince")), _local(cfg.get("lastRotated")))), default=now)
    if (slot and slot > done) or (scheduled and cfg.get("rotation") == "schedule"):
        _change(data_dir, rotationSince=_now_iso())  # a router that refuses is not asked again before the next time
        rotate_guest_wifi(data_dir, {}, saved=read_settings_fn() or {})
    elif scheduled:
        _deliver(data_dir, cfg, read_settings_fn() or {})


_scheduler_started = False


def start_guest_wifi_scheduler(data_dir: Path, read_settings_fn: Callable[[], Dict[str, Any]]) -> None:
    """Start the background daemon thread that runs scheduled Guest Wi-Fi rotation/print/FTP."""
    global _scheduler_started
    if _scheduler_started:
        return
    _scheduler_started = True

    def _loop() -> None:
        before = datetime.datetime.now()
        while True:
            time.sleep(25)
            now = datetime.datetime.now()
            try:
                _remove_printed(time.time())
                run_due(data_dir, read_settings_fn, before, now)
            except Exception:
                pass  # why the router refused is on the card (lastFailure)
            before = now

    threading.Thread(target=_loop, name="lannoc-guest-wifi-sched", daemon=True).start()


# ---------------------------------------------------------------------------
# HTTP routes (served through modules/core/lannoc_router.py). Always on: no module switch covers
# guest Wi-Fi yet. Admin PIN gates for the POST routes stay in serve_map.py. The public QR and
# screen pages (/guest-wifi/...) are served by serve_map.py before the login gate.
# ---------------------------------------------------------------------------
def route_config(req: Any) -> None:
    req.send(200, shown_guest_wifi(get_guest_wifi_config(req.data_dir), req.is_admin()))


def route_poster_html(req: Any) -> None:
    lang = req.query("lang").strip()[:8]
    req.send_bytes(200, "text/html; charset=utf-8", build_guest_wifi_poster_html(req.data_dir, lang=lang, saved=req.settings()).encode("utf-8"))


def route_poster_pdf(req: Any) -> None:
    lang = req.query("lang").strip()[:8]
    pdf = build_guest_wifi_poster_pdf(req.data_dir, saved=req.settings(), lang=lang)
    req.send_bytes(200, "application/pdf", pdf, {"Content-Disposition": 'inline; filename="guest-wifi-poster.pdf"'})


def route_save(req: Any) -> None:
    req.send(200, shown_guest_wifi(save_guest_wifi_config(req.data_dir, req.body(allow_empty=True)), req.is_admin()))


def route_rotate(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, shown_guest_wifi(rotate_guest_wifi(req.data_dir, body, saved=req.settings()), req.is_admin()))


def route_print(req: Any) -> None:
    res = print_guest_wifi_poster(req.data_dir, saved=req.settings())
    record_guest_wifi_delivery(req.data_dir, "print", res)
    req.send_result(res)


def route_ftp_push(req: Any) -> None:
    res = push_guest_wifi_ftp(req.data_dir, saved=req.settings())
    record_guest_wifi_delivery(req.data_dir, "ftp", res)
    req.send_result(res)


ROUTES = [
    ("GET", "/api/v47/guest-wifi", route_config, None),
    ("GET", "/api/v47/guest-wifi/poster", route_poster_html, None),
    ("GET", "/api/v47/guest-wifi/poster.pdf", route_poster_pdf, None),
    ("POST", "/api/v47/guest-wifi", route_save, None),
    ("POST", "/api/v47/guest-wifi/rotate", route_rotate, None),
    ("POST", "/api/v47/guest-wifi/print", route_print, None),
    ("POST", "/api/v47/guest-wifi/ftp-push", route_ftp_push, None),
]
