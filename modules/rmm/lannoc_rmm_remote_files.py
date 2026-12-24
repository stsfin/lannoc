"""Remote files tab: list a folder, fetch or place a small file on an endpoint with a signed command.

Larger files go through the file manager of the endpoint's page (lannoc_file_relay.py).
"""
from __future__ import annotations

import base64
import hashlib
import re
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError
from lannoc_rmm_endpoint_tools import (
    _agent_os_kind, _audit, _queue_agent_cmd, _validate_remote_path, allowed, confirmed_actor, endpoint, quoted,
)

# lannoc_rmm_agent keeps 32,000 characters of a command's output: base64 of more than this would arrive cut off.
MAX_DOWNLOAD_BYTES = 23000


def queue_file_list(data_dir: Path, agent_id: str, path: str, actor: str = "admin") -> dict[str, Any]:
    clean_path = _validate_remote_path(path)
    os_k = _agent_os_kind(endpoint(data_dir, agent_id))
    q = quoted(clean_path, os_k)
    if os_k == "windows":
        shell = "powershell"
        script = (f"Get-ChildItem -Force -LiteralPath {q} | ForEach-Object {{ '{{0}}  {{1:yyyy-MM-dd HH:mm}}  {{2,14}}  {{3}}' -f "
                  "$_.Mode, $_.LastWriteTime, $(if ($_.PSIsContainer) { '' } else { $_.Length }), $_.Name }")
    else:
        shell = "bash"
        script = f"ls -la --time-style=long-iso -- {q} 2>/dev/null || ls -la -- {q}"  # a Mac's ls has no such option
    res = _queue_agent_cmd(data_dir, agent_id, f"File List: {clean_path}", shell, script, actor=actor)
    _audit(data_dir, "rmm_file_list", actor=actor, agent_id=agent_id, detail=clean_path)
    return {**res, "path": clean_path, "op": "list"}


def queue_file_download(data_dir: Path, agent_id: str, path: str, actor: str = "admin") -> dict[str, Any]:
    clean_path = _validate_remote_path(path)
    os_k = _agent_os_kind(endpoint(data_dir, agent_id))
    q = quoted(clean_path, os_k)
    too_big = f"The file is larger than {MAX_DOWNLOAD_BYTES // 1000} KB. Use the file manager on the page of the endpoint."
    if os_k == "windows":
        shell = "powershell"
        script = (
            f"$ErrorActionPreference='Stop'; $f=Get-Item -Force -LiteralPath {q}; if($f.Length -gt {MAX_DOWNLOAD_BYTES}){{throw '{too_big}'}}; "
            f"[Convert]::ToBase64String([IO.File]::ReadAllBytes($f.FullName))"
        )
    else:
        shell = "bash"
        script = (
            f"sz=$(wc -c < {q}) || exit 1; if [ \"$sz\" -gt {MAX_DOWNLOAD_BYTES} ]; then echo '{too_big}' >&2; exit 1; fi; "
            f"base64 < {q}"
        )
    res = _queue_agent_cmd(data_dir, agent_id, f"File Download: {clean_path}", shell, script, actor=actor)
    _audit(data_dir, "rmm_file_download", actor=actor, agent_id=agent_id, detail=clean_path)
    return {**res, "path": clean_path, "op": "download"}


def queue_file_upload(
    data_dir: Path,
    agent_id: str,
    dest_path: str,
    content_b64: str,
    actor: str = "admin",
    file_name: str = "",
) -> dict[str, Any]:
    """dest_path is the file to write, or a folder: then the file gets file_name there."""
    clean_path = _validate_remote_path(dest_path)
    name = re.split(r"[\\/]", _validate_remote_path(file_name))[-1] if file_name else ""
    raw_b64 = re.sub(r"\s+", "", str(content_b64 or ""))
    try:
        raw_bytes = base64.b64decode(raw_b64, validate=True)
    except ValueError:
        raise KeyedError("epErrUploadData", "The content of the file did not arrive whole. Try again.") from None
    sha = hashlib.sha256(raw_bytes).hexdigest()
    os_k = _agent_os_kind(endpoint(data_dir, agent_id))
    q, qn = quoted(clean_path, os_k), quoted(name, os_k)
    if os_k == "windows":
        shell = "powershell"
        script = (
            f"$ErrorActionPreference='Stop'; $p={q}; $n={qn}; if ($n -and (Test-Path -LiteralPath $p -PathType Container)) {{ $p=Join-Path $p $n }}; "
            f"[IO.File]::WriteAllBytes($p, [Convert]::FromBase64String('{raw_b64}')); "
            "\"$((Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash)  $p\""
        )
    else:
        shell = "bash"
        script = (
            f"p={q}; n={qn}; [ -n \"$n\" ] && [ -d \"$p\" ] && p=\"${{p%/}}/$n\"; "
            f"printf '%s' '{raw_b64}' | base64 -d > \"$p\" && {{ sha256sum -- \"$p\" 2>/dev/null || shasum -a 256 -- \"$p\"; }}"
        )
    from lannoc_rmm_agent import MAX_SCRIPT_CHARS
    if len(script) > MAX_SCRIPT_CHARS:  # the file travels inside the signed command
        kb = (MAX_SCRIPT_CHARS - (len(script) - len(raw_b64))) * 3 // 4 // 1000
        return {"ok": False, "error_key": "epErrUploadSize", "error_params": {"kb": kb},
                "error": f"The file is too large for this window (at most {kb} KB). Use the file manager on the page of the endpoint."}
    res = _queue_agent_cmd(data_dir, agent_id, f"File Upload: {clean_path}", shell, script, actor=actor)
    _audit(data_dir, "rmm_file_upload", actor=actor, agent_id=agent_id, detail=f"{clean_path} {name} sha256={sha[:16]} bytes={len(raw_bytes)}")
    return {**res, "path": clean_path, "sha256": sha, "bytes": len(raw_bytes), "op": "upload"}


# --- routes --------------------------------------------------------------------------------------------------------

def _route_list(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_scripting", [aid]) and (who := confirmed_actor(req, body)):
        req.send_result(queue_file_list(req.data_dir, aid, str(body.get("path") or "/"), actor=who))


def _route_download(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_scripting", [aid]) and (who := confirmed_actor(req, body)):
        req.send_result(queue_file_download(req.data_dir, aid, str(body.get("path") or ""), actor=who))


def _route_upload(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_scripting", [aid]) and (who := confirmed_actor(req, body)):
        req.send_result(queue_file_upload(req.data_dir, aid, str(body.get("dest_path") or ""),
                                          str(body.get("content_b64") or ""), actor=who,
                                          file_name=str(body.get("file_name") or "")))


ROUTES = [
    ("POST", "/api/v59/files/list",     _route_list, "rmm"),
    ("POST", "/api/v59/files/download", _route_download, "rmm"),
    ("POST", "/api/v59/files/upload",   _route_upload, "rmm"),
]
