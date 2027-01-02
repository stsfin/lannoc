"""Guest vouchers of a UniFi console (/api/guest-vouchers): makes a code for one guest, lists those that can still be used, and deletes one.
So the front desk needs no sign-in of the console. The label is drawn and printed by the page."""
from __future__ import annotations

import re
import threading
from typing import Any

from z9_common import KeyedError, no_permission, number_between, to_float
from z9_guest_wifi_settings import _wifi_qr_payload
from z9_network_devices import devices
from z9_rmm_roles import rmm_role_may_act
from z9_unifi import UnifiConsole, console_of

MAX_MINUTES = 365 * 24 * 60
_making = threading.Lock()  # the console gives back only the second in which a voucher was made, so one at a time


def _int(value: Any) -> int:
    return int(to_float(value) or 0)


def _consoles(settings: dict[str, Any]) -> list[dict[str, Any]]:
    return [d for d in devices(settings) if d["type"] == "unifi" and d["enabled"]]


def _open(req: Any, wanted: str) -> UnifiConsole:
    row = next((d for d in _consoles(req.settings()) if d["id"] == wanted), None)
    if row is None:
        raise KeyedError("guestVchErrConsole", "This UniFi console is no longer in the settings.")
    return console_of(row)


def _networks(console: UnifiConsole) -> list[dict[str, str]]:
    """The guest networks: their name, and the text of the QR code that a phone joins with. With a guest portal they are mostly open."""
    out = []
    for w in console.wlans():
        if w.get("is_guest") and w.get("enabled", True) and w.get("name"):
            password = str(w.get("x_passphrase") or "") if w.get("security") != "open" else ""
            if w.get("security") == "open" or password:
                qr = _wifi_qr_payload(str(w["name"]), password, "WPA" if password else "nopass")
            else:
                qr = ""
            out.append({"name": str(w["name"]), "qr": qr})
    return out


def shown(v: dict[str, Any]) -> dict[str, Any]:
    """A voucher for the page. quota: how many devices may use it, 0 for any number."""
    code = str(v.get("code") or "")
    return {"id": str(v.get("_id") or ""), "code": f"{code[:5]}-{code[5:]}" if re.fullmatch(r"\d{10}", code) else code,
            "minutes": _int(v.get("duration")), "quota": _int(v.get("quota")), "used": _int(v.get("used")),
            "note": str(v.get("note") or ""), "made": _int(v.get("create_time"))}


def make(console: UnifiConsole, minutes: int, quota: int, note: str) -> dict[str, Any]:
    with _making:
        before = {str(v.get("_id")) for v in console.vouchers()}
        made = console.create_voucher(minutes, quota, note)
        new = [v for v in console.vouchers(made) if str(v.get("_id")) not in before and (v.get("note") or "") == note and _int(v.get("duration")) == minutes]
    if not new:
        raise KeyedError("guestVchErrMade", "The console made no voucher. Check that its guest portal is on and works with vouchers.")
    return shown(new[0])


def _allow(req: Any) -> bool:
    """The codes open the network, so reading them needs what making them needs."""
    if req.is_admin() or rmm_role_may_act(req.data_dir, req.group()):
        return True
    req.send(403, no_permission("settings:write"))
    return False


def route_list(req: Any) -> None:
    """Without ?console= only the consoles; with it its networks and the vouchers that can still be used, newest first."""
    if not _allow(req):
        return
    out: dict[str, Any] = {"ok": True, "consoles": [{"id": d["id"], "name": d["name"]} for d in _consoles(req.settings())]}
    if req.query("console"):
        console = _open(req, req.query("console"))
        rows = [shown(v) for v in console.vouchers()]
        out["networks"] = _networks(console)
        out["vouchers"] = sorted((v for v in rows if v["code"] and not (v["quota"] and v["used"] >= v["quota"])), key=lambda v: -v["made"])[:200]
    req.send(200, out)


def route_make(req: Any) -> None:
    body = req.body()
    minutes, quota = int(number_between("minutes", body.get("minutes"), 1, MAX_MINUTES)), int(number_between("devices", body.get("devices"), 0, 100))
    note = " ".join(str(body.get("note") or "").split())[:60]
    req.send(200, {"ok": True, "voucher": make(_open(req, str(body.get("console") or "")), minutes, quota, note)})


def route_delete(req: Any) -> None:
    body = req.body()
    _open(req, str(body.get("console") or "")).delete_voucher(str(body.get("id") or ""))
    req.send(200, {"ok": True})


# HTTP routes (modules/core/z9_router.py). For administrators and every account whose RMM role may do more than look.
ROUTES = [
    ("GET", "/api/guest-vouchers", route_list, None),
    ("POST", "/api/guest-vouchers/make", route_make, None, "settings:write"),
    ("POST", "/api/guest-vouchers/delete", route_delete, None, "settings:write"),
]
