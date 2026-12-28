"""A 3D printer with PrusaLink: its card (/api/v50/prusa/*), and its state for the map."""
from __future__ import annotations

import base64
import binascii
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from z9_common import add_reason as _note, http_get_text as _http_get_text, KeyedError, to_float as _to_float, url_host
from z9_integration_settings import node_of_integration
from z9_integration_test import test_integration_connection


def _prusa_base_url(host: str) -> str:
    return (host if host.startswith(("http://", "https://")) else f"http://{url_host(host)}").rstrip("/")


def _config(req: Any) -> tuple[bool, str, str]:
    """On or off, the address and the key: the saved settings first, then what the server was started with."""
    saved = req.settings().get("integrations")
    saved = saved if isinstance(saved, dict) else {}
    mem = req.service("raw_integrations") or {}
    host = str(saved.get("prusaHost") or mem.get("prusaHost") or "").strip()
    key = str(saved.get("prusaApiKey") or mem.get("prusaApiKey") or "").strip()
    if key.startswith("${"):
        from z9_secret_refs import resolve_secret
        key = resolve_secret(key)
    return bool(saved.get("prusaEnabled", bool(host))) and bool(host), host, key


def _call(req: Any, path: str, method: str = "GET", data: bytes | None = None, headers: dict[str, str] | None = None, timeout: float = 5) -> tuple[int, Any]:
    """One request to the printer. KeyedError when it is not set up, does not answer or refuses."""
    on, host, key = _config(req)
    if not on:
        raise KeyedError("errPrusaOff", "PrusaLink is not set up.")
    hdrs = {"Accept": "application/json", **({"X-Api-Key": key} if key else {}), **(headers or {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(_prusa_base_url(host) + path, data=data, method=method, headers=hdrs), timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, (json.loads(raw) if raw.strip() and method == "GET" else {})
    except urllib.error.HTTPError as exc:
        why = f"HTTP {exc.code} {exc.reason}"
    except (OSError, ValueError) as exc:
        why = str(getattr(exc, "reason", exc))
    raise KeyedError("errPrusaReach", f"The printer refused or did not answer: {why}", {"reason": why})


def _file_path(storage: Any, path: Any) -> tuple[str, str, str]:
    """The storage, the path in it, and both as the printer's address for that file or folder."""
    st = re.sub(r"[^a-zA-Z0-9_-]", "", str(storage or "usb").strip()) or "usb"
    parts = [seg for seg in str(path or "").strip().split("/") if seg]
    if any(seg in (".", "..") for seg in parts):
        raise ValueError("Invalid path")
    return st, "/".join(parts), f"/api/v1/files/{st}" + "".join("/" + urllib.parse.quote(seg, safe="") for seg in parts)


def _route_prusa_status(req: Any) -> None:
    on, host, key = _config(req)
    if not on:
        req.send(200, {"ok": True, "active": False})
        return
    res = test_integration_connection("prusa", host, key)
    job_info: dict[str, Any] = {}
    if res.get("ok"):
        try:
            _, job = _call(req, "/api/v1/job", timeout=2.5)
        except KeyedError:
            job = {}
        if isinstance(job, dict) and job:
            fobj = job.get("file") if isinstance(job.get("file"), dict) else {}
            job_info = {"id": job.get("id"), "state": str(job.get("state") or ""), "fileName": str(fobj.get("display_name") or fobj.get("name") or ""),
                        "fileSize": int(fobj.get("size") or 0), "progress": job.get("progress"),
                        "timeRemaining": job.get("time_remaining"), "timePrinting": job.get("time_printing")}
    url = _prusa_base_url(host)
    node_id = node_of_integration(req.topology().get("nodes"), urllib.parse.urlsplit(url).hostname or "", "prusa")
    req.send(200, {"ok": bool(res.get("ok")), "active": True, "host": host, "url": url, "nodeId": node_id or "", "offline": bool(res.get("offline")),
                   "details": res.get("details") or {}, "jobInfo": job_info, "error": res.get("error") or "",
                   "error_key": res.get("error_key") or "", "error_params": res.get("error_params") or {}})


def _route_prusa_storage(req: Any) -> None:
    try:
        _, data = _call(req, "/api/v1/storage", timeout=4)
    except KeyedError as exc:
        req.send(200, {**exc.refusal(), "storage_list": []})
        return
    req.send(200, {"ok": True, "storage_list": data.get("storage_list") or []})


def _route_prusa_files(req: Any) -> None:
    storage, sub, url = _file_path(req.query("storage", "usb"), req.query("path", ""))
    try:
        _, data = _call(req, url)
    except KeyedError as exc:
        req.send(200, {**exc.refusal(), "storage": storage, "path": sub, "children": []})
        return
    req.send(200, {"ok": True, "storage": storage, "path": sub, "children": (data.get("children") if isinstance(data, dict) else None) or []})


def _route_prusa_job_action(req: Any) -> None:
    body = req.body(allow_empty=False)
    action, job_id = str(body.get("action") or "").strip().lower(), str(body.get("jobId") or "").strip()
    if action not in ("pause", "resume", "stop"):
        raise ValueError("Action must be pause, resume, or stop")
    if not re.fullmatch(r"[0-9]+", job_id):
        raise ValueError("Valid numeric jobId is required")
    status, _ = _call(req, f"/api/v1/job/{job_id}", "DELETE") if action == "stop" else _call(req, f"/api/v1/job/{job_id}/{action}", "PUT")
    req.send(200, {"ok": True, "action": action, "jobId": int(job_id), "status": status})


def _route_prusa_upload(req: Any) -> None:
    body = req.body(allow_empty=False)
    storage, sub, url = _file_path(body.get("storage"), body.get("path"))
    try:
        raw = base64.b64decode(str(body.get("contentBase64") or ""), validate=True)
    except (binascii.Error, ValueError):
        raw = b""
    if not sub or not raw:
        raise ValueError("A file name and its content are required")
    hdrs = {"Content-Type": "application/octet-stream", "Content-Length": str(len(raw)), "Overwrite": "?1"}
    if body.get("printAfterUpload"):
        hdrs["Print-After-Upload"] = "?1"
    status, _ = _call(req, url, "PUT", raw, hdrs, timeout=60)
    req.send(200, {"ok": True, "storage": storage, "path": sub, "size": len(raw), "status": status})


def _route_prusa_start_print(req: Any) -> None:
    body = req.body(allow_empty=False)
    storage, sub, url = _file_path(body.get("storage"), body.get("path"))
    if not sub:
        raise ValueError("File path is required")
    status, _ = _call(req, url, "POST", timeout=8)
    req.send(200, {"ok": True, "storage": storage, "path": sub, "status": status})


def _probe_prusalink(base_url: str, api_key: str, why: list[Exception] | None = None) -> dict[str, Any] | None:
    headers: dict[str, str] = {"Accept": "application/json"}
    if api_key:
        headers["X-Api-Key"] = api_key

    try:
        raw = _http_get_text(
            f"{base_url}/api/v1/status",
            headers=headers,
            timeout_sec=2.0,
            insecure_ssl=True,
            secret_to_redact=api_key,
        )
        data = json.loads(raw)
        if isinstance(data, dict):
            printer = data.get("printer") if isinstance(data.get("printer"), dict) else data
            job = data.get("job") if isinstance(data.get("job"), dict) else {}
            state = str(printer.get("state") or "").strip()
            out: dict[str, Any] = {}
            if state:
                out["printerState"] = state
            progress = _to_float(job.get("progress"))
            if progress is not None:
                out["jobProgress"] = round(progress, 1)
            nozzle = _to_float(printer.get("temp_nozzle"))
            if nozzle is not None:
                out["nozzleTemp"] = round(nozzle, 1)
            bed = _to_float(printer.get("temp_bed"))
            if bed is not None:
                out["bedTemp"] = round(bed, 1)
            if out:
                return out
    except Exception as exc:
        _note(why, exc)

    try:
        raw = _http_get_text(
            f"{base_url}/api/printer",
            headers=headers,
            timeout_sec=2.0,
            insecure_ssl=True,
            secret_to_redact=api_key,
        )
        data = json.loads(raw)
        if isinstance(data, dict):
            state_obj = data.get("state") if isinstance(data.get("state"), dict) else {}
            temp_obj = data.get("temperature") if isinstance(data.get("temperature"), dict) else {}
            tool0 = temp_obj.get("tool0") if isinstance(temp_obj.get("tool0"), dict) else {}
            bed_obj = temp_obj.get("bed") if isinstance(temp_obj.get("bed"), dict) else {}
            out = {}
            state = str(state_obj.get("text") or "").strip()
            if state:
                out["printerState"] = state
            nozzle = _to_float(tool0.get("actual"))
            if nozzle is not None:
                out["nozzleTemp"] = round(nozzle, 1)
            bed = _to_float(bed_obj.get("actual"))
            if bed is not None:
                out["bedTemp"] = round(bed, 1)
            if out:
                return out
    except Exception:
        pass

    return None


ROUTES = [
    ("GET",  "/api/v50/prusa/status",      _route_prusa_status,      None),
    ("GET",  "/api/v50/prusa/storage",     _route_prusa_storage,     None),
    ("GET",  "/api/v50/prusa/files",       _route_prusa_files,       None),
    ("POST", "/api/v50/prusa/job-action",  _route_prusa_job_action,  None),
    ("POST", "/api/v50/prusa/upload",      _route_prusa_upload,      None),
    ("POST", "/api/v50/prusa/start-print", _route_prusa_start_print, None),

]
