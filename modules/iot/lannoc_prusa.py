"""PrusaLink 3D printer integration HTTP routes (/api/v50/prusa/*)."""
from __future__ import annotations

import base64
import json
import re
import urllib.parse
import urllib.request
from typing import Any

from lannoc_ops import test_integration_connection


def _prusa_base_url(host: str) -> str:
    return (host if host.startswith(("http://", "https://")) else f"http://{host}").rstrip("/")


def _route_prusa_status(req: Any) -> None:
    saved_p = req.settings()
    raw_int = saved_p.get("integrations") if isinstance(saved_p.get("integrations"), dict) else {}
    mem_int = req.service("raw_integrations") or {}
    host = str(raw_int.get("prusaHost") or mem_int.get("prusaHost") or "").strip()
    enabled = bool(raw_int.get("prusaEnabled", bool(host)))
    if not enabled or not host:
        req.send(200, {"ok": True, "active": False})
        return
    key = str(raw_int.get("prusaApiKey") or mem_int.get("prusaApiKey") or "").strip()
    base_url = _prusa_base_url(host)
    res = test_integration_connection("prusa", host, key)
    job_info: dict[str, Any] = {}
    if res.get("ok"):
        try:
            u_req = urllib.request.Request(
                f"{base_url}/api/v1/job",
                headers={"Accept": "application/json", **({"X-Api-Key": key} if key else {})},
            )
            with urllib.request.urlopen(u_req, timeout=2.5) as jr:
                if jr.status == 200:
                    jraw = jr.read().decode("utf-8", errors="replace")
                    jdata = json.loads(jraw) if jraw.strip() else {}
                    if isinstance(jdata, dict) and jdata:
                        fobj = jdata.get("file") if isinstance(jdata.get("file"), dict) else {}
                        job_info = {
                            "id": jdata.get("id"),
                            "state": str(jdata.get("state") or ""),
                            "fileName": str(fobj.get("display_name") or fobj.get("name") or ""),
                            "fileSize": int(fobj.get("size") or 0),
                            "progress": jdata.get("progress"),
                            "timeRemaining": jdata.get("time_remaining"),
                            "timePrinting": jdata.get("time_printing"),
                        }
        except Exception:
            pass
    req.send(200, {
        "ok": bool(res.get("ok")),
        "active": True,
        "host": host,
        "url": base_url,
        "details": res.get("details") or {},
        "jobInfo": job_info,
        "error": res.get("error") or "",
    })


def _route_prusa_storage(req: Any) -> None:
    raw_int = req.service("raw_integrations") or {}
    host = str(raw_int.get("prusaHost") or "").strip()
    if not host:
        req.send(200, {"ok": False, "storage_list": [], "error": "PrusaLink not configured"})
        return
    key = str(raw_int.get("prusaApiKey") or "").strip()
    base_url = _prusa_base_url(host)
    try:
        u_req = urllib.request.Request(
            f"{base_url}/api/v1/storage",
            headers={"Accept": "application/json", **({"X-Api-Key": key} if key else {})},
        )
        with urllib.request.urlopen(u_req, timeout=4) as sr:
            jdata = json.loads(sr.read().decode("utf-8", errors="replace") or "{}")
        req.send(200, {"ok": True, "storage_list": jdata.get("storage_list") or []})
    except Exception as exc:
        req.send(200, {"ok": False, "storage_list": [], "error": str(exc)})


def _route_prusa_files(req: Any) -> None:
    raw_int = req.service("raw_integrations") or {}
    host = str(raw_int.get("prusaHost") or "").strip()
    if not host:
        req.send(200, {"ok": False, "children": [], "error": "PrusaLink not configured"})
        return
    key = str(raw_int.get("prusaApiKey") or "").strip()
    base_url = _prusa_base_url(host)
    storage = re.sub(r"[^a-zA-Z0-9_-]", "", req.query("storage", "usb").strip()) or "usb"
    subpath = req.query("path", "").strip().lstrip("/")
    if ".." in subpath:
        req.send(400, {"ok": False, "error": "Invalid path"})
        return
    try:
        encoded_sub = "/".join(urllib.parse.quote(seg, safe="") for seg in subpath.split("/") if seg)
        url = f"{base_url}/api/v1/files/{storage}" + (f"/{encoded_sub}" if encoded_sub else "")
        u_req = urllib.request.Request(url, headers={"Accept": "application/json", **({"X-Api-Key": key} if key else {})})
        with urllib.request.urlopen(u_req, timeout=5) as fr:
            jdata = json.loads(fr.read().decode("utf-8", errors="replace") or "{}")
        children = jdata.get("children") if isinstance(jdata, dict) else []
        req.send(200, {"ok": True, "storage": storage, "path": subpath, "children": children or []})
    except Exception as exc:
        req.send(200, {"ok": False, "storage": storage, "path": subpath, "children": [], "error": str(exc)})


def _route_prusa_job_action(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        action = str(body.get("action") or "").strip().lower()
        job_id = str(body.get("jobId") or "").strip()
        if action not in ("pause", "resume", "stop"):
            raise ValueError("Action must be pause, resume, or stop")
        if not job_id or not job_id.isdigit():
            raise ValueError("Valid numeric jobId is required")
        raw_int = req.service("raw_integrations") or {}
        host = str(raw_int.get("prusaHost") or "").strip()
        if not host:
            raise ValueError("PrusaLink host is not configured")
        key = str(raw_int.get("prusaApiKey") or "").strip()
        base_url = _prusa_base_url(host)
        if action == "stop":
            url, method = f"{base_url}/api/v1/job/{job_id}", "DELETE"
        else:
            url, method = f"{base_url}/api/v1/job/{job_id}/{action}", "PUT"
        hdrs = {"Accept": "application/json"}
        if key:
            hdrs["X-Api-Key"] = key
        u_req = urllib.request.Request(url, method=method, headers=hdrs)
        with urllib.request.urlopen(u_req, timeout=5) as resp:
            req.send(200, {"ok": True, "action": action, "jobId": int(job_id), "status": resp.status})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_prusa_upload(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        storage = re.sub(r"[^a-zA-Z0-9_-]", "", str(body.get("storage") or "usb").strip()) or "usb"
        target_path = str(body.get("path") or "").strip().lstrip("/")
        if not target_path or ".." in target_path:
            raise ValueError("Target filename/path is required")
        b64_data = str(body.get("contentBase64") or "").strip()
        if not b64_data:
            raise ValueError("File content is required")
        raw_bytes = base64.b64decode(b64_data)
        raw_int = req.service("raw_integrations") or {}
        host = str(raw_int.get("prusaHost") or "").strip()
        if not host:
            raise ValueError("PrusaLink host is not configured")
        key = str(raw_int.get("prusaApiKey") or "").strip()
        base_url = _prusa_base_url(host)
        encoded_sub = "/".join(urllib.parse.quote(seg, safe="") for seg in target_path.split("/") if seg)
        url = f"{base_url}/api/v1/files/{storage}/{encoded_sub}"
        hdrs = {
            "Content-Type": "application/octet-stream",
            "Content-Length": str(len(raw_bytes)),
            "Overwrite": "?1",
        }
        if body.get("printAfterUpload"):
            hdrs["Print-After-Upload"] = "?1"
        if key:
            hdrs["X-Api-Key"] = key
        u_req = urllib.request.Request(url, data=raw_bytes, method="PUT", headers=hdrs)
        with urllib.request.urlopen(u_req, timeout=60) as resp:
            req.send(200, {"ok": True, "storage": storage, "path": target_path, "size": len(raw_bytes), "status": resp.status})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_prusa_start_print(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        storage = re.sub(r"[^a-zA-Z0-9_-]", "", str(body.get("storage") or "usb").strip()) or "usb"
        target_path = str(body.get("path") or "").strip().lstrip("/")
        if not target_path or ".." in target_path:
            raise ValueError("File path is required")
        raw_int = req.service("raw_integrations") or {}
        host = str(raw_int.get("prusaHost") or "").strip()
        if not host:
            raise ValueError("PrusaLink host is not configured")
        key = str(raw_int.get("prusaApiKey") or "").strip()
        base_url = _prusa_base_url(host)
        encoded_sub = "/".join(urllib.parse.quote(seg, safe="") for seg in target_path.split("/") if seg)
        url = f"{base_url}/api/v1/files/{storage}/{encoded_sub}"
        hdrs = {"Accept": "application/json", **({"X-Api-Key": key} if key else {})}
        u_req = urllib.request.Request(url, method="POST", headers=hdrs)
        with urllib.request.urlopen(u_req, timeout=8) as resp:
            req.send(200, {"ok": True, "storage": storage, "path": target_path, "status": resp.status})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


ROUTES = [
    ("GET",  "/api/v50/prusa/status",      _route_prusa_status,      None),
    ("GET",  "/api/v50/prusa/storage",     _route_prusa_storage,     None),
    ("GET",  "/api/v50/prusa/files",       _route_prusa_files,       None),
    ("POST", "/api/v50/prusa/job-action",  _route_prusa_job_action,  None),
    ("POST", "/api/v50/prusa/upload",      _route_prusa_upload,      None),
    ("POST", "/api/v50/prusa/start-print", _route_prusa_start_print, None),
]
