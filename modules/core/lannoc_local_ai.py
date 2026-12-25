"""The local AI model: one way to ask it, for the chat, the flows, the reports, the script help and NetBrain.

ask_model() and model_names() take the settings (provider, baseUrl, model, apiKey) as they are saved. What goes wrong comes
back as a KeyedError with the server's own reason."""
from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from lannoc_common import KeyedError, open_url, service_refused


def full_address(url: Any) -> str:
    """The server's address with http:// in front when it was left out. Anything but a web address is refused."""
    s = str(url or "").strip()
    s = (s if "://" in s else f"http://{s}").rstrip("/")
    try:
        u = urllib.parse.urlsplit(s)
        good = u.scheme.lower() in ("http", "https") and bool(u.hostname) and (u.port or 1) > 0
    except ValueError:
        good = False
    if not good:
        raise KeyedError("cbErrUrl", "Enter the server address first, starting with http:// or https://.")
    return s


def _pages(cfg: dict[str, Any]) -> tuple[bool, str, str]:
    """(speaks OpenAI, address of the chat, address of the model list). An address that ends in /v1 speaks OpenAI, also on Ollama."""
    given = full_address(cfg.get("baseUrl"))
    base = given.removesuffix("/chat/completions")
    if base == given and not base.endswith("/v1"):
        if str(cfg.get("provider") or "ollama").strip().lower() != "openai":
            return False, f"{base}/api/chat", f"{base}/api/tags"
        base += "/v1"
    return True, f"{base}/chat/completions", f"{base}/models"


def _why(raw: bytes) -> str:
    """The reason in an error answer: Ollama sends {"error": "..."}, OpenAI {"error": {"message": "..."}}."""
    text = raw.decode("utf-8", errors="replace")
    try:
        err = json.loads(text).get("error")
        return str((err.get("message") if isinstance(err, dict) else err) or text)
    except (ValueError, AttributeError):
        return text


def _ask(url: str, key: str, timeout: float, body: dict[str, Any] | None = None) -> dict[str, Any]:
    from lannoc_automation import require_secret  # the secret stores, by the rules in Settings
    headers = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "Z9-Control-Center"}
    secret = require_secret(key).strip()
    if secret:
        headers["Authorization"] = f"Bearer {secret}"
    host = urllib.parse.urlsplit(url).netloc.rsplit("@", 1)[-1]
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8") if body is not None else None, headers=headers)
    try:
        with open_url(req, timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        raise service_refused(host, exc.code, _why(exc.read())) from exc
    except (OSError, http.client.HTTPException) as exc:  # it stopped in the middle of the answer
        raise KeyedError("v60WrFailed", f"{host} did not answer: {exc}", {"vendor": host, "detail": str(exc)}) from exc
    try:
        data = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise KeyedError("errNotThisService", "Something answers at this address, but not as an AI server does. Check the address and the port.", {"service": "Ollama / OpenAI"})
    return data


def ask_model(cfg: dict[str, Any], messages: list[dict[str, str]], timeout: float = 180, json_only: bool = False) -> str:
    """The model's answer to a conversation ([{"role", "content"}]). json_only: it may answer with JSON only."""
    openai, url, _ = _pages(cfg)
    body: dict[str, Any] = {"model": str(cfg.get("model") or "llama3.2").strip(), "messages": messages}
    if openai:
        body.update({"temperature": 0.2}, **({"response_format": {"type": "json_object"}} if json_only else {}))
    else:
        body.update({"stream": False, "think": False}, **({"format": "json"} if json_only else {}))
    key = str(cfg.get("apiKey") or "")
    try:
        data = _ask(url, key, timeout, body)
    except KeyedError as exc:
        if openai or exc.params.get("status") != 400:
            raise
        body.pop("think")  # some models do not know the setting, and Ollama then refuses the question
        data = _ask(url, key, timeout, body)
    choices = data.get("choices")
    said = (choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else {}).get("message") if openai else data.get("message")
    answer = str((said.get("content") if isinstance(said, dict) else "") or "").strip()
    if not answer:
        raise KeyedError("v64AiEmpty", "The AI gave an empty answer.")
    return answer


def model_names(cfg: dict[str, Any], timeout: float = 8) -> list[str]:
    openai, _, url = _pages(cfg)
    found = _ask(url, str(cfg.get("apiKey") or ""), timeout).get("data" if openai else "models")
    return [str(m.get("id" if openai else "name")) for m in (found if isinstance(found, list) else []) if isinstance(m, dict) and m.get("id" if openai else "name")]
