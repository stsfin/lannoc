"""Alert routing (/api/v38/alert-routing*): one channel for alerts, with quiet hours and presets for known services."""
from __future__ import annotations

import base64
import datetime
import json
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from lannoc_alerts import RETRY_AFTER_SEC, due_again, due_on_disk, mask_webhook_url
from lannoc_backup import _atomic_write_json, _now_iso
from lannoc_common import read_json

DEFAULT_ROUTING: dict[str, Any] = {
    "enabled": False,
    "preset": "slack",          # slack | teams | ntfy | gotify | discord | generic
    "url": "",
    "token": "",                # optional Bearer / Gotify X-Gotify-Key / Ntfy token
    "quietEnabled": False,
    "quietStart": "22:00",
    "quietEnd": "07:00",
    "bypassCritical": True,
    "events": {
        "outage": True,
        "unknownMac": True,
        "sslExpiry": True,
        "drift": True,
    },
}


def get_alert_routing_config(saved: dict[str, Any], mask_secret: bool = True) -> dict[str, Any]:
    raw = (saved or {}).get("alertRouting") if isinstance((saved or {}).get("alertRouting"), dict) else {}
    cfg = dict(DEFAULT_ROUTING)
    cfg.update(raw)
    ev = dict(DEFAULT_ROUTING["events"])
    if isinstance(raw.get("events"), dict):
        ev.update(raw["events"])
    cfg["events"] = ev
    cfg["hasToken"] = bool(cfg.get("token"))
    if mask_secret:  # a webhook address is a password: whoever knows it can post there
        cfg["token"] = ""
        cfg["url"] = mask_webhook_url(str(cfg.get("url") or ""))
    return cfg


def _kept_webhook(new: Any, old: str) -> str:
    """The address to use: the masked form that the page was given stands for the saved one."""
    n = str(new or "").strip()
    return old if old and n == mask_webhook_url(old) else n


def save_alert_routing_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = get_alert_routing_config(saved, mask_secret=False)
    for k in ("preset", "quietStart", "quietEnd"):
        if k in body and isinstance(body[k], str):
            cur[k] = body[k].strip()
    if isinstance(body.get("url"), str):
        cur["url"] = _kept_webhook(body["url"], str(cur.get("url") or ""))
    if cur["preset"] not in ("slack", "teams", "ntfy", "gotify", "discord", "generic"):
        cur["preset"] = "slack"
    for bk in ("enabled", "quietEnabled", "bypassCritical"):
        if bk in body:
            cur[bk] = bool(body[bk])
    if isinstance(body.get("events"), dict):
        for ek in ("outage", "unknownMac", "sslExpiry", "drift"):
            if ek in body["events"]:
                cur["events"][ek] = bool(body["events"][ek])
    tok = str(body.get("token") or "").strip()
    if tok:
        cur["token"] = tok
    saved["alertRouting"] = cur
    return get_alert_routing_config(saved, mask_secret=True)


def is_in_quiet_hours(cfg: dict[str, Any], now_dt: datetime.datetime | None = None) -> bool:
    if not cfg.get("quietEnabled"):
        return False
    now = now_dt or datetime.datetime.now()
    try:
        sh, sm = [int(x) for x in str(cfg.get("quietStart") or "22:00").split(":")]
        eh, em = [int(x) for x in str(cfg.get("quietEnd") or "07:00").split(":")]
    except Exception:
        return False
    cur_m = now.hour * 60 + now.minute
    s_m = sh * 60 + sm
    e_m = eh * 60 + em
    if s_m <= e_m:
        return s_m <= cur_m < e_m
    return cur_m >= s_m or cur_m < e_m


def _is_transient_error(exc: Exception) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code == 429 or exc.code >= 500
    return isinstance(exc, (urllib.error.URLError, TimeoutError, OSError))


class _RoutedRetryQueue:
    """The alerts that the channel did not take because of the network or a busy service, kept on disk until they are sent."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._wake = threading.Condition(self._lock)
        self._waiting: list[dict[str, Any]] = []
        self._thread: threading.Thread | None = None
        self._queue_path: Path | None = None
        self._settings_getter: Callable[[], dict[str, Any]] | None = None
        self._logger: Callable[[str], None] | None = None

    def configure(self, queue_path: Path | None, settings_getter: Callable[[], dict[str, Any]], logger: Callable[[str], None] | None) -> None:
        with self._lock:
            self._queue_path = Path(queue_path) if queue_path is not None else None
            self._settings_getter, self._logger = settings_getter, logger
            self._waiting = self._load()
            if self._waiting:
                self._ensure_thread_locked()
            self._wake.notify_all()

    def _save_locked(self) -> None:
        if self._queue_path is None:
            return
        payload = [{**{k: x[k] for k in ("title", "message", "severity", "ts", "tries")}, "dueAt": due_on_disk(x["due"])} for x in self._waiting]
        try:
            _atomic_write_json(self._queue_path, payload)
        except OSError:
            pass

    def _load(self) -> list[dict[str, Any]]:
        waiting: list[dict[str, Any]] = []
        for entry in (read_json(self._queue_path, [], list) if self._queue_path is not None else [])[-50:]:
            try:
                if int(entry["tries"]) <= len(RETRY_AFTER_SEC):
                    waiting.append({"title": str(entry["title"]), "message": str(entry.get("message") or ""), "severity": str(entry.get("severity") or "info"),
                                    "ts": str(entry.get("ts") or _now_iso()), "tries": int(entry["tries"]), "due": due_again(entry["dueAt"])})
            except (KeyError, TypeError, ValueError, OverflowError):
                continue  # one damaged entry must not stop the server or the others
        return waiting

    def _ensure_thread_locked(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._loop, daemon=True, name="alert-routing-retry")
            self._thread.start()

    def _holds(self, title: str, message: str) -> bool:
        return any((x["title"], x["message"]) == (title, message) for x in self._waiting)

    def holds(self, title: str, message: str) -> bool:
        with self._lock:
            return self._holds(title, message)

    def enqueue(self, title: str, message: str, severity: str) -> None:
        """Whoever sends an alert again while the channel is still away (a scan, a rule) does not get it delivered twice."""
        with self._lock:
            if self._settings_getter is None or self._holds(title, message):
                return
            self._waiting = [*self._waiting, {"title": title, "message": message, "severity": severity, "ts": _now_iso(), "tries": 1,
                                              "due": time.monotonic() + RETRY_AFTER_SEC[0]}][-50:]
            self._save_locked()
            self._ensure_thread_locked()
            self._wake.notify_all()

    def retry_now(self) -> None:
        with self._lock:
            for item in self._waiting:
                item["due"] = 0.0
            self._save_locked()
            self._wake.notify_all()

    def _attempt(self, item: dict[str, Any], getter: Callable[[], dict[str, Any]], log: Callable[[str], None]) -> bool:
        """Sends one alert. True: done with it, False: try it again later."""
        try:
            saved = getter() or {}
            cfg = get_alert_routing_config(saved, mask_secret=False)
            if not cfg.get("enabled") or not str(cfg.get("url") or "").strip():
                return True
            res = send_routed_alert(saved, item["title"], f"{item['message']}\n(Sent late: this happened at {item['ts']}.)",
                                    severity=item["severity"], queue_on_failure=False)
            log(f"Alert routing: a waiting alert was {'held back by the quiet hours' if res.get('suppressed') else 'sent'} ({cfg['preset']}): {item['title']}")
            return True
        except Exception as exc:
            item["tries"] += 1
            if _is_transient_error(exc) and item["tries"] <= len(RETRY_AFTER_SEC):
                return False
            log(f"Alert routing: gave up on a waiting alert ({type(exc).__name__}): {item['title']}")  # the text of the error may hold the address
            return True

    def _loop(self) -> None:
        while True:
            with self._lock:
                if not self._waiting or self._settings_getter is None:
                    self._thread = None
                    return
                item = min(self._waiting, key=lambda x: x["due"])
                pause = item["due"] - time.monotonic()
                if pause > 0:
                    self._wake.wait(pause)
                    continue
                getter, log = self._settings_getter, self._logger or (lambda _msg: None)
            # It stays in the queue and in the file while it is sent: a server that stops meanwhile sends it after the start.
            done = self._attempt(item, getter, log)
            with self._lock:
                if done:
                    self._waiting = [x for x in self._waiting if x is not item]
                else:
                    item["due"] = time.monotonic() + RETRY_AFTER_SEC[item["tries"] - 1]
                self._save_locked()


_ROUTED_QUEUE = _RoutedRetryQueue()


def configure_retry_queue(queue_path: Path | None, *, settings_getter: Callable[[], dict[str, Any]], logger: Callable[[str], None] | None = None) -> None:
    """Where the waiting alerts are kept; the ones from before a restart go on. Called at the start of the server."""
    _ROUTED_QUEUE.configure(queue_path, settings_getter, logger)


def retry_routed_alerts_now() -> None:
    _ROUTED_QUEUE.retry_now()


def is_waiting(title: str, message: str) -> bool:
    """Whether this alert could not be sent and is tried again by itself."""
    return _ROUTED_QUEUE.holds(_one_line(title), message)


def _one_line(title: Any) -> str:
    return " ".join(str(title or "").split())


def send_routed_alert(
    saved: dict[str, Any],
    title: str,
    message: str,
    *,
    severity: str = "info",
    override: dict[str, Any] | None = None,
    queue_on_failure: bool = True,
) -> dict[str, Any]:
    cfg = get_alert_routing_config(saved, mask_secret=False)
    if override:
        for k in ("preset", "quietEnabled", "quietStart", "quietEnd", "bypassCritical"):
            if k in override and override[k] is not None:
                cfg[k] = override[k]
        if override.get("url") is not None:
            cfg["url"] = _kept_webhook(override["url"], str(cfg.get("url") or ""))
        if override.get("token"):
            cfg["token"] = str(override["token"]).strip()
    if not override and is_in_quiet_hours(cfg):
        if severity != "critical" or not cfg.get("bypassCritical", True):
            return {"ok": True, "suppressed": True, "reason": "quiet_hours"}

    url = str(cfg.get("url") or "").strip()
    if not url:
        raise ValueError("Webhook / Server URL is required")
    preset = cfg.get("preset") or "slack"
    tok = str(cfg.get("token") or "").strip()
    title = _one_line(title)
    hdrs: dict[str, str] = {"User-Agent": "Z9-Control-Center"}

    if preset == "slack":
        data = json.dumps({"text": f"*{title}*\n{message}"}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    elif preset == "teams":
        data = json.dumps({
            "@type": "MessageCard",
            "@context": "https://schema.org/extensions",
            "summary": title,
            "themeColor": "EF4444" if severity == "critical" else "38BDF8",
            "title": title,
            "text": message,
        }).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    elif preset == "ntfy":
        data = message.encode("utf-8")
        # A header holds plain ASCII only; ntfy reads the RFC 2047 form of anything else.
        hdrs["Title"] = title if title.isascii() else "=?UTF-8?B?" + base64.b64encode(title.encode("utf-8")).decode("ascii") + "?="
        hdrs["Priority"] = "high" if severity == "critical" else "default"
        if tok:
            hdrs["Authorization"] = f"Bearer {tok}"
    elif preset == "gotify":
        data = json.dumps({"title": title, "message": message, "priority": 8 if severity == "critical" else 5}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
        if tok:
            hdrs["X-Gotify-Key"] = tok
    elif preset == "discord":
        data = json.dumps({"content": f"**{title}**\n{message}"}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    else:
        data = json.dumps({"title": title, "message": message, "severity": severity}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
        if tok:
            hdrs["Authorization"] = f"Bearer {tok}"

    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
    ctx = ssl.create_default_context() if url.startswith("https://") else None
    try:
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            return {"ok": True, "preset": preset, "status": resp.status}
    except Exception as exc:
        if queue_on_failure and not override and _is_transient_error(exc):
            _ROUTED_QUEUE.enqueue(title, message, severity)
        raise


def _route_alert_routing_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_alert_routing_config(req.settings())})


def _route_alert_routing_post(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        pub = req.update_settings(lambda cur: save_alert_routing_config(cur, body))
        req.send(200, {"ok": True, "config": pub})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_alert_test_channel(req: Any) -> None:
    try:
        body = req.body(allow_empty=True)
        res = send_routed_alert(
            req.settings(),
            "Z9 Control Center Test Alert",
            "Test notification from Z9 Control Center.",
            severity="info",
            override=body if isinstance(body, dict) and body else None,
            queue_on_failure=False,
        )
        req.send(200, res)
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v38/alerts/routing",      _route_alert_routing_get,  None),
    ("POST", "/api/v38/alerts/routing",      _route_alert_routing_post, None),
    ("POST", "/api/v38/alerts/test-channel", _route_alert_test_channel, None),
]
