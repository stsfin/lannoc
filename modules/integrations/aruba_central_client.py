#!/usr/bin/env python3
"""
Zero-dependency HPE Aruba Central REST API (v2.5.x) client for Z9 Control Center.

Supports:
  - Bearer Access Token (with optional OAuth2 refresh_token/client_id/client_secret renewal)
  - Fetching all access points (`/monitoring/v2/aps`)
  - Merging AP status, firmware, site, group, and client counts onto topology nodes
"""

from __future__ import annotations

import os
import re
import threading
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

from lannoc_client_sync import ask_device_json, client_state, http_status, not_set_up, not_this_service, sync_one
from lannoc_common import KeyedError

SERVICE = "Aruba Central"
PAGE = 1000  # access points per question: the most that Central gives

DEFAULT_CENTRAL_BASE = "https://apigw-prod2.central.arubanetworking.com"


def _norm_mac(val: Any) -> str:
    s = re.sub(r"[^0-9A-Fa-f]", "", str(val or ""))
    if len(s) != 12:
        return ""
    return ":".join(s.upper()[i:i + 2] for i in range(0, 12, 2))


def validate_central_url(url: str) -> str:
    u = str(url or DEFAULT_CENTRAL_BASE).strip().rstrip("/")
    parsed = urllib.parse.urlparse(u)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise KeyedError("haErrUrl", f"This is not a server address: {u}", {"url": u[:200]})
    if parsed.hostname in ("127.0.0.1", "localhost", "169.254.169.254", "::1"):
        raise KeyedError("haErrUrl", f"This is not a server address: {u}", {"url": u[:200]})
    return u


def _token_refused() -> KeyedError:
    return KeyedError("acErrToken", "Aruba Central refused the token. Create a new one in Aruba Central (API Gateway) and enter it here.")


@dataclass
class ArubaCentralConfig:
    enabled: bool = False
    base_url: str = DEFAULT_CENTRAL_BASE
    access_token: str = ""
    client_id: str = ""
    client_secret: str = ""
    refresh_token: str = ""
    auto_sync_on_scan: bool = False
    timeout_sec: float = 10.0

    @classmethod
    def from_env(cls) -> "ArubaCentralConfig":
        return cls(
            enabled=os.environ.get("LANMAP_ARUBA_CENTRAL_ENABLED", "").lower() in ("1", "true", "yes"),
            base_url=os.environ.get("LANMAP_ARUBA_CENTRAL_URL", DEFAULT_CENTRAL_BASE).strip() or DEFAULT_CENTRAL_BASE,
            access_token=os.environ.get("LANMAP_ARUBA_CENTRAL_TOKEN", "").strip(),
            client_id=os.environ.get("LANMAP_ARUBA_CENTRAL_CLIENT_ID", "").strip(),
            client_secret=os.environ.get("LANMAP_ARUBA_CENTRAL_CLIENT_SECRET", "").strip(),
            refresh_token=os.environ.get("LANMAP_ARUBA_CENTRAL_REFRESH_TOKEN", "").strip(),
        )


class ArubaCentralClient:
    def __init__(self, cfg: ArubaCentralConfig | None = None) -> None:
        self._lock = threading.Lock()
        self.cfg = cfg or ArubaCentralConfig.from_env()
        # An access token lives for two hours, and Central gives a new refresh token with each new one: the old is then of no
        # use. {refresh token: (access token, refresh token) that came for it}, also for one that is typed but not saved yet.
        self._newer: dict[str, tuple[str, str]] = {}
        self._refresh_lock = threading.Lock()
        self.save_tokens: Callable[[str, str, str], Any] = lambda old, access, new: None

    @property
    def is_configured(self) -> bool:
        with self._lock:
            return bool(self.cfg.enabled and (self.cfg.access_token or (self.cfg.client_id and self.cfg.client_secret and self.cfg.refresh_token)))

    def update_config(self, cfg: ArubaCentralConfig) -> None:
        with self._lock:
            self.cfg = cfg

    def _newest(self, refresh_token: str) -> tuple[str, str]:
        """(access token or "", refresh token) that a saved or typed refresh token has led to."""
        access = ""
        while refresh_token in self._newer:
            access, refresh_token = self._newer[refresh_token]
        return access, refresh_token

    def _refresh(self, base_url: str, client_id: str, client_secret: str, refresh_token: str, timeout: float) -> str:
        """A new access token. Central wants all of this in the address, not in the body."""
        with self._refresh_lock:
            access, refresh_token = self._newest(refresh_token)
            if access:  # somebody else asked in the meantime
                return access
            qs = urllib.parse.urlencode({"client_id": client_id, "client_secret": client_secret, "grant_type": "refresh_token", "refresh_token": refresh_token})
            req = urllib.request.Request(f"{base_url}/oauth2/token?{qs}", data=b"", headers={"Accept": "application/json", "Content-Type": "application/json"}, method="POST")
            try:
                data = ask_device_json(SERVICE, req, timeout, verify_ssl=True, refused=_token_refused)
            except KeyedError as exc:
                if http_status(exc) == 400:  # the refresh token is not the newest one
                    raise _token_refused() from exc
                raise
            access = str(data.get("access_token") or "").strip() if isinstance(data, dict) else ""
            if not access:
                raise not_this_service(SERVICE)
            new = str(data.get("refresh_token") or "").strip()
            if new and new != refresh_token:
                self._newer[refresh_token] = (access, new)
            return access

    def _access_points(self, base_url: str, token: str, timeout: float) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        while True:
            req = urllib.request.Request(f"{base_url}/monitoring/v2/aps?limit={PAGE}&offset={len(rows)}&calculate_client_count=true",
                                         headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}, method="GET")
            data = ask_device_json(SERVICE, req, timeout, verify_ssl=True, refused=_token_refused)
            if not isinstance(data, dict) or not isinstance(data.get("aps"), list):
                raise not_this_service(SERVICE)
            rows += data["aps"]
            if len(data["aps"]) < PAGE or len(rows) >= 20 * PAGE:
                return [a for a in rows if isinstance(a, dict)]

    def fetch_snapshot(
        self,
        *,
        base_url_override: str = "",
        access_token_override: str = "",
        client_id_override: str = "",
        client_secret_override: str = "",
        refresh_token_override: str = "",
    ) -> dict[str, Any]:
        with self._lock:
            cfg = self.cfg
        base_url = validate_central_url(base_url_override or cfg.base_url or DEFAULT_CENTRAL_BASE)
        # What is saved goes only to the address it was saved for.
        same = urllib.parse.urlsplit(base_url).netloc.lower() == urllib.parse.urlsplit(cfg.base_url).netloc.lower()
        pick = lambda typed, saved: str(typed or (saved if same else "")).strip()
        cid, csec = pick(client_id_override, cfg.client_id), pick(client_secret_override, cfg.client_secret)
        given = pick(refresh_token_override, cfg.refresh_token)
        can_refresh = bool(cid and csec and given)
        token = str(access_token_override).strip() or self._newest(given)[0] or pick("", cfg.access_token)
        if not token and not can_refresh:
            if not same and (cfg.access_token or cfg.refresh_token):
                raise KeyedError("errSecretNewAddress", "The address changed. Enter the password or token again.")
            raise KeyedError("acTokenRequired", "Aruba Central Access Token (or OAuth2 refresh credentials) is required")

        try:
            if not token:
                token = self._refresh(base_url, cid, csec, given, cfg.timeout_sec)
            try:
                aps_list = self._access_points(base_url, token, cfg.timeout_sec)
            except KeyedError as exc:
                if exc.key != "acErrToken" or not can_refresh:
                    raise
                if self._newest(given)[0] == token:  # this one has ended too: ask for the next
                    given_now = self._newest(given)[1]
                else:
                    given_now = given
                aps_list = self._access_points(base_url, self._refresh(base_url, cid, csec, given_now, cfg.timeout_sec), cfg.timeout_sec)
        finally:
            access, newest = self._newest(given)
            if newest != given:
                self.save_tokens(given, access, newest)

        aps: list[dict[str, Any]] = []
        for a in aps_list:
            st = str(a.get("status") or "")
            aps.append({
                "name": str(a.get("name") or a.get("hostname") or a.get("model") or "Aruba AP"),
                "model": str(a.get("model") or ""),
                "mac": _norm_mac(a.get("macaddr") or a.get("mac")),
                "ip": str(a.get("ip_address") or "").strip(),
                "serial": str(a.get("serial") or ""),
                "firmware": str(a.get("firmware_version") or ""),
                "status": st,
                "online": st.lower() in ("up", "online", "connected") if st else None,
                "clientCount": int(a.get("client_count") or 0),
                "site": str(a.get("site") or ""),
                "group": str(a.get("group_name") or ""),
                "cpuPct": a.get("cpu_utilization"),
            })

        return {
            "ok": True,
            "baseUrl": base_url,
            "apCount": len(aps),
            "onlineCount": sum(1 for a in aps if a.get("online")),
            "aps": aps,
        }


def apply_aruba_central_snapshot(
    topo: dict[str, Any],
    snap: dict[str, Any],
    now_iso: str,
    *,
    import_unmatched: bool = False,
) -> dict[str, Any]:
    nodes = topo.setdefault("nodes", [])
    links = topo.setdefault("links", [])
    by_mac: dict[str, dict[str, Any]] = {}
    by_ip: dict[str, dict[str, Any]] = {}
    by_serial: dict[str, dict[str, Any]] = {}
    by_label: dict[str, dict[str, Any]] = {}
    existing_ids: set[str] = set()
    uplink_id: str | None = None
    gateway_id: str | None = None
    for n in nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        if nid:
            existing_ids.add(nid)
            cat = str(n.get("category") or "").lower()
            if gateway_id is None and cat == "router":
                gateway_id = nid
            if uplink_id is None and cat in ("switch", "unmanaged_switch"):
                uplink_id = nid
        for m in [n.get("mac"), *(n.get("macs") or [])]:
            nm = _norm_mac(m)
            if nm:
                by_mac[nm] = n
        for ip in (n.get("ips") or []):
            by_ip[str(ip).strip()] = n
        ac = n.get("arubaCentral") if isinstance(n.get("arubaCentral"), dict) else {}
        if ac.get("serial"):
            by_serial[str(ac["serial"]).strip().upper()] = n
        lbl = str(n.get("label") or "").strip().lower()
        if lbl:
            by_label[lbl] = n
    parent_id = uplink_id or gateway_id

    matched = 0
    imported = 0
    unmatched = 0
    unmatched_sample: list[dict[str, Any]] = []
    for a in (snap.get("aps") or []):
        if not isinstance(a, dict):
            continue
        amac = _norm_mac(a.get("mac"))
        aip = str(a.get("ip") or "").strip()
        asn = str(a.get("serial") or "").strip().upper()
        aname = str(a.get("name") or "").strip()
        target = (
            (by_serial.get(asn) if asn else None)
            or (by_mac.get(amac) if amac else None)
            or (by_ip.get(aip) if aip else None)
            or (by_label.get(aname.lower()) if aname and aname.lower() != "aruba ap" else None)
        )
        ac_meta = {
            "model": a.get("model") or "",
            "firmware": a.get("firmware") or "",
            "serial": a.get("serial") or "",
            "status": a.get("status") or "",
            "site": a.get("site") or "",
            "group": a.get("group") or "",
            "clientCount": int(a.get("clientCount") or 0),
            "cpuPct": a.get("cpuPct"),
            "syncedAt": now_iso,
        }
        if target:
            matched += 1
            if a.get("online") is not None:
                target["online"] = a["online"]
            if a.get("online"):
                target["lastSeen"] = now_iso
            if not target.get("vendor"):
                target["vendor"] = f"HPE Aruba {a.get('model') or ''}".strip()
            target["arubaCentral"] = ac_meta
            continue

        if not import_unmatched:
            unmatched += 1
            if len(unmatched_sample) < 6:
                unmatched_sample.append({"name": aname, "model": a.get("model") or "", "type": "AP", "mac": amac, "ip": aip})
            continue

        base_slug = re.sub(r"[^a-z0-9]+", "-", (aname or a.get("model") or asn or "ap").lower()).strip("-")[:24] or "ap"
        suffix = (asn[-6:] if asn else (amac.replace(":", "")[-6:] if amac else str(imported + 1))).lower()
        new_id = f"aruba-ap-{base_slug}-{suffix}"
        c = 1
        while new_id in existing_ids:
            c += 1
            new_id = f"aruba-ap-{base_slug}-{suffix}-{c}"
        existing_ids.add(new_id)
        new_node: dict[str, Any] = {
            "id": new_id,
            "label": aname or (f"Aruba {a.get('model')}" if a.get("model") else "Aruba AP"),
            "category": "ap",
            "ips": [aip] if aip else [],
            "mac": amac,
            "macs": [amac] if amac else [],
            "vendor": f"HPE Aruba {a.get('model') or ''}".strip(),
            "online": bool(a.get("online")),
            "lastSeen": now_iso if a.get("online") else None,
            "discoveredAt": now_iso,
            "source": "aruba-central",
            "notes": f"Imported from Aruba Central{(' (' + a['site'] + ')') if a.get('site') else ''}",
            "x": 240 + (imported % 6) * 190,
            "y": 900 + (imported // 6) * 120,
            "arubaCentral": ac_meta,
        }
        nodes.append(new_node)
        if amac:
            by_mac[amac] = new_node
        if aip:
            by_ip[aip] = new_node
        if asn:
            by_serial[asn] = new_node
        if parent_id and parent_id != new_id:
            links.append({
                "id": f"aruba-central-{parent_id}-{new_id}",
                "from": parent_id,
                "to": new_id,
                "type": "poe",
                "label": str(a.get("site") or "Aruba Central"),
                "confirmed": False,
                "source": "aruba-central",
            })
        imported += 1

    return {
        "matched": matched,
        "imported": imported,
        "unmatched": unmatched,
        "unmatchedSample": unmatched_sample,
        "apCount": snap.get("apCount", 0),
    }


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
# Sign-in and the admin check run in serve_map before the router. The shared Test / Sync code is in lannoc_client_sync.py.

def _route_test(req: Any) -> None:
    body = req.body(allow_empty=True)
    inc = body["arubaCentral"] if isinstance(body.get("arubaCentral"), dict) else body
    req.send(200, client_state(req, "aruba_central")["client"].fetch_snapshot(
        base_url_override=str(inc.get("baseUrl") or ""),
        access_token_override=str(inc.get("accessToken") or ""),
        client_id_override=str(inc.get("clientId") or ""),
        client_secret_override=str(inc.get("clientSecret") or ""),
        refresh_token_override=str(inc.get("refreshToken") or ""),
    ))


def status_fields(s: dict[str, Any]) -> dict[str, Any]:
    return {"apCount": int(s.get("apCount") or 0)}


def token_saver(update_settings: Callable[[Callable[[dict[str, Any]], None]], Any]) -> Callable[[str, str, str], None]:
    """For ArubaCentralClient.save_tokens: puts the new tokens in the place of the saved ones they came for."""
    def save(old: str, access: str, new: str) -> None:
        def change(settings: dict[str, Any]) -> None:
            sec = dict(settings["arubaCentral"]) if isinstance(settings.get("arubaCentral"), dict) else {}
            if (sec["refreshToken"] if "refreshToken" in sec else ArubaCentralConfig.from_env().refresh_token) == old:
                settings["arubaCentral"] = {**sec, "accessToken": access, "refreshToken": new}
        update_settings(change)
    return save


def _route_sync(req: Any) -> None:
    sync_one(req, "aruba_central", apply_aruba_central_snapshot,
             not_configured=not_set_up(SERVICE), status=status_fields, with_host=False)


ROUTES = [
    ("POST", "/api/aruba-central/test", _route_test, None),
    ("POST", "/api/aruba-central/sync", _route_sync, None),
]
