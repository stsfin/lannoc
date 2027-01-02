#!/usr/bin/env python3
"""
Webhook alerts of Z9 Control Center: Discord, Slack, Pushover, Telegram, Home Assistant and generic JSON.

An alert repeats at most once per cooldown, and one that stands (an unknown device, a certificate, a drift) once a day. When
the service does not answer, the alert is tried again for some hours, and at once when the internet is back.
"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from z9_backup import _atomic_write_json, _now_iso
from z9_common import KeyedError, open_url, read_json, secret_for, service_refused

if TYPE_CHECKING:
    from z9_history import HistoryStore

ALERT_PROVIDERS = ("discord", "slack", "pushover", "telegram", "homeassistant", "generic")

ALERT_KIND_TO_FLAG: dict[str, str] = {
    "new_mac": "onNewMac",
    "critical_offline": "onCriticalOffline",
    "wan_down": "onWanDown",
    "wan_restored": "onWanDown",
    "roam": "onRoam",
    "service_down": "onServiceDown",
    "service_up": "onServiceDown",
    "tls_expiring": "onServiceDown",
    "baseline_drift": "onBaselineDrift",
    "golden_template_drift": "onBaselineDrift",
    "config_compliance_drift": "onBaselineDrift",
    "rogue_dhcp": "onNewMac",
}

# Every scan reports these for as long as they stand: once a day is enough, or when a drift changes.
STANDING_KINDS = frozenset({"new_mac", "tls_expiring", "acme_renew_failed", "baseline_drift", "golden_template_drift", "config_compliance_drift", "rogue_dhcp", "known_bad_address"})
STANDING_SEC = 86400
# When the service does not answer, for example because the internet is down.
RETRY_AFTER_SEC = (30, 120, 600, 1800, 3600, 3600, 3600, 3600)


def mask_webhook_url(url: str) -> str:
    """Mask secret tokens in webhook URLs while preserving host and safe prefix."""
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        parsed = urllib.parse.urlsplit(raw)
        if parsed.scheme and parsed.netloc:
            parts = [seg for seg in parsed.path.split("/") if seg]
            if len(parts) >= 2:
                safe: list[str] = []
                max_seg = 2 if parts[0].lower() == "api" else 1
                for seg in parts[:max_seg]:
                    if seg.lower().startswith("bot") and ":" in seg:
                        break
                    safe.append(seg)
                prefix = "/" + "/".join(safe) if safe else ""
                return f"{parsed.scheme}://{parsed.netloc}{prefix}/•••"
            return f"{parsed.scheme}://{parsed.netloc}/•••"
    except Exception:
        pass
    return "•••"


def sanitize_alert_error(text: str, secrets: tuple[str, ...] = ()) -> str:
    """Strip webhook URLs, bot tokens, and bearer tokens from logs and error strings."""
    cleaned = str(text or "")
    for secret in secrets:
        if secret and len(secret) >= 4:
            cleaned = cleaned.replace(secret, mask_webhook_url(secret) if "://" in secret else "***")
    cleaned = re.sub(r"bot\d+:[\w-]+", "bot***", cleaned)
    cleaned = re.sub(r"(Bearer\s+)\S+", r"\1***", cleaned, flags=re.IGNORECASE)
    return cleaned


def token_for(cfg: dict[str, Any], typed: Any, old: dict[str, Any]) -> str:
    """The token to send with cfg: the typed one, or the saved one if it still goes where it was saved for."""
    def where(c: dict[str, Any]) -> str:
        fixed = c.get("provider") in ("telegram", "pushover")  # their token only fits their own service
        return f"https://{c['provider']}.invalid" if fixed else str(c.get("webhookUrl") or "")
    try:
        return secret_for(typed, old.get("authToken"), where(cfg), where(old))
    except KeyedError:
        return ""


def alert_subject(kind: str, node_id: str, label: str, detail: str) -> str:
    """What an alert is about, for the pause between two of the same: two services of one device are two subjects."""
    if kind in ("service_down", "service_up", "tls_expiring"):
        return f"{node_id or label}|{detail.split(' expires in ')[0]}"
    return str(node_id or label or "")


def due_on_disk(due: float) -> float:
    """When a waiting alert is due, as the time of day: the clock that the retries use starts again with the computer."""
    return round(time.time() + max(0.0, due - time.monotonic()), 3)


def due_again(due_at: Any) -> float:
    """The other way round. Never later than the longest pause, also when the clock of the computer was changed."""
    return time.monotonic() + min(max(0.0, float(due_at) - time.time()), max(RETRY_AFTER_SEC))


class AlertDispatcher:
    """Sends alerts in the background, not more often than the cooldown, and again later when the service did not answer."""

    def __init__(
        self,
        settings_getter: Callable[[], dict[str, Any]],
        history_store: HistoryStore | None = None,
        logger: Callable[[str], None] | None = None,
        queue_path: Path | None = None,
    ) -> None:
        self._settings_getter = settings_getter
        self._history = history_store
        self._logger = logger
        self._lock = threading.Lock()
        # (kind, subject) -> (when, the text, whether it went out)
        self._last: dict[tuple[str, str], tuple[float, str, bool]] = {}
        self._waiting: list[dict[str, Any]] = []  # alerts to try again
        self._asked_now = 0  # how often retry_now() was called
        self._wake = threading.Condition(self._lock)
        self._retry_thread: threading.Thread | None = None
        if queue_path is not None:
            self._queue_path: Path | None = Path(queue_path)
        elif history_store is not None and getattr(history_store, "history_path", None) is not None:
            self._queue_path = Path(history_store.history_path).parent / "alerts_retry_queue.json"
        else:
            self._queue_path = None
        self._load_queue()  # resume() starts them, once the settings are loaded

    def _save_queue_locked(self) -> None:
        if self._queue_path is None:
            return
        payload = []
        for item in self._waiting[-50:]:
            key = item.get("key")
            payload.append({
                "kind": str(item.get("kind") or ""),
                "nodeId": str(item.get("nodeId") or ""),
                "label": str(item.get("label") or ""),
                "ts": str(item.get("ts") or ""),
                "tries": int(item.get("tries") or 0),
                "title": str(item.get("title") or ""),
                "message": str(item.get("message") or ""),
                "key": list(key) if isinstance(key, (tuple, list)) else [str(item.get("kind") or ""), str(item.get("nodeId") or "")],
                **({"id": item["id"]} if item.get("id") else {}),
                "dueAt": due_on_disk(item["due"]),
            })
        try:
            _atomic_write_json(self._queue_path, payload)
        except OSError:
            pass

    def _load_queue(self) -> None:
        if self._queue_path is None or not self._queue_path.is_file():
            return
        raw = read_json(self._queue_path, [], list)
        for entry in raw[-50:]:
            try:
                kind, tries, key = str(entry["kind"]), int(entry["tries"]), entry["key"]
                if tries > len(RETRY_AFTER_SEC):
                    continue
                item = {**{k: str(entry.get(k) or "") for k in ("nodeId", "label", "title", "message")}, "kind": kind, "tries": tries,
                        "ts": str(entry.get("ts") or _now_iso()), "key": (str(key[0]), str(key[1])), "due": due_again(entry["dueAt"])}
            except (KeyError, IndexError, TypeError, ValueError, OverflowError):
                continue  # one damaged entry must not stop the server or the others
            if entry.get("id"):
                item["id"] = entry["id"]
            self._waiting.append(item)

    def resume(self) -> None:
        """Goes on with the alerts that were waiting when the server stopped. Call it once the alert settings are loaded: before
        that the alerts count as switched off, and a waiting one would be dropped."""
        with self._lock:
            if self._waiting:
                self._ensure_retry_thread_locked()

    def _ensure_retry_thread_locked(self) -> None:
        if self._retry_thread is None or not self._retry_thread.is_alive():
            self._retry_thread = threading.Thread(target=self._retry_loop, daemon=True, name="alert-retry")
            self._retry_thread.start()

    def _log(self, msg: str) -> None:
        if self._logger is not None:
            self._logger(msg)

    @staticmethod
    def _build_request(cfg: dict[str, Any], kind: str, node_id: str, label: str, title: str, message: str, ts: str) -> tuple[str, dict[str, str], dict[str, Any]]:
        provider = str(cfg.get("provider") or "discord").strip().lower()
        raw_url = str(cfg.get("webhookUrl") or "").strip()
        auth_token = str(cfg.get("authToken") or "").strip()
        chat_id = str(cfg.get("telegramChatId") or "").strip()
        is_url = raw_url.startswith(("http://", "https://")) and bool(urllib.parse.urlsplit(raw_url).netloc)
        headers: dict[str, str] = {"Content-Type": "application/json; charset=utf-8", "User-Agent": "Z9ControlCenter-Alerts/1.0"}

        if provider == "pushover":
            app_tok = auth_token or ("" if is_url else raw_url)
            if not app_tok or not chat_id:
                raise KeyedError("alErrPushover", "Enter the Pushover app token and the user key.")
            return ("https://api.pushover.net/1/messages.json", headers,
                    {"token": app_tok, "user": chat_id, "title": title[:250], "message": message[:1024]})

        if provider == "telegram":
            own_url = is_url and (not auth_token or "/bot" in raw_url)  # with a token, an address left from another service is ignored
            token = auth_token or ("" if is_url else raw_url)
            if own_url:
                url = raw_url
                if "api.telegram.org/bot" in url and not url.rstrip("/").endswith("/sendMessage"):
                    url = url.rstrip("/") + "/sendMessage"
            elif token:
                url = f"https://api.telegram.org/bot{token[3:] if token.startswith('bot') and ':' in token else token}/sendMessage"
            else:
                raise KeyedError("alErrTelegram", "Enter the Telegram bot token.")
            if not chat_id:
                raise KeyedError("alErrChat", "Enter the Telegram chat ID.")
            return url, headers, {"chat_id": chat_id, "text": f"{title}\n{message}"[:4096]}

        if not is_url:
            raise KeyedError("alErrUrl", "Enter a webhook address that starts with http:// or https://.")
        if provider == "discord":  # device names must not ping @everyone
            return raw_url, headers, {"content": f"**{title}**\n{message}"[:2000], "allowed_mentions": {"parse": []}}
        if provider == "slack":
            text = f"*{title}*\n{message}"[:3000].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            return raw_url, headers, {"text": text}
        if auth_token:
            headers["Authorization"] = f"Bearer {auth_token}"
        if provider == "homeassistant":
            return raw_url, headers, {"title": title, "message": message}
        return raw_url, headers, {"source": "lanmap", "event": kind, "nodeId": node_id, "label": label, "title": title, "message": message, "ts": ts}

    def _deliver(self, cfg: dict[str, Any], kind: str, node_id: str, label: str, title: str, message: str, ts: str) -> dict[str, Any]:
        """Sends one alert now. {"ok": True, "detail"} or the refusal, with "again" when a later try may work."""
        secrets = tuple(str(cfg.get(k) or "").strip() for k in ("webhookUrl", "authToken"))
        again = False
        try:
            url, headers, payload = self._build_request(cfg, kind, node_id, label, title, message, ts)
            req = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers=headers, method="POST")
            try:
                with open_url(req, 6.0) as resp:
                    return {"ok": True, "detail": f"Sent via {cfg.get('provider') or 'discord'} (HTTP {getattr(resp, 'status', 200)})"}
            except urllib.error.HTTPError as err:
                again = err.code == 429 or err.code >= 500
                raise service_refused(urllib.parse.urlsplit(url).hostname or "Webhook", err.code, err.read(200).decode("utf-8", errors="replace").strip() or err.reason) from None
        except KeyedError as exc:
            again = again or exc.key == "commonWrFailed"
            res = exc.refusal()
        except Exception as exc:
            res = {"ok": False, "error": str(exc) or type(exc).__name__}
        res["error"] = sanitize_alert_error(res["error"], secrets)
        res["error_params"] = {k: sanitize_alert_error(v, secrets) if isinstance(v, str) else v for k, v in (res.get("error_params") or {}).items()}
        return {**res, "again": again}

    def _record(self, item: dict[str, Any], res: dict[str, Any], provider: str) -> None:
        """The alert in the history: once, with the outcome of the last try."""
        out = {"provider": provider, "ok": res["ok"], "info": res.get("detail") or res.get("error") or "",
               "infoKey": res.get("error_key") or "", "infoParams": res.get("error_params") or {}}
        if self._history is None:
            return
        try:
            if item.get("id"):
                self._history.update_alert(item["id"], out)
            else:
                item["id"] = self._history.record_alert({**{k: item[k] for k in ("ts", "kind", "nodeId", "label", "title", "message")}, **out})
        except Exception:
            pass

    def _try(self, item: dict[str, Any]) -> dict[str, Any]:
        cfg = dict(self._settings_getter() or {})
        provider = str(cfg.get("provider") or "discord")
        lang = str(cfg.get("lang") or "").strip().lower() or "en"
        from z9_page_text import fmt_text
        late = ("\n" + fmt_text(lang, "repAlertSentLate", "(Sent late: this happened at {ts}.)", ts=item["ts"])) if item["tries"] else ""
        message = item["message"] + late
        res = self._deliver(cfg, item["kind"], item["nodeId"], item["label"], item["title"], message, item["ts"])
        item["tries"] += 1
        self._record(item, res, provider)
        self._log(f"Alert {'sent' if res['ok'] else 'delivery failed'} ({provider}, {item['kind']}, {item['label']}): {res.get('detail') or res.get('error')}")
        return res

    def _send(self, item: dict[str, Any]) -> None:
        res = self._try(item)
        if res["ok"]:
            return
        self._mark(item, False)
        with self._lock:
            if res["again"]:
                self._waiting = [*self._waiting, {**item, "due": time.monotonic() + RETRY_AFTER_SEC[0]}][-50:]
                self._save_queue_locked()
                self._ensure_retry_thread_locked()
                self._wake.notify_all()

    def _mark(self, item: dict[str, Any], went_out: bool) -> None:
        with self._lock:
            when, text, _ = self._last.get(item["key"], (time.monotonic(), item["message"], False))
            self._last[item["key"]] = (when, text, went_out)

    def _retry_loop(self) -> None:
        while True:
            with self._lock:
                if not self._waiting:
                    self._retry_thread = None
                    return
                item = min(self._waiting, key=lambda x: x["due"])
                pause = item["due"] - time.monotonic()
                if pause > 0:
                    self._wake.wait(pause)
                    continue
                asked = self._asked_now
            # It stays in the queue and in the file while it is sent: a server that stops meanwhile sends it after the start.
            res = self._try(item) if (self._settings_getter() or {}).get("enabled") else {"ok": False}
            if res["ok"]:
                self._mark(item, True)
            with self._lock:
                if res.get("again") and item["tries"] <= len(RETRY_AFTER_SEC):
                    # Asked to hurry while this try was on its way: the next one follows at once.
                    item["due"] = time.monotonic() + (0 if self._asked_now != asked else RETRY_AFTER_SEC[item["tries"] - 1])
                else:
                    self._waiting = [x for x in self._waiting if x is not item]
                self._save_queue_locked()

    def retry_now(self) -> None:
        """The internet is back: try the waiting alerts at once."""
        with self._lock:
            self._asked_now += 1
            for item in self._waiting:
                item["due"] = 0.0
            self._save_queue_locked()
            if self._waiting:
                self._ensure_retry_thread_locked()
            self._wake.notify_all()

    @staticmethod
    def _item(kind: str, node_id: Any, label: Any, detail: Any, ts: str | None, lang: str = "en") -> dict[str, Any]:
        from z9_page_text import fmt_text
        label = str(label or "")
        kind_key = {
            "critical_offline": "repAlertCritOff",
            "wan_down": "repAlertWanDown",
            "wan_restored": "repAlertWanUp",
            "service_down": "repAlertSvcDown",
            "service_up": "repAlertSvcUp",
            "new_mac": "repAlertNewMac",
            "tls_expiring": "repAlertTlsExp",
            "baseline_drift": "repAlertDrift",
            "license_ending": "repAlertLicEnd",
            "license_over": "repAlertLicOver",
            "digest": "repAlertDigest",
        }.get(kind, "")
        kind_lbl = fmt_text(lang, kind_key, kind.replace("_", " ").capitalize()) if kind_key else kind.replace("_", " ").capitalize()
        return {"kind": kind, "nodeId": str(node_id or ""), "label": label, "ts": ts or _now_iso(), "tries": 0,
                "title": f"[Z9] {kind_lbl}: {label}", "message": str(detail or "") or label}

    def notify(self, kind: str, node_id: str, label: str, detail: str = "", ts: str | None = None) -> bool:
        cfg = self._settings_getter()
        if not isinstance(cfg, dict) or not cfg.get("enabled"):
            return False
        flag = ALERT_KIND_TO_FLAG.get(kind)
        if flag and not cfg.get(flag):
            return False

        try:
            cooldown_sec = max(0, int(cfg.get("cooldownMinutes", 15))) * 60
        except (TypeError, ValueError):
            cooldown_sec = 900

        item = self._item(kind, node_id, label, detail, ts, lang=str(cfg.get("lang") or "en"))
        key = item["key"] = (kind, alert_subject(kind, item["nodeId"], item["label"], str(detail or "")))
        now_mono = time.monotonic()
        with self._lock:
            if any(x["key"] == key for x in self._waiting):  # the first one goes out as soon as the service answers
                return False
            last = self._last.get(key)
            if last is not None:
                when, text, went_out = last
                gap = cooldown_sec
                if kind in STANDING_KINDS and went_out and not (kind == "baseline_drift" and text != item["message"]):
                    gap = max(gap, STANDING_SEC)
                if now_mono - when < gap:
                    return False
            self._last[key] = (now_mono, item["message"], True)
        threading.Thread(target=self._send, args=(item,), daemon=True).start()
        return True

    def send_now(self, kind: str, label: str, detail: str, lang: str = "en") -> dict[str, Any]:
        """One message somebody asked for: sent at once with the saved settings, without a cooldown or a second try."""
        return self._try(self._item(kind, kind, label, detail, None, lang=lang))

    def send_test_alert(self, cfg_override: dict[str, Any] | None = None, lang: str = "") -> dict[str, Any]:
        """A test with what is typed in the card. What was left empty comes from the saved settings."""
        from z9_page_text import fmt_text
        saved = dict(self._settings_getter() or {})
        base, typed = dict(saved), cfg_override if isinstance(cfg_override, dict) else {}
        if "provider" in typed:
            base["provider"] = str(typed["provider"] or "discord").strip().lower()
        if "telegramChatId" in typed:
            base["telegramChatId"] = str(typed["telegramChatId"] or "").strip()
        if typed.get("clearWebhookUrl") is True:
            base["webhookUrl"] = ""
        elif str(typed.get("webhookUrl") or "").strip():
            base["webhookUrl"] = str(typed["webhookUrl"]).strip()
        base["authToken"] = "" if typed.get("clearAuthToken") is True else token_for(base, typed.get("authToken"), saved)

        now_iso = _now_iso()
        eff_lang = str(lang or base.get("lang") or "en")
        title = fmt_text(eff_lang, "repAlertTestTitle", "[Z9] Test alert")
        body = fmt_text(eff_lang, "repAlertTestBody", "Test notification from Z9 Control Center at {ts}.", ts=now_iso)
        res = self._deliver(base, "test", "test", "Z9 Test", title, body, now_iso)
        self._log(f"Test alert {'succeeded' if res['ok'] else 'failed'}: {res.get('detail') or res.get('error')}")
        res.pop("again", None)
        return res
