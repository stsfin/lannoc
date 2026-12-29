"""The bundle that moves the map and the settings to another server: what counts as a secret, and how a file without them is merged."""
from __future__ import annotations

import datetime
import re
from pathlib import Path
from typing import Any

from z9_backup import checked_map
from z9_common import KeyedError
from z9_racks import load_rack_cabinets, rack_file
from z9_wake_schedules import load_wol_config, wol_file

SECRET_KEY_TOKENS = ("pass", "password", "secret", "token", "apikey", "api_key", "key", "webhook", "hash", "salt", "community", "credential", "cookie", "dsn")

_SECRET_NAMES = frozenset(("pin", "auth", "authorization", "psk"))
_NOT_SECRET = ("keyword", "keyboard", "hotkey")
_URL_LOGIN = re.compile(r"(?<=://)[^/?#@\s]+@")
_URL_SECRET = re.compile(r"([?&][^=&#\s]*(?:token|key|pass|secret|auth|sig)[^=&#\s]*=)[^&#\s]+", re.IGNORECASE)
_URL_PATH_SECRET = re.compile(
    r"(/api/webhooks/\d+/)[^/?#\s]+|(/services/[A-Z0-9]+/[A-Z0-9]+/)[^/?#\s]+|(/bot\d+:)[^/?#\s]+",
    re.IGNORECASE,
)


def _is_secret(name: Any) -> bool:
    low = str(name).lower()
    return low in _SECRET_NAMES or (any(tok in low for tok in SECRET_KEY_TOKENS) and not any(x in low for x in _NOT_SECRET))


def _clean_text(text: str) -> str:
    """A text without the sign-in details that an address in it may hold."""
    if "://" not in text:
        return text
    cleaned = _URL_SECRET.sub(r"\1", _URL_LOGIN.sub("", text))
    return _URL_PATH_SECRET.sub(lambda m: next(g for g in m.groups() if g is not None), cleaned)


def _strip_secrets(obj: Any, secret: bool = False) -> Any:
    """obj without its secrets; secret: obj itself stands under the name of one."""
    if isinstance(obj, dict):
        return {k: _strip_secrets(v, secret or _is_secret(k)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [] if secret else [_strip_secrets(x) for x in obj]
    if isinstance(obj, str):
        return "" if secret else _clean_text(obj)
    if secret and not isinstance(obj, bool):
        return ""  # as for a text: an import then keeps the one that is saved there
    return obj


def export_config_bundle(
    app_version: str,
    topo: dict[str, Any],
    settings: dict[str, Any],
    data_dir: Path,
    include_secrets: bool = False,
) -> dict[str, Any]:
    # None when there are none yet: an import then leaves those of the other server alone.
    racks = load_rack_cabinets(data_dir) if rack_file(data_dir).is_file() else None
    wol = load_wol_config(data_dir) if wol_file(data_dir).is_file() else None
    safe_settings = dict(settings) if include_secrets else _strip_secrets(settings)
    return {
        "ok": True,
        "format": "lan-noc-bundle-v1",
        "version": app_version,
        "exportedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "includesSecrets": bool(include_secrets),
        "topology": topo,
        "settings": safe_settings,
        "racks": racks,
        "wolAutomation": wol,
    }


_ADDRESS = re.compile(r"^(?:host|ip|url|address|server|endpoint|domain|port)$|(?:Host|Ip|IP|Url|URL|Address|Server|Endpoint|Domain|_host|_ip|_url|_address|_server|_endpoint)$")


def _moved(new: dict[str, Any], old: dict[str, Any], secret_name: str = "") -> bool:
    """Whether an address in new is another one than in old. With secret_name only the address that shares its first letters
    counts, as truenasUrl for truenasApiKey: the settings hold many services side by side."""
    for k, v in new.items():
        m = _ADDRESS.search(str(k))
        if not m or isinstance(v, (dict, list, bool)) or v in ("", None) or (secret_name and not (m.start() and secret_name.startswith(str(k)[:m.start()]))):
            continue
        was = old.get(k)
        if was not in ("", None) and str(v) not in (str(was), _clean_text(str(was))):
            return True
    return False


def _fill_secrets(new: Any, old: Any, secret: bool = False, moved: bool = False, top: bool = False) -> Any:
    """new with the secrets that are empty in it taken from old: at any depth, and in lists from the entry with the same id
    or else the same address and name. Never when the address beside a secret is a new one: the file could name any server,
    and the saved password would be sent there."""
    if isinstance(new, dict) and isinstance(old, dict):
        moved = moved or (not top and _moved(new, old))
        out = {}
        for k, v in new.items():
            sec, was = secret or _is_secret(k), old.get(k)
            if sec and v in ("", [], {}):
                out[k] = v if not was or moved or (top and _moved(new, old, str(k))) else was
            else:
                out[k] = _fill_secrets(v, was, sec, moved)
        return out
    if isinstance(new, list) and isinstance(old, list):
        entries = [x for x in old if isinstance(x, dict)]

        def match(item: dict[str, Any]) -> dict[str, Any] | None:
            if item.get("id"):
                return next((x for x in entries if x.get("id") == item["id"]), None)
            who = [item.get(k) for k in ("host", "ip", "url", "target", "name")]
            return next((x for x in entries if any(who) and [x.get(k) for k in ("host", "ip", "url", "target", "name")] == who), None)
        return [_fill_secrets(x, match(x), secret, moved) if isinstance(x, dict) else x for x in new]
    if isinstance(new, str) and isinstance(old, str) and not moved and new != old and new == _clean_text(old):
        return old
    return new


def merge_bundle_settings(current: dict[str, Any], imported: dict[str, Any]) -> None:
    """Puts the settings of a bundle into the current ones. A bundle exported without secrets has them empty: those that are
    saved here stay, except where the bundle names another address for them."""
    for k, v in _fill_secrets(imported, dict(current), top=True).items():
        old = current.get(k)
        if isinstance(v, dict) and isinstance(old, dict):
            current[k] = {**old, **{sk: sv for sk, sv in v.items() if sv != "" or sk not in old or _is_secret(sk)}}
        else:
            current[k] = v


def put_settings_back(current: dict[str, Any], saved: dict[str, Any]) -> None:
    """merge_bundle_settings(), but no Admin PIN comes in with the file: a server from before accounts keeps its own, others get none."""
    pin = (current.get("security") or {}).get("pinHash")
    merge_bundle_settings(current, saved)
    sec = {k: v for k, v in (current.get("security") or {}).items() if k != "pinHash"}
    current["security"] = {**sec, "pinHash": pin} if pin else sec


def validate_and_extract_bundle(bundle: Any) -> tuple[dict[str, Any] | None, dict[str, Any] | None, Any, Any]:
    """The map, the settings, the racks and the wake schedules of a bundle; None for what is not in it."""
    if not isinstance(bundle, dict) or not any(isinstance(bundle.get(k), dict) for k in ("topology", "settings")):
        raise KeyedError("bundleErrFile", "This is no bundle from Z9 Control Center.")
    topo = checked_map(bundle["topology"]) if bundle.get("topology") is not None else None
    settings = bundle.get("settings") if isinstance(bundle.get("settings"), dict) else None
    racks = bundle.get("racks") if isinstance(bundle.get("racks"), list) and bundle["racks"] else None
    wol = bundle.get("wolAutomation") if isinstance(bundle.get("wolAutomation"), dict) else None
    return topo, settings, racks, wol
