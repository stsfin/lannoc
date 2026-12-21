#!/usr/bin/env python3
"""
Cooldown-aware webhook alert dispatcher for Z9 Control Center.
Supports Discord, Slack, Pushover, Telegram, Home Assistant, and Generic HTTP JSON webhooks.
Extracted from modules/map/lannoc_services.py (zero-dependency Python 3.12 stdlib).
"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import TYPE_CHECKING, Any, Callable

from lannoc_backup import _now_iso

if TYPE_CHECKING:
    from lannoc_history import HistoryStore

ALERT_PROVIDERS = ("discord", "slack", "pushover", "telegram", "homeassistant", "generic")

ALERT_KIND_TO_FLAG: dict[str, str] = {
    "new_mac": "onNewMac",
    "critical_offline": "onCriticalOffline",
    "wan_down": "onWanDown",
    "roam": "onRoam",
    "service_down": "onServiceDown",
    "tls_expiring": "onServiceDown",
    "baseline_drift": "onBaselineDrift",
}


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
    cleaned = re.sub(r"bot[0-9A-Za-z:_-]+", "bot***", cleaned)
    cleaned = re.sub(r"(Bearer\s+)\S+", r"\1***", cleaned, flags=re.IGNORECASE)
    return cleaned


class AlertDispatcher:
    """Cooldown-aware asynchronous webhook dispatcher for Discord, Telegram, Home Assistant, and Generic HTTP."""

    def __init__(
        self,
        settings_getter: Callable[[], dict[str, Any]],
        history_store: HistoryStore | None = None,
        logger: Callable[[str], None] | None = None,
    ) -> None:
        self._settings_getter = settings_getter
        self._history = history_store
        self._logger = logger
        self._lock = threading.Lock()
        self._cooldowns: dict[tuple[str, str], float] = {}

    def _log(self, msg: str) -> None:
        if self._logger is not None:
            self._logger(msg)

    def _build_request(
        self,
        cfg: dict[str, Any],
        kind: str,
        node_id: str,
        label: str,
        title: str,
        message: str,
        ts: str,
    ) -> tuple[str, dict[str, str], dict[str, Any], tuple[str, ...]]:
        provider = str(cfg.get("provider") or "discord").strip().lower()
        if provider not in ALERT_PROVIDERS:
            raise ValueError(f"Unsupported alert provider: {provider}")

        raw_url = str(cfg.get("webhookUrl") or "").strip()
        auth_token = str(cfg.get("authToken") or "").strip()
        chat_id = str(cfg.get("telegramChatId") or "").strip()
        secrets = (raw_url, auth_token)
        headers: dict[str, str] = {
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "LanMap-Alerts/1.0",
        }

        if provider == "discord":
            if not raw_url.startswith(("http://", "https://")):
                raise ValueError("Discord webhook URL must start with http:// or https://")
            payload: dict[str, Any] = {"content": f"**{title}**\n{message}"}
            return raw_url, headers, payload, secrets

        if provider == "slack":
            if not raw_url.startswith(("http://", "https://")):
                raise ValueError("Slack webhook URL must start with http:// or https://")
            payload = {"text": f"*{title}*\n{message}"}
            return raw_url, headers, payload, secrets

        if provider == "pushover":
            app_tok = auth_token or raw_url
            user_key = chat_id
            if not app_tok or not user_key:
                raise ValueError("Pushover App Token (Auth Token) and User Key (Chat/User ID) are required")
            payload = {"token": app_tok, "user": user_key, "title": title[:250], "message": message[:1024]}
            return "https://api.pushover.net/1/messages.json", headers, payload, secrets

        if provider == "telegram":
            target_url = ""
            if raw_url.startswith(("http://", "https://")):
                target_url = raw_url
                if "api.telegram.org/bot" in target_url and not target_url.rstrip("/").endswith("/sendMessage"):
                    target_url = target_url.rstrip("/") + "/sendMessage"
            else:
                token_src = auth_token or raw_url
                if not token_src:
                    raise ValueError("Telegram bot token or webhook URL is required")
                clean_tok = token_src[3:] if token_src.startswith("bot") and ":" in token_src else token_src
                target_url = f"https://api.telegram.org/bot{clean_tok}/sendMessage"
            if not chat_id:
                raise ValueError("Telegram Chat ID is required")
            payload = {"chat_id": chat_id, "text": f"{title}\n{message}"}
            return target_url, headers, payload, secrets

        if provider == "homeassistant":
            if not raw_url.startswith(("http://", "https://")):
                raise ValueError("Home Assistant URL must start with http:// or https://")
            if auth_token:
                headers["Authorization"] = f"Bearer {auth_token}"
            payload = {"title": title, "message": message}
            return raw_url, headers, payload, secrets

        # Generic HTTP JSON webhook
        if not raw_url.startswith(("http://", "https://")):
            raise ValueError("Webhook URL must start with http:// or https://")
        if auth_token:
            headers["Authorization"] = f"Bearer {auth_token}"
        payload = {
            "source": "lanmap",
            "event": kind,
            "nodeId": node_id,
            "label": label,
            "title": title,
            "message": message,
            "ts": ts,
        }
        return raw_url, headers, payload, secrets

    def _deliver(
        self,
        cfg: dict[str, Any],
        kind: str,
        node_id: str,
        label: str,
        title: str,
        message: str,
        ts: str,
    ) -> tuple[bool, str]:
        secrets: tuple[str, ...] = (
            str(cfg.get("webhookUrl") or "").strip(),
            str(cfg.get("authToken") or "").strip(),
        )
        try:
            url, headers, payload, secrets = self._build_request(cfg, kind, node_id, label, title, message, ts)
            parsed = urllib.parse.urlsplit(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise ValueError("Invalid webhook URL")

            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=6.0) as resp:
                status = getattr(resp, "status", 200)
                provider = str(cfg.get("provider") or "generic").strip().lower()
                return True, f"Sent via {provider} (HTTP {status})"
        except urllib.error.HTTPError as err:
            err_body = ""
            try:
                err_body = err.read(200).decode("utf-8", errors="replace").strip()
            except Exception:
                pass
            detail = f"Webhook HTTP {err.code}" + (f": {err_body}" if err_body else "")
            return False, sanitize_alert_error(detail, secrets)
        except Exception as exc:
            return False, sanitize_alert_error(str(exc), secrets)

    def _dispatch_worker(
        self,
        cfg: dict[str, Any],
        kind: str,
        node_id: str,
        label: str,
        detail: str,
        ts: str,
    ) -> None:
        title = f"[LanMap] {kind.replace('_', ' ').title()}: {label}"
        ok, info = self._deliver(cfg, kind, node_id, label, title, detail or label, ts)
        provider = str(cfg.get("provider") or "discord")
        if self._history is not None:
            try:
                self._history.record_alert({
                    "ts": ts,
                    "kind": kind,
                    "nodeId": node_id,
                    "label": label,
                    "title": title,
                    "message": detail or label,
                    "provider": provider,
                    "ok": ok,
                    "info": info,
                })
            except Exception:
                pass
        if ok:
            self._log(f"Alert sent ({provider}, {kind}, {label}): {info}")
        else:
            self._log(f"Alert delivery failed ({provider}, {kind}, {label}): {info}")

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

        key = (kind, str(node_id or label or ""))
        now_mono = time.monotonic()
        with self._lock:
            last = self._cooldowns.get(key)
            if last is not None and (now_mono - last) < cooldown_sec:
                return False
            self._cooldowns[key] = now_mono

        ts_val = ts or _now_iso()
        threading.Thread(
            target=self._dispatch_worker,
            args=(dict(cfg), kind, str(node_id or ""), str(label or ""), str(detail or ""), ts_val),
            daemon=True,
        ).start()
        return True

    def send_test_alert(self, cfg_override: dict[str, Any] | None = None) -> tuple[bool, str]:
        base = dict(self._settings_getter() or {})
        if isinstance(cfg_override, dict):
            if "provider" in cfg_override:
                base["provider"] = str(cfg_override["provider"] or "discord").strip().lower()
            if "telegramChatId" in cfg_override:
                base["telegramChatId"] = str(cfg_override["telegramChatId"] or "").strip()
            if cfg_override.get("clearWebhookUrl") is True:
                base["webhookUrl"] = ""
            elif (
                "webhookUrl" in cfg_override
                and cfg_override["webhookUrl"] is not None
                and str(cfg_override["webhookUrl"]).strip() != ""
            ):
                base["webhookUrl"] = str(cfg_override["webhookUrl"]).strip()
            if cfg_override.get("clearAuthToken") is True:
                base["authToken"] = ""
            elif (
                "authToken" in cfg_override
                and cfg_override["authToken"] is not None
                and str(cfg_override["authToken"]).strip() != ""
            ):
                base["authToken"] = str(cfg_override["authToken"]).strip()

        now_iso = _now_iso()
        ok, info = self._deliver(
            base,
            "test",
            "test",
            "LanMap Test",
            "[LanMap] Test Alert",
            f"Test notification from LAN Map at {now_iso}.",
            now_iso,
        )
        if ok:
            self._log(f"Test alert succeeded: {info}")
        else:
            self._log(f"Test alert failed: {info}")
        return ok, info
