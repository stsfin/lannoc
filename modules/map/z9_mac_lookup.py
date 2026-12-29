#!/usr/bin/env python3
"""
MACLookup.app API v2 client with persistent exact/prefix cache, backoff,
macvendorlookup.com fallback, and local OUI fallback for Z9 Control Center.
"""

from __future__ import annotations

import datetime
import email.utils
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from z9_alerts import sanitize_alert_error
from z9_backup import _atomic_write_json, _now_iso
from z9_common import KeyedError, open_url
from z9_router import error_answer

MAC_HEX_RE = re.compile(r"^[0-9A-F]{6,12}$")
MAC_FULL_HEX_RE = re.compile(r"^[0-9A-F]{12}$")
# The IEEE hands some blocks on in smaller pieces, so their first six digits name only the IEEE.
_REGISTRY = "IEEE Registration Authority"
GENERIC_VENDORS = frozenset({_REGISTRY, "Unknown", "Unknown Vendor", "Private / Randomized MAC"})


class NodeNotFoundError(LookupError):
    """Raised when a targeted node ID does not exist in topology."""


def _strip_mac_hex(raw: str | None) -> str:
    if not isinstance(raw, str):
        raise KeyedError("macErrAddress", "This is not a MAC address: give 6 to 12 of its hex digits.")
    cleaned = re.sub(r"[:\-.\s]+", "", raw.strip()).upper()
    if not MAC_HEX_RE.match(cleaned):
        raise KeyedError("macErrAddress", "This is not a MAC address: give 6 to 12 of its hex digits.")
    return cleaned


def _format_mac_hex(hex_clean: str) -> str:
    return ":".join(hex_clean[i : i + 2] for i in range(0, len(hex_clean), 2))


def _is_rand_hex(hex_clean: str) -> bool:
    return len(hex_clean) >= 2 and hex_clean[1] in ("2", "6", "A", "E")


def _is_registry(info: dict[str, Any]) -> bool:
    return str(info.get("company") or "").strip().lower() == _REGISTRY.lower()


def _parse_iso_datetime(raw_ts: str) -> datetime.datetime | None:
    text = (raw_ts or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    text = re.sub(r"(\.\d{6})\d+", r"\1", text)
    try:
        return datetime.datetime.fromisoformat(text)
    except ValueError:
        return None


def _parse_retry_after(headers: Any, default_sec: float = 60.0) -> float:
    raw = ""
    if headers is not None:
        try:
            raw = str(headers.get("Retry-After") or "").strip()
        except Exception:
            raw = ""
    if not raw:
        return default_sec
    try:
        return max(5.0, min(3600.0, float(raw)))
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        delta = (dt - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
        return max(5.0, min(3600.0, delta))
    except Exception:
        return default_sec


def _redact_api_key(text: str, api_key: str = "") -> str:
    cleaned = sanitize_alert_error(text, (api_key,) if api_key else ())
    if api_key:
        cleaned = cleaned.replace(api_key, "***")
        encoded = urllib.parse.quote(api_key, safe="")
        if encoded:
            cleaned = cleaned.replace(encoded, "***")
    cleaned = re.sub(r"([?&]apiKey=)[^&\s'\"]+", r"\1***", cleaned, flags=re.IGNORECASE)
    return cleaned


def _extract_node_macs(node: dict[str, Any]) -> list[str]:
    found: list[str] = []
    candidates: list[Any] = []
    raw_macs = node.get("macs")
    if isinstance(raw_macs, list):
        candidates.extend(raw_macs)
    raw_mac = node.get("mac")
    if isinstance(raw_mac, str) and raw_mac.strip():
        candidates.extend(re.split(r"[/,;\s]+", raw_mac.strip()))
    for item in candidates:
        if not isinstance(item, str):
            continue
        hex_clean = re.sub(r"[:\-.\s]+", "", item.strip()).upper()
        if not MAC_FULL_HEX_RE.match(hex_clean):
            continue
        if hex_clean in ("000000000000", "FFFFFFFFFFFF"):
            continue
        formatted = _format_mac_hex(hex_clean)
        if formatted not in found:
            found.append(formatted)
    return found


class MacLookupClient:
    """MACLookup.app API v2 client with persistent exact/prefix cache, backoff, and OUI fallback."""

    API_BASE = "https://api.maclookup.app/v2/macs/"
    BACKUP_API_BASE = "https://www.macvendorlookup.com/api/v2/"
    MIN_API_GAP_SEC = 0.12

    def __init__(
        self,
        cache_path: Path,
        settings_getter: Callable[[], dict[str, Any]],
        oui_map: dict[str, str],
        logger: Callable[[str], None] | None = None,
    ) -> None:
        self.cache_path = cache_path
        self._settings_getter = settings_getter
        self._oui_map = {str(k).upper(): str(v) for k, v in (oui_map or {}).items()}
        self._logger = logger
        self._cache_lock = threading.Lock()
        self._net_lock = threading.Lock()
        self._cache: dict[str, dict[str, dict[str, Any]]] | None = None
        self._cache_stat: tuple[int, int] | None = None
        self._cache_generation = 0
        self._cooldown_until_mono = 0.0
        self._last_api_call_mono = 0.0

    def _log(self, msg: str) -> None:
        if self._logger is not None:
            self._logger(msg)

    def _read_settings(self) -> tuple[bool, int, str]:
        raw = self._settings_getter() if self._settings_getter else {}
        cfg = raw if isinstance(raw, dict) else {}
        enabled = bool(cfg.get("enabled", True))
        try:
            ttl_days = max(1, min(365, int(cfg.get("cacheTtlDays", 30))))
        except (TypeError, ValueError):
            ttl_days = 30
        raw_key = cfg.get("apiKey")
        api_key = str(raw_key).strip() if raw_key is not None else ""
        return enabled, ttl_days, api_key

    def _ensure_cache_loaded_locked(self) -> dict[str, dict[str, dict[str, Any]]]:
        if not self.cache_path.exists():
            self._cache = {"macs": {}, "prefixes": {}}
            self._cache_stat = None
            return self._cache
        try:
            st = self.cache_path.stat()
            sig = (st.st_mtime_ns, st.st_size)
            if self._cache is not None and self._cache_stat == sig:
                return self._cache
            raw = json.loads(self.cache_path.read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict):
                macs_raw = raw.get("macs") if isinstance(raw.get("macs"), dict) else {}
                prefixes_raw = raw.get("prefixes") if isinstance(raw.get("prefixes"), dict) else {}
                self._cache = {
                    "macs": {str(k).upper(): dict(v) for k, v in macs_raw.items() if isinstance(v, dict)},
                    "prefixes": {str(k).upper(): dict(v) for k, v in prefixes_raw.items() if isinstance(v, dict)},
                }
                self._cache_stat = sig
                return self._cache
        except Exception:
            pass
        self._cache = {"macs": {}, "prefixes": {}}
        self._cache_stat = None
        return self._cache

    def _save_cache_locked(self) -> None:
        if self._cache is None:
            self._cache = {"macs": {}, "prefixes": {}}
        _atomic_write_json(self.cache_path, self._cache)
        try:
            st = self.cache_path.stat()
            self._cache_stat = (st.st_mtime_ns, st.st_size)
        except OSError:
            self._cache_stat = None

    def cache_count(self) -> int:
        with self._cache_lock:
            cache = self._ensure_cache_loaded_locked()
            return len(cache["macs"])

    def clear_cache(self) -> int:
        with self._cache_lock:
            self._cache_generation += 1
            self._cache = {"macs": {}, "prefixes": {}}
            self._save_cache_locked()
            return 0

    @staticmethod
    def _is_entry_fresh(entry: dict[str, Any], ttl_days: int) -> bool:
        dt = _parse_iso_datetime(str(entry.get("fetchedAt") or ""))
        if dt is None:
            return False
        now = datetime.datetime.now(dt.tzinfo) if dt.tzinfo is not None else datetime.datetime.now()
        days = ttl_days if entry.get("found") else min(7, ttl_days)
        age_sec = (now - dt).total_seconds()
        return age_sec < max(1, days) * 86400

    def _get_cached(self, hex_clean: str, formatted_mac: str, ttl_days: int) -> dict[str, Any] | None:
        with self._cache_lock:
            cache = self._ensure_cache_loaded_locked()
            entry = cache["macs"].get(hex_clean)
            if isinstance(entry, dict) and self._is_entry_fresh(entry, ttl_days) and not (len(hex_clean) >= 9 and _is_registry(entry)):
                out = dict(entry)
                out["mac"] = formatted_mac
                return out
            for plen in (9, 7, 6):
                if len(hex_clean) >= plen:
                    p_entry = cache["prefixes"].get(hex_clean[:plen])
                    if isinstance(p_entry, dict) and self._is_entry_fresh(p_entry, ttl_days) and not (len(hex_clean) > plen and _is_registry(p_entry)):
                        out = dict(p_entry)
                        out["mac"] = formatted_mac
                        return out
        return None

    def _store_cached(self, hex_clean: str, info: dict[str, Any], gen_before: int) -> None:
        with self._cache_lock:
            if self._cache_generation != gen_before:
                return
            cache = self._ensure_cache_loaded_locked()
            stored = dict(info)
            cache["macs"][hex_clean] = stored
            prefix = re.sub(r"[^0-9A-F]", "", str(stored.get("macPrefix") or "").upper())
            if stored.get("found") and MAC_HEX_RE.match(prefix):
                cache["prefixes"][prefix] = dict(stored)
            self._save_cache_locked()

    @staticmethod
    def _make_rand_info(formatted_mac: str) -> dict[str, Any]:
        return {
            "mac": formatted_mac,
            "found": False,
            "company": "",
            "country": "",
            "address": "",
            "macPrefix": "",
            "blockType": "",
            "blockStart": "",
            "blockEnd": "",
            "blockSize": 0,
            "updated": "",
            "isRand": True,
            "isPrivate": False,
            "source": "local-rand",
            "fetchedAt": _now_iso(),
        }

    def _make_oui_fallback(self, hex_clean: str, formatted_mac: str) -> dict[str, Any]:
        prefix6 = hex_clean[:6]
        oui_colon = f"{prefix6[0:2]}:{prefix6[2:4]}:{prefix6[4:6]}"
        company = str(self._oui_map.get(oui_colon) or "").strip()
        found = bool(company)
        return {
            "mac": formatted_mac,
            "found": found,
            "company": company,
            "country": "",
            "address": "",
            "macPrefix": prefix6 if found else "",
            "blockType": "MA-L" if found else "",
            "blockStart": f"{prefix6}000000" if found else "",
            "blockEnd": f"{prefix6}FFFFFF" if found else "",
            "blockSize": 16777215 if found else 0,
            "updated": "",
            "isRand": False,
            "isPrivate": False,
            "source": "local-oui",
            "fetchedAt": _now_iso(),
        }

    @staticmethod
    def _normalize_api_payload(payload: dict[str, Any], formatted_mac: str) -> dict[str, Any]:
        found = bool(payload.get("found"))
        mac_prefix = re.sub(r"[^0-9A-F]", "", str(payload.get("macPrefix") or "").upper())
        try:
            block_size = max(0, int(payload.get("blockSize") or 0))
        except (TypeError, ValueError):
            block_size = 0
        return {
            "mac": formatted_mac,
            "found": found,
            "company": str(payload.get("company") or "").strip(),
            "country": str(payload.get("country") or "").strip(),
            "address": str(payload.get("address") or "").strip(),
            "macPrefix": mac_prefix,
            "blockType": str(payload.get("blockType") or "").strip(),
            "blockStart": str(payload.get("blockStart") or "").strip().upper(),
            "blockEnd": str(payload.get("blockEnd") or "").strip().upper(),
            "blockSize": block_size,
            "updated": str(payload.get("updated") or "").strip(),
            "isRand": bool(payload.get("isRand", False)),
            "isPrivate": bool(payload.get("isPrivate", False)),
            "source": "maclookup.app",
            "fetchedAt": _now_iso(),
        }

    def _fetch_from_api(self, hex_clean: str, formatted_mac: str, api_key: str) -> dict[str, Any]:
        if not MAC_HEX_RE.match(hex_clean):
            raise ValueError("Invalid MAC address")
        # Only as much of the address leaves the network as names the maker: the device's own part is nobody else's
        # business. Six digits do for most; a block that the IEEE handed on in pieces needs seven or nine.
        info: dict[str, Any] = {}
        for digits in (6, 7, 9):
            if len(hex_clean) < digits:
                break
            got = self._ask_api(hex_clean[:digits], formatted_mac, api_key)
            info = got if got.get("found") or not info else info
            if not _is_registry(info):
                break
        return info

    def _ask_api(self, digits: str, formatted_mac: str, api_key: str) -> dict[str, Any]:
        url = f"{self.API_BASE}{digits}"
        if api_key:
            url += "?" + urllib.parse.urlencode({"apiKey": api_key})

        with self._net_lock:
            now_mono = time.monotonic()
            if now_mono < self._cooldown_until_mono:
                rem = int(round(self._cooldown_until_mono - now_mono))
                raise RuntimeError(f"Rate-limit cooldown active ({rem}s remaining)")

            elapsed = now_mono - self._last_api_call_mono
            if elapsed < self.MIN_API_GAP_SEC:
                time.sleep(self.MIN_API_GAP_SEC - elapsed)

            self._last_api_call_mono = time.monotonic()
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "LanMap-MacLookup/1.0", "Accept": "application/json"},
                method="GET",
            )
            try:
                with open_url(req, 4.0) as resp:  # the key is in the address: a redirect must not carry it along
                    raw = resp.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as err:
                if err.code == 429:
                    retry_sec = _parse_retry_after(err.headers, default_sec=60.0)
                    self._cooldown_until_mono = time.monotonic() + retry_sec
                    raise RuntimeError(f"MACLookup HTTP 429 rate limited; backing off {int(retry_sec)}s") from err
                err_body = ""
                try:
                    err_body = err.read(200).decode("utf-8", errors="replace").strip()
                except Exception:
                    pass
                detail = f"MACLookup HTTP {err.code}" + (f": {err_body}" if err_body else "")
                raise RuntimeError(_redact_api_key(detail, api_key)) from err
            except Exception as exc:
                raise RuntimeError(_redact_api_key(str(exc), api_key)) from exc

        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("Unexpected MACLookup API response format")
        if data.get("success") is False:
            err_msg = str(data.get("error") or "MACLookup API returned success=false")
            raise RuntimeError(_redact_api_key(err_msg, api_key))
        return self._normalize_api_payload(data, formatted_mac)

    def _fetch_from_macvendorlookup(self, hex_clean: str, formatted_mac: str) -> dict[str, Any] | None:
        """Secondary OUI lookup via https://www.macvendorlookup.com/api/v2/<mac>."""
        url = f"{self.BACKUP_API_BASE}{urllib.parse.quote(hex_clean[:6], safe='')}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "LanMap-MacLookup/1.0", "Accept": "application/json"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            if getattr(resp, "status", 200) == 204:
                return None
            raw = resp.read().decode("utf-8", errors="replace").strip()
        if not raw:
            return None
        parsed = json.loads(raw)
        item = parsed[0] if isinstance(parsed, list) and parsed else (parsed if isinstance(parsed, dict) else None)
        if not isinstance(item, dict):
            return None
        company = str(item.get("company") or "").strip()
        if not company:
            return None
        addr_parts = [str(item.get(k) or "").strip() for k in ("addressL1", "addressL2", "addressL3")]
        address = ", ".join(p for p in addr_parts if p)
        country = str(item.get("country") or "").strip().upper()
        prefix = formatted_mac[:8] if len(formatted_mac) >= 8 else formatted_mac
        now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        return {
            "found": True,
            "macPrefix": prefix,
            "company": company,
            "address": address,
            "country": country,
            "blockType": str(item.get("type") or "").strip(),
            "isPrivate": False,
            "isRand": False,
            "source": "macvendorlookup.com",
            "fetchedAt": now_iso,
        }

    def _lookup_internal(
        self,
        mac: str,
        *,
        force_refresh: bool = False,
        allow_api: bool = True,
    ) -> tuple[dict[str, Any], bool, dict[str, bool]]:
        hex_clean = _strip_mac_hex(mac)
        formatted_mac = _format_mac_hex(hex_clean)

        if _is_rand_hex(hex_clean):
            return self._make_rand_info(formatted_mac), False, {"api_called": False, "api_error": False}

        enabled, ttl_days, api_key = self._read_settings()

        if not force_refresh:
            cached = self._get_cached(hex_clean, formatted_mac, ttl_days)
            if cached is not None:
                return cached, True, {"api_called": False, "api_error": False}

        if not enabled or not allow_api:
            return self._make_oui_fallback(hex_clean, formatted_mac), False, {"api_called": False, "api_error": False}

        with self._net_lock:
            in_cooldown = time.monotonic() < self._cooldown_until_mono

        with self._cache_lock:
            gen_before = self._cache_generation

        primary_err: Exception | None = None
        if not in_cooldown:
            try:
                info = self._fetch_from_api(hex_clean, formatted_mac, api_key)
                if info.get("found") and info.get("company"):
                    self._store_cached(hex_clean, info, gen_before)
                    return info, False, {"api_called": True, "api_error": False}
            except Exception as exc:
                primary_err = exc

        # Secondary backup API: https://www.macvendorlookup.com/api/v2/
        try:
            backup_info = self._fetch_from_macvendorlookup(hex_clean, formatted_mac)
            if backup_info and backup_info.get("company"):
                self._store_cached(hex_clean, backup_info, gen_before)
                return backup_info, False, {"api_called": True, "api_error": False}
        except Exception as b_exc:
            if primary_err is None:
                primary_err = b_exc

        if primary_err is not None or in_cooldown:
            self._log(f"MACLookup fallback to local OUI for {formatted_mac}: {_redact_api_key(str(primary_err or 'waiting after too many requests'), api_key)}")
            return self._make_oui_fallback(hex_clean, formatted_mac), False, {"api_called": True, "api_error": True}
        # Both services answered and neither knows the maker: remembered too, for a week at most.
        nobody = self._make_oui_fallback(hex_clean, formatted_mac)
        self._store_cached(hex_clean, nobody, gen_before)
        return nobody, False, {"api_called": True, "api_error": False}

    def lookup(self, mac: str, force_refresh: bool = False) -> tuple[dict[str, Any], bool]:
        info, cached, _meta = self._lookup_internal(mac, force_refresh=force_refresh, allow_api=True)
        return info, cached

    def known_maker(self, mac: str) -> str:
        """The maker as far as this server knows it already, without asking anybody outside. "" for a random address."""
        return str(self._lookup_internal(mac, allow_api=False)[0].get("company") or "")

    def enrich_topology(
        self,
        topo: dict[str, Any],
        node_id: str | None = None,
        force: bool = False,
        *,
        only_missing: bool = False,
        max_api_calls: int | None = None,
        stop_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
        target_id = str(node_id).strip() if node_id is not None and str(node_id).strip() else None

        if target_id is not None:
            candidates = [n for n in nodes if isinstance(n, dict) and n.get("id") == target_id]
            if not candidates:
                raise NodeNotFoundError(f"Node not found: {target_id}")
        else:
            candidates = [n for n in nodes if isinstance(n, dict)]

        mac_nodes: list[tuple[dict[str, Any], list[str]]] = []
        for node in candidates:
            macs = _extract_node_macs(node)
            if macs:
                mac_nodes.append((node, macs))

        enriched = 0
        from_cache = 0
        api_calls = 0
        errors = 0

        for node, macs in mac_nodes:
            if stop_event is not None and stop_event.is_set():
                break

            if only_missing and not force:
                existing = node.get("macInfo")
                if isinstance(existing, dict) and existing.get("mac"):
                    continue

            chosen_mac = macs[0]
            for cand in macs:
                if not _is_rand_hex(re.sub(r"[:\-.\s]+", "", cand)):
                    chosen_mac = cand
                    break

            allow_api = max_api_calls is None or api_calls < max_api_calls
            if not allow_api and only_missing:
                hex_clean = re.sub(r"[:\-.\s]+", "", chosen_mac).upper()
                if not _is_rand_hex(hex_clean):
                    _en, ttl_days, _key = self._read_settings()
                    if self._get_cached(hex_clean, chosen_mac, ttl_days) is None:
                        continue

            info, cached, meta = self._lookup_internal(
                chosen_mac,
                force_refresh=force,
                allow_api=allow_api,
            )
            node["macInfo"] = info
            enriched += 1
            if cached:
                from_cache += 1
            if meta.get("api_called"):
                api_calls += 1
            if meta.get("api_error"):
                errors += 1

            cur_vendor = str(node.get("vendor") or "").strip()
            if info.get("found") and info.get("company") and (not cur_vendor or cur_vendor in GENERIC_VENDORS):
                node["vendor"] = info["company"]

        return {
            "totalNodes": len(mac_nodes),
            "enriched": enriched,
            "fromCache": from_cache,
            "apiCalls": api_calls,
            "errors": errors,
            "cacheCount": self.cache_count(),
        }


def enrich_saved_map(client: MacLookupClient, lock: Any, load: Callable[[], dict[str, Any]], save: Callable[[dict[str, Any]], Any],
                     **kw: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """Looks up the makers of the saved map's devices and saves them: (counts, map). The lookups wait for the internet, so the
    lock, which scans and every save need, is held only to put the results on the map as it is by then."""
    def seen(n: dict[str, Any]) -> dict[str, Any]:
        return {k: n.get(k) for k in ("macInfo", "vendor")}

    with lock:
        topo = load()
    nodes = [n for n in topo.get("nodes") or [] if isinstance(n, dict)]
    before = [seen(n) for n in nodes]
    res = client.enrich_topology(topo, **kw)
    news = {str(n.get("id")): (old, seen(n)) for n, old in zip(nodes, before) if seen(n) != old}
    if not news:
        return res, topo
    with lock:
        topo = load()
        for n in topo.get("nodes") or []:
            if not isinstance(n, dict) or str(n.get("id")) not in news:
                continue
            old, new = news[str(n.get("id"))]
            n["macInfo"] = new["macInfo"]
            if new["vendor"] != old["vendor"] and n.get("vendor") == old["vendor"]:  # nobody has written one meanwhile
                n["vendor"] = new["vendor"]
        save(topo)
    return res, topo


# ── HTTP Router table (modules/core/z9_router.py) ────────────────────────
# Sign-in and the admin check of the POST routes run in serve_map before the router.

def _truthy(v: Any) -> bool:
    return v if isinstance(v, bool) else str(v or "").strip().lower() in ("1", "true", "yes", "on")


def _route_lookup(req: Any) -> None:
    raw_mac = str(req.query("mac")).strip()
    if not raw_mac:
        req.send(400, {"ok": False, "error": "Query parameter 'mac' is required"})
        return
    try:
        client = req.service("mac_lookup")
        info, cached = client.lookup(raw_mac, force_refresh=_truthy(req.query("refresh")))
        req.send(200, {"ok": True, "mac": info["mac"], "cached": cached, "info": info, "cacheCount": client.cache_count()})
    except ValueError as exc:
        req.send(400, error_answer(exc, "mac-lookup"))
    except Exception as exc:
        req.service("log")(f"MAC lookup error: {exc}")
        req.send(500, error_answer(exc, "mac-lookup"))


def _route_enrich(req: Any) -> None:
    log = req.service("log")
    try:
        body = req.http._read_json_body(allow_empty=True)
        if not isinstance(body, dict):
            req.send(400, {"ok": False, "error": "Invalid JSON body"})
            return
        node_id = str(body.get("nodeId") if body.get("nodeId") is not None else "").strip() or None
        res, topo = enrich_saved_map(req.service("mac_lookup"), req.service("scan_lock"), req.topology, req.service("save_topology"),
                                     node_id=node_id, force=_truthy(body.get("force")))
        log(f"MAC enrich done: {res['enriched']}/{res['totalNodes']} nodes ({res['fromCache']} cached, {res['apiCalls']} API calls, {res['errors']} errors)")
        req.send(200, {"ok": True, **{k: res[k] for k in ("totalNodes", "enriched", "fromCache", "apiCalls", "errors", "cacheCount")}, "topology": topo})
    except NodeNotFoundError as exc:
        req.send(404, {"ok": False, "error": str(exc)})
    except ValueError as exc:  # a malformed JSON body too
        req.send(400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        log(f"MAC enrich error: {exc}")
        req.send(500, {"ok": False, "error": str(exc)})


def _route_cache_clear(req: Any) -> None:
    try:
        count = req.service("mac_lookup").clear_cache()
        req.service("log")("Cleared MAC lookup cache")
        req.send(200, {"ok": True, "cacheCount": count})
    except Exception as exc:
        req.service("log")(f"MAC cache clear error: {exc}")
        req.send(500, {"ok": False, "error": str(exc)})


ROUTES = [
    ("GET", "/api/mac-lookup", _route_lookup, None),
    ("POST", "/api/mac-enrich", _route_enrich, None),
    ("POST", "/api/mac-cache/clear", _route_cache_clear, None),
]
