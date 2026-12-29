"""Reads one Microsoft 365 tenant over Microsoft Graph, signed in as an app: users, two-factor sign-in, licences and security alerts."""
from __future__ import annotations

import urllib.parse
import urllib.request
from typing import Any, Callable

from z9_common import KeyedError, ask_json, open_url, service_refused

NAME = "Microsoft 365"
GRAPH = "https://graph.microsoft.com/v1.0/"
LOGIN = "https://login.microsoftonline.com/"
MAX_ALERTS = 100
MAX_PAGES = 100
TIMEOUT = 20.0


def _get(token: str, path: str, **query: str) -> dict[str, Any]:
    url = path if path.startswith(GRAPH) else GRAPH + path + ("?" + urllib.parse.urlencode({f"${k}": v for k, v in query.items()}) if query else "")
    return ask_json(NAME, urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}), TIMEOUT)


def _token(tenant: str, client: str, secret: str) -> str:
    body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": client, "client_secret": secret, "scope": "https://graph.microsoft.com/.default"})
    got = ask_json(NAME, urllib.request.Request(f"{LOGIN}{urllib.parse.quote(tenant, safe='')}/oauth2/v2.0/token", data=body.encode("utf-8")), TIMEOUT)
    if not got.get("access_token"):
        raise service_refused(NAME, 200, "no access token")
    return str(got["access_token"])


def _all(token: str, path: str, **query: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    page = _get(token, path, **query)
    for _ in range(MAX_PAGES):
        rows += [r for r in page.get("value") or [] if isinstance(r, dict)]
        more = str(page.get("@odata.nextLink") or "")
        if not more.startswith(GRAPH):  # the token goes to Microsoft only
            break
        page = _get(token, more)
    return rows


def _users(token: str) -> int:
    query = urllib.parse.urlencode({"$filter": "accountEnabled eq true and userType eq 'Member'"})
    req = urllib.request.Request(f"{GRAPH}users/$count?{query}", headers={"Authorization": f"Bearer {token}", "ConsistencyLevel": "eventual"})
    try:
        with open_url(req, timeout=TIMEOUT) as r:
            return int(r.read().decode("utf-8-sig").strip())  # the answer is only the number, as text
    except KeyedError:
        raise
    except (OSError, ValueError) as exc:
        raise service_refused(NAME, getattr(exc, "code", 200), getattr(exc, "reason", exc)) from exc


def _two_factor(token: str) -> dict[str, int]:
    rows = [r for r in _all(token, "reports/authenticationMethods/userRegistrationDetails") if r.get("userType") != "guest"]
    without = [r for r in rows if not r.get("isMfaCapable")]
    return {"users": len(rows), "without": len(without), "admins_without": sum(1 for r in without if r.get("isAdmin"))}


def _licences(token: str) -> list[dict[str, Any]]:
    return [{"name": str(r.get("skuPartNumber") or ""), "used": int(r.get("consumedUnits") or 0), "bought": int((r.get("prepaidUnits") or {}).get("enabled") or 0)}
            for r in _all(token, "subscribedSkus") if r.get("capabilityStatus") in ("Enabled", "Warning")]


def _device(alert: dict[str, Any]) -> str:
    for e in alert.get("evidence") or []:
        if isinstance(e, dict) and str(e.get("@odata.type") or "").endswith("deviceEvidence"):
            return str(e.get("deviceDnsName") or e.get("hostName") or "")
    return ""


def _alerts(token: str) -> list[dict[str, Any]]:
    rows = _get(token, "security/alerts_v2", filter="status eq 'new' or status eq 'inProgress'", top=str(MAX_ALERTS)).get("value") or []
    return [{"id": str(a.get("id") or ""), "title": str(a.get("title") or "")[:200], "severity": str(a.get("severity") or "unknown").lower(), "device": _device(a),
             "at": str(a.get("createdDateTime") or ""), "url": str(a.get("alertWebUrl") or "") if str(a.get("alertWebUrl") or "").startswith("https://") else ""} for a in rows[:MAX_ALERTS] if isinstance(a, dict)]


PARTS: dict[str, Callable[[str], Any]] = {"users": _users, "two_factor": _two_factor, "licences": _licences, "alerts": _alerts}


def read_tenant(tenant: str, client: str, secret: str) -> dict[str, Any]:
    """Each part needs a permission or a licence of its own: one that is refused is named under "refused", and the others are still read."""
    token = _token(tenant, client, secret)
    out: dict[str, Any] = {"refused": {}}
    last: KeyedError | None = None
    for part, read in PARTS.items():
        try:
            out[part] = read(token)
        except KeyedError as exc:
            last, why = exc, exc.refusal()
            out["refused"][part] = {k: why[k] for k in ("error", "error_key", "error_params")}
    if last and len(out["refused"]) == len(PARTS):
        raise last
    return out
