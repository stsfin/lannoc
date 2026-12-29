"""The open incidents of the antivirus services SentinelOne, Huntress and Bitdefender GravityZone. Only reading.
Microsoft Defender's come with the Microsoft 365 tenant (z9_m365_reader.py)."""
from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, NamedTuple

from z9_common import KeyedError, build_base_url, open_url, service_refused

MAX_ALERTS = 100
_LEVELS = {"malicious": "high", "suspicious": "medium"}  # SentinelOne says how sure it is, not how bad


def address(url: str) -> str:
    if not url.lower().startswith("https://") or not build_base_url(url, "")[0]:
        raise KeyedError("m365ErrUrl", "Enter the address of the service, starting with https://.")
    return url.rstrip("/")


def _ask(name: str, url: str, headers: dict[str, str], body: dict[str, Any] | None = None) -> dict[str, Any]:
    """The JSON answer. Redirects are not followed: the request carries the key."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Accept": "application/json", "Content-Type": "application/json", **headers})
    try:
        with open_url(req, timeout=20.0) as r:
            got = json.loads(r.read().decode("utf-8", errors="replace"))
        if not isinstance(got, dict):
            raise ValueError("unexpected answer")
        return got
    except KeyedError:
        raise
    except urllib.error.HTTPError as exc:
        raise service_refused(name, exc.code, exc.reason) from exc
    except (OSError, ValueError) as exc:
        raise KeyedError("commonWrFailed", f"{name} did not answer: {exc}", {"vendor": name, "detail": str(exc)}) from exc


def _basic(text: str) -> dict[str, str]:
    return {"Authorization": "Basic " + base64.b64encode(text.encode("utf-8")).decode("ascii")}


def _row(id_: Any, title: Any, severity: Any, device: Any, at: Any, url: Any = "") -> dict[str, Any]:
    link = str(url or "")
    return {"id": str(id_ or ""), "title": str(title or "")[:200], "severity": str(severity or "unknown").lower(), "device": str(device or "")[:120],
            "at": str(at or ""), "url": link if link.startswith("https://") else ""}


def _part(row: Any, name: str) -> dict[str, Any]:
    got = row.get(name) if isinstance(row, dict) else None
    return got if isinstance(got, dict) else {}


def _sentinelone(url: str, key: str) -> list[dict[str, Any]]:
    query = urllib.parse.urlencode({"incidentStatuses": "unresolved,in_progress", "limit": MAX_ALERTS, "sortBy": "createdAt", "sortOrder": "desc"})
    got = _ask("SentinelOne", f"{url}/web/api/v2.1/threats?{query}", {"Authorization": f"ApiToken {key}"})
    rows = []
    for r in got.get("data") or []:
        info = _part(r, "threatInfo")
        rows.append(_row(info.get("threatId") or r.get("id"), info.get("threatName"), _LEVELS.get(str(info.get("confidenceLevel")), "unknown"),
                         _part(r, "agentRealtimeInfo").get("agentComputerName"), info.get("identifiedAt") or info.get("createdAt")))
    return rows


def _huntress(url: str, key: str) -> list[dict[str, Any]]:
    if ":" not in key:
        raise KeyedError("m365ErrHuntressKey", "Huntress needs the key and the secret, with a colon between them: key:secret")
    query = urllib.parse.urlencode({"status": "sent", "limit": MAX_ALERTS, "sort_field": "created_at", "sort_direction": "desc"})
    got = _ask("Huntress", f"{url}/v1/incident_reports?{query}", _basic(key))
    return [_row(r.get("id"), r.get("subject"), r.get("severity"), "", r.get("sent_at")) for r in got.get("incident_reports") or []]


def _bitdefender(url: str, key: str) -> list[dict[str, Any]]:
    ask = {"id": "1", "jsonrpc": "2.0", "method": "getIncidentsList",
           "params": {"page": 1, "perPage": MAX_ALERTS, "filters": {"status": ["open", "in_progress"]}, "options": {"sortBy": "lastUpdated"}}}
    got = _ask("Bitdefender GravityZone", f"{url}/v1.2/jsonrpc/incidents", _basic(key + ":"), ask)
    if got.get("error"):  # it also comes with HTTP 200
        said = _part(got, "error")
        raise service_refused("Bitdefender GravityZone", 200, _part(said, "data").get("details") or said.get("message") or got["error"])
    rows = []
    for r in _part(got, "result").get("items") or []:
        more = _part(r, "details")
        rows.append(_row(r.get("incidentId"), more.get("detectionName") or f"{r.get('incidentType') or 'incident'} {r.get('incidentNumber') or ''}".strip(),
                         r.get("priority"), more.get("computerName"), r.get("created"), r.get("incidentLink")))
    return rows


class Service(NamedTuple):
    name: str
    url: str  # the usual address
    read: Callable[[str, str], list[dict[str, Any]]]


SERVICES = {
    "sentinelone": Service("SentinelOne", "", _sentinelone),
    "huntress": Service("Huntress", "https://api.huntress.io", _huntress),
    "bitdefender": Service("Bitdefender GravityZone", "https://cloud.gravityzone.bitdefender.com/api", _bitdefender),
}


def open_alerts(vendor: str, url: str, key: str) -> list[dict[str, Any]]:
    return SERVICES[vendor].read(address(url), key)
