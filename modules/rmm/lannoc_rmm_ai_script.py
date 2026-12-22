"""The AI script assistant: drafts a script from a description, or explains one."""
from __future__ import annotations

from pathlib import Path
from typing import Any


def _strip_code_fences(text: str) -> str:
    s = str(text or "").strip()
    if s.startswith("```"):
        lines = s.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        s = "\n".join(lines).strip()
    return s


def draft_or_explain_rmm_script(
    data_dir: Path,
    settings: dict[str, Any] | None,
    prompt: str,
    os_name: str = "linux",
    mode: str = "draft",
    existing_script: str = "",
    _mock_ollama_response: str | None = None,
) -> dict[str, Any]:
    # Uses the same AI configuration as Settings -> Local AI & Copilot (provider, URL, model, key).
    # `settings` is kept for callers; the AI settings live in their own file, not settings.json.
    from lannoc_visibility import ai_complete, get_ai_config

    os_l = str(os_name or "linux").lower()
    # "darwin" contains "win": match Windows by prefix only.
    shell = "powershell" if os_l.startswith("win") else "bash"
    mode_l = "explain" if str(mode or "").lower() == "explain" else "draft"

    ai_cfg = get_ai_config(data_dir, redact=False).get("config") or {}
    enabled = bool(ai_cfg.get("enabled", False))
    model = str(ai_cfg.get("model") or "").strip()

    if mode_l == "explain":
        if not str(existing_script or "").strip():
            return {"ok": False, "error": "Enter or load a script first to explain it."}
        full_prompt = (
            f"Explain clearly in plain language (3-6 concise bullet points) what this {shell} RMM script does, "
            f"including any side effects or risks:\n\n{existing_script[:4000]}"
        )
    else:
        if not str(prompt or "").strip():
            return {"ok": False, "error": "Describe what the script should do."}
        helpers = (
            "Rmm-Log, Rmm-Alert, Rmm-CreateTicket"
            if shell == "powershell"
            else "rmm_log, rmm_alert, rmm_create_ticket"
        )
        full_prompt = (
            f"You are an expert sysadmin writing a safe, production-ready {shell} script for a {os_l} endpoint managed by LAN NOC RMM.\n"
            f"Available pre-injected helper functions: {helpers}.\n"
            f"Return ONLY the {shell} script (with brief inline comments, no markdown prose outside code).\n"
            f"Task: {prompt.strip()[:1200]}"
        )

    if _mock_ollama_response is not None:
        raw_out = _mock_ollama_response
        return {
            "ok": True,
            "mode": mode_l,
            "shell": shell,
            "model": model,
            "script": _strip_code_fences(raw_out) if mode_l == "draft" else "",
            "explanation": raw_out.strip() if mode_l == "explain" else "",
        }

    if not enabled:
        return {
            "ok": False,
            "ai_disabled": True,
            "error": "Local AI is switched off. Enable it in Settings -> Local AI & Copilot.",
        }

    res = ai_complete(data_dir, "You write and explain scripts for system administrators.", full_prompt, timeout=120)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or "AI request failed."}
    raw_out = str(res.get("reply") or "").strip()
    if not raw_out:
        return {"ok": False, "error": "The AI returned an empty response."}
    return {
        "ok": True,
        "mode": mode_l,
        "shell": shell,
        "model": res.get("model") or model,
        "script": _strip_code_fences(raw_out) if mode_l == "draft" else "",
        "explanation": raw_out if mode_l == "explain" else "",
    }


def _route_ai_script(req: Any) -> None:
    body = req.body()
    req.send_result(draft_or_explain_rmm_script(
        req.data_dir, req.settings(), str(body.get("prompt") or ""), os_name=str(body.get("os") or "linux"), mode=str(body.get("mode") or "draft"),
        existing_script=str(body.get("existing_script") or "")))


ROUTES = [
    ("POST", "/api/v63/rmm/ai-script", _route_ai_script, None),
]
