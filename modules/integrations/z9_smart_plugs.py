"""Switching a smart plug off and on again, on a Shelly plug or through Home Assistant."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from z9_client_sync import ask_device_json, not_this_service
from z9_common import KeyedError, to_float, ipv6_literal, split_host_port, url_host

_PLUG_HOST = re.compile(r"(?=[a-zA-Z0-9])[a-zA-Z0-9.-]{1,253}(:\d{1,5})?")


def _cycle_shelly(target: str, delay: int) -> dict[str, Any]:
    """The plug switches itself on again. It is asked first which generation it is, so that the command goes out only once."""
    v6, _port = split_host_port(target, 80)
    if not _PLUG_HOST.fullmatch(target) and not ipv6_literal(v6):
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")

    def ask(path: str) -> dict[str, Any]:
        out = ask_device_json("Shelly", urllib.request.Request(f"http://{url_host(target)}{path}"), 6.0,
                              refused=lambda: KeyedError("plugErrLocked", "The Shelly plug asks for a password. Z9 Control Center cannot switch a plug that is protected with one."))
        if not isinstance(out, dict):
            raise not_this_service("Shelly")
        return out

    about = ask("/shelly")
    if not ("gen" in about or "type" in about):
        raise not_this_service("Shelly")
    new = int(to_float(about.get("gen")) or 1) >= 2
    ask(f"/rpc/Switch.Set?id=0&on=false&toggle_after={delay}" if new else f"/relay/0?turn=off&timer={delay}")
    return {"ok": True, "kind": "shelly-gen2" if new else "shelly-gen1", "target": target, "delaySec": delay}


def _cycle_ha(saved: dict[str, Any], target: str, delay: int) -> dict[str, Any]:
    from z9_ha_power import ha_url_and_token
    if not re.fullmatch(r"(switch|light|input_boolean)\.[a-z0-9_]+", target):
        raise KeyedError("plugErrEntity", "Give the entity of a switch in Home Assistant, for example switch.modem_plug.")
    url, token = ha_url_and_token(saved or {})
    if not url or not token:
        raise KeyedError("errSetUpFirst", "Home Assistant is not set up. Save its address and sign-in details in Settings first.", {"service": "Home Assistant"})

    def call(service: str) -> None:
        req = urllib.request.Request(f"{url}/api/services/{target.partition('.')[0]}/{service}", method="POST", data=json.dumps({"entity_id": target}).encode("utf-8"),
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        ask_device_json("Home Assistant", req, 6.0, refused=lambda: KeyedError("errTokenRefused", "Home Assistant refused the token. Create or copy a new one and save it in Settings.", {"service": "Home Assistant"}))

    call("turn_off")
    time.sleep(delay)
    for left in (3, 2, 1, 0):  # what hangs on the plug stays off until this gets through
        try:
            call("turn_on")
            break
        except KeyedError as exc:
            if not left:
                raise KeyedError("plugErrStaysOff", f"{target} was switched off, but switching it on again failed: {exc} Switch it on by hand.", {"target": target, "detail": str(exc)}) from exc
            time.sleep(2)
    return {"ok": True, "kind": "home-assistant", "target": target, "delaySec": delay}


def power_cycle_plug(saved: dict[str, Any], body: dict[str, Any], max_off: int = 30) -> dict[str, Any]:
    kind, target = str(body.get("kind") or "shelly").strip().lower(), str(body.get("target") or "").strip()
    delay = max(2, min(max_off, int(to_float(body.get("delaySec")) or 5)))
    if kind == "shelly":
        return _cycle_shelly(target, delay)
    if kind == "ha":
        return _cycle_ha(saved, target, delay)
    raise ValueError(f"Unsupported smart plug kind: {kind}")
