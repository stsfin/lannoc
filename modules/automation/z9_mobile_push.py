"""Mobile push through ntfy and Gotify: the settings, the test message, and sending, also to the phones and browsers of people
(alerts come from z9_alert_followup.py)."""
from __future__ import annotations

import json
import secrets
import threading
import urllib.parse
import urllib.request
from email.header import Header
from collections.abc import Callable
from pathlib import Path
from typing import Any

from z9_common import KeyedError, build_base_url, open_url, read_json as _read_json, secret_for, write_json as _write_json

_LOCK = threading.Lock()


def _push_path(data_dir: Path) -> Path:
    return data_dir / "mobile_push_v60.json"


def get_mobile_push_config(data_dir: Path, redact: bool = True) -> dict[str, Any]:
    cfg = _read_json(_push_path(data_dir), {"ntfy_url": "", "ntfy_topic": "", "ntfy_token": "", "gotify_url": "", "gotify_token": ""})
    if not isinstance(cfg, dict):
        cfg = {}
    out = {
        "ntfy_url": str(cfg.get("ntfy_url") or "https://ntfy.sh"),
        "ntfy_topic": str(cfg.get("ntfy_topic") or ""),
        "ntfy_has_token": bool(cfg.get("ntfy_token")),
        "gotify_url": str(cfg.get("gotify_url") or ""),
        "gotify_has_token": bool(cfg.get("gotify_token")),
    }
    if not redact:
        out["ntfy_token"] = str(cfg.get("ntfy_token") or "")
        out["gotify_token"] = str(cfg.get("gotify_token") or "")
    return out


def save_mobile_push_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        old = get_mobile_push_config(data_dir, redact=False)
        cur = dict(old)
        for k in ("ntfy_url", "ntfy_topic", "gotify_url"):
            if k in payload:
                cur[k] = str(payload[k] or "").strip()
        for name in ("ntfy", "gotify"):
            url, tk = cur[f"{name}_url"], f"{name}_token"
            if url and not build_base_url(url, "")[0]:
                raise KeyedError("cbErrUrl", "Enter the server address first, starting with http:// or https://.")
            if tk in payload and str(payload[tk] or "") != "__KEEP__":
                cur[tk] = str(payload[tk] or "").strip()
            elif url:  # the saved token goes only to the server it was entered for
                cur[tk] = secret_for("", old[tk], url, old[f"{name}_url"] or url)
        _write_json(_push_path(data_dir), cur)
    return {"ok": True, "config": get_mobile_push_config(data_dir, redact=True)}


def has_push_server(data_dir: Path) -> bool:
    """True when an ntfy topic, or a Gotify server with its token, is saved."""
    cfg = get_mobile_push_config(data_dir, redact=False)
    return bool(cfg["ntfy_topic"] or (cfg["gotify_url"] and cfg["gotify_token"]))


def send_to_people(data_dir: Path, title: str, message: str, priority: int, listens: Callable[[str], bool], url: str = "/mobile") -> tuple[list[str], list[str]]:
    """To the browsers and phones of everybody who listens: what was sent, and what went wrong. url: the page that a click on it opens."""
    sent, errors = [], []
    try:
        from z9_webpush import owners, send_webpush
        if any(listens(p) for p in owners(data_dir)):
            wp = send_webpush(data_dir, {"title": title[:120], "body": message[:300], "url": url, "tag": f"z9-alert-{secrets.token_hex(4)}"},
                              only=lambda sub: listens(str(sub.get("actor") or "")))
            if wp.get("sent"):
                sent.append(f"webpush({wp['sent']})")
            errors.extend(f"webpush: {e}" for e in wp.get("errors") or [])
    except Exception as exc:
        errors.append(f"webpush: {exc}")
    try:
        from z9_android_companion import alert_owners, publish_companion_event
        if any(listens(p) for p in alert_owners(data_dir)):
            n = publish_companion_event(data_dir, "alert", {"title": title[:120], "body": message[:300],
                                                            "severity": "critical" if int(priority) >= 5 else "info"}, listens)["delivered"]
            (sent if n else errors).append(f"android({n})" if n else "android: no paired phone is connected")
    except Exception as exc:
        errors.append(f"android: {exc}")
    return sent, errors


def send_mobile_push(data_dir: Path, title: str, message: str, priority: int = 4, *, shared: bool = True,
                     listens: Callable[[str], bool] | None = None) -> dict[str, Any]:
    """shared: to ntfy and Gotify. listens: also to the phones and browsers of the people it says yes to."""
    cfg = get_mobile_push_config(data_dir, redact=False) if shared else {}
    sent = []
    errors = []
    if cfg.get("ntfy_topic"):
        try:
            url = f"{cfg['ntfy_url'].rstrip('/')}/{urllib.parse.quote(cfg['ntfy_topic'])}"
            # Headers are Latin-1 only: ntfy reads RFC 2047 for the rest.
            hdrs = {"Title": Header(title[:120], "utf-8").encode(maxlinelen=0) if not title.isascii() else title[:120], "Priority": str(max(1, min(5, int(priority))))}
            if cfg.get("ntfy_token"):
                hdrs["Authorization"] = f"Bearer {cfg['ntfy_token']}"
            req = urllib.request.Request(url, data=message.encode("utf-8"), headers=hdrs, method="POST")
            with open_url(req, timeout=8.0):
                sent.append("ntfy")
        except Exception as exc:
            errors.append(f"ntfy: {exc}")
    if cfg.get("gotify_url") and cfg.get("gotify_token"):
        try:
            url = f"{cfg['gotify_url'].rstrip('/')}/message"
            body = json.dumps({"title": title, "message": message, "priority": int(priority)}).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "X-Gotify-Key": cfg["gotify_token"]}, method="POST")
            with open_url(req, timeout=8.0):
                sent.append("gotify")
        except Exception as exc:
            errors.append(f"gotify: {exc}")
    if listens:
        there, wrong = send_to_people(data_dir, title, message, priority, listens)
        sent += there
        errors += wrong
    if not sent and not errors:
        return {"ok": False, "error": "Configure an ntfy topic or Gotify server first.", "error_key": "pushErrSetup"}
    if not sent:
        detail = "; ".join(errors)
        return {"ok": False, "sent": sent, "errors": errors, "error": f"The notification could not be sent: {detail}", "error_key": "pushErrSend", "error_params": {"detail": detail}}
    return {"ok": True, "sent": sent, "errors": errors}


def _route_config(req: Any) -> None:
    cfg = get_mobile_push_config(req.data_dir, redact=True)
    if not req.is_admin():  # on ntfy.sh whoever knows the topic reads the messages
        cfg["ntfy_topic"] = ""
    req.send(200, {"ok": True, "config": cfg})


def _route_config_save(req: Any) -> None:
    req.send_result(save_mobile_push_config(req.data_dir, req.body()))


def _route_test(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send_result(send_mobile_push(req.data_dir, str(body.get("title") or "Z9 Control Center"), str(body.get("message") or "Test message")))


ROUTES = [
    ("GET", "/api/v60/mobile-push/config", _route_config, None),
    ("POST", "/api/v60/mobile-push/config", _route_config_save, None),
    ("POST", "/api/v60/mobile-push/test",   _route_test, None),
]
