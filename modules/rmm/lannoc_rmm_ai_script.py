"""The AI script assistant: drafts a script from a description, or explains one.

It uses the AI set up in Settings (Local AI & Copilot). Nothing is run: the draft goes into the script box for a person to
read. Only a role that may run scripts can use it.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from lannoc_rmm_endpoint_tools import allowed


_MAX_SCRIPT = 16000


def _strip_code_fences(text: str) -> str:
    """Only the script: small models write sentences around it, which would run as commands."""
    s = str(text or "").strip()
    blocks = re.findall(r"^```[^\n`]*\n(.*?)\n?^```[ \t]*$", s, re.S | re.M)
    if blocks:
        return max(blocks, key=len).strip()
    if s.startswith("```"):
        lines = s.splitlines()[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        s = "\n".join(lines).strip()
    return s


def _refuse(key: str, error: str, **more: Any) -> dict[str, Any]:
    return {"ok": False, "error_key": key, "error": error, **more}


def draft_or_explain_rmm_script(data_dir: Path, prompt: str, os_name: str = "linux", mode: str = "draft", existing_script: str = "",
                                ui_lang: str = "en") -> dict[str, Any]:
    import lannoc_visibility as ai
    os_l = str(os_name or "linux").lower()
    shell = "powershell" if os_l.startswith("win") else "bash"  # "darwin" contains "win": by its start only
    explain = str(mode or "").lower() == "explain"
    task, script = str(prompt or "").strip(), str(existing_script or "").strip()
    if explain and not script:
        return _refuse("v64AiNeedScript", "Enter or load a script first")
    if not explain and not task:
        return _refuse("v64AiNeedPrompt", "Describe what the script should do.")
    if not (ai.get_ai_config(data_dir, redact=False).get("config") or {}).get("enabled"):
        return _refuse("v64AiOff", "Local AI is switched off. Turn it on in Settings.", ai_disabled=True)
    if explain:
        ask = (f"Explain clearly in plain language (3-6 concise bullet points) what this {shell} RMM script does, "
               f"including any side effects or risks:\n\n{script[:_MAX_SCRIPT]}")
        if len(script) > _MAX_SCRIPT:
            ask += "\n\n[The script goes on. You see only the beginning: say so in your answer.]"
    else:
        helpers = "Rmm-Log, Rmm-Alert, Rmm-CreateTicket" if shell == "powershell" else "rmm_log, rmm_alert, rmm_create_ticket"
        ask = (f"You are an expert sysadmin writing a safe, production-ready {shell} script for a {os_l} endpoint managed by Z9 Control Center.\n"
               f"Available pre-injected helper functions: {helpers}.\n"
               f"Return ONLY the {shell} script (with brief inline comments, no markdown prose outside code).\n"
               f"Task: {task[:1200]}")
    res = ai.ai_complete(data_dir, "You write and explain scripts for system administrators.", ask, ui_lang=ui_lang, timeout=120)
    if not res.get("ok"):
        detail = str(res.get("error") or "")
        return _refuse("v64AiFailed", detail or "The AI did not answer.", error_params={"detail": detail})
    reply = str(res.get("reply") or "").strip()
    if not reply:
        return _refuse("v64AiEmpty", "The AI gave an empty answer.")
    return {"ok": True, "mode": "explain" if explain else "draft", "shell": shell, "model": res.get("model") or "",
            "script": "" if explain else _strip_code_fences(reply), "explanation": reply if explain else ""}


def _route_ai_script(req: Any) -> None:
    body = req.body()
    if allowed(req, "rmm_scripting"):
        req.send_result(draft_or_explain_rmm_script(
            req.data_dir, str(body.get("prompt") or ""), os_name=str(body.get("os") or "linux"), mode=str(body.get("mode") or "draft"),
            existing_script=str(body.get("existing_script") or ""), ui_lang=str(body.get("lang") or "en")))


ROUTES = [
    ("POST", "/api/v63/rmm/ai-script", _route_ai_script, None),
]
